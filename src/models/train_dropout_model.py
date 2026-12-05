"""
train_dropout_model.py
------------------------
Trains several classification algorithms to predict a student's
`dropout_risk` (Low / Medium / High) from academic + demographic features,
compares them on held-out test data (with particular attention to RECALL,
since missing an at-risk student is costlier than a false alarm — see
proposal Section 6, Step 7), and persists:

  - models/dropout_model.pkl                 (best full sklearn Pipeline)
  - reports/dropout_model_comparison.csv
  - reports/figures/dropout_confusion_matrix.png
  - reports/figures/dropout_feature_importance.png
  - models/dropout_metrics.json
"""

import json
import time

import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns

from sklearn.base import BaseEstimator, ClassifierMixin, clone
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, label_binarize
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

from utils import (
    ALL_FEATURES,
    DROPOUT_CLASS_ORDER,
    DROPOUT_TARGET,
    MODELS_DIR,
    PROCESSED_DIR,
    REPORTS_DIR,
    build_preprocessor,
)

try:
    from xgboost import XGBClassifier
    HAS_XGBOOST = True
except ImportError:
    HAS_XGBOOST = False


class LabelEncodedClassifier(BaseEstimator, ClassifierMixin):
    """Wraps a classifier that requires integer class labels (e.g. newer
    XGBoost versions) so it behaves like any other scikit-learn classifier
    in this pipeline: fits/predicts on the original string labels
    ("Low"/"Medium"/"High"), and exposes `classes_`, `predict_proba`, and
    `feature_importances_` exactly as the wrapped estimator does internally.
    """

    def __init__(self, base_estimator):
        self.base_estimator = base_estimator

    def fit(self, X, y):
        self._le = LabelEncoder()
        y_encoded = self._le.fit_transform(y)
        self.estimator_ = clone(self.base_estimator)
        self.estimator_.fit(X, y_encoded)
        self.classes_ = self._le.classes_
        return self

    def predict(self, X):
        preds_encoded = self.estimator_.predict(X)
        return self._le.inverse_transform(preds_encoded)

    def predict_proba(self, X):
        return self.estimator_.predict_proba(X)

    @property
    def feature_importances_(self):
        return self.estimator_.feature_importances_


def get_candidate_models():
    models = {
        "Logistic Regression": LogisticRegression(max_iter=1000, class_weight="balanced"),
        "Decision Tree": DecisionTreeClassifier(max_depth=8, class_weight="balanced", random_state=42),
        "Random Forest": RandomForestClassifier(
            n_estimators=300, max_depth=12, class_weight="balanced", random_state=42, n_jobs=-1
        ),
        "SVM (RBF)": SVC(kernel="rbf", C=5, probability=True, class_weight="balanced", random_state=42),
        "Gradient Boosting": GradientBoostingClassifier(n_estimators=250, max_depth=3, learning_rate=0.05, random_state=42),
    }
    if HAS_XGBOOST:
        models["XGBoost"] = LabelEncodedClassifier(
            XGBClassifier(
                n_estimators=300, max_depth=4, learning_rate=0.05, random_state=42,
                eval_metric="mlogloss", verbosity=0,
            )
        )
    return models


def macro_roc_auc(pipeline, X_test, y_test):
    if not hasattr(pipeline.named_steps["model"], "predict_proba"):
        return None
    y_bin = label_binarize(y_test, classes=DROPOUT_CLASS_ORDER)
    proba = pipeline.predict_proba(X_test)
    # Align proba column order to DROPOUT_CLASS_ORDER
    model_classes = list(pipeline.classes_)
    col_order = [model_classes.index(c) for c in DROPOUT_CLASS_ORDER]
    proba = proba[:, col_order]
    try:
        return roc_auc_score(y_bin, proba, average="macro", multi_class="ovr")
    except ValueError:
        return None


def main():
    train_df = pd.read_csv(PROCESSED_DIR / "train.csv")
    test_df = pd.read_csv(PROCESSED_DIR / "test.csv")

    X_train, y_train = train_df[ALL_FEATURES], train_df[DROPOUT_TARGET]
    X_test, y_test = test_df[ALL_FEATURES], test_df[DROPOUT_TARGET]

    results = []
    fitted_pipelines = {}

    for name, model in get_candidate_models().items():
        pipeline = Pipeline(steps=[("preprocessor", build_preprocessor()), ("model", model)])

        t0 = time.time()
        pipeline.fit(X_train, y_train)
        train_time = time.time() - t0

        preds = pipeline.predict(X_test)
        acc = accuracy_score(y_test, preds)
        prec_macro = precision_score(y_test, preds, average="macro", zero_division=0)
        rec_macro = recall_score(y_test, preds, average="macro", zero_division=0)
        f1_macro = f1_score(y_test, preds, average="macro", zero_division=0)
        rec_high = recall_score(y_test, preds, labels=["High"], average="macro", zero_division=0)
        auc = macro_roc_auc(pipeline, X_test, y_test)

        cv_scores = cross_val_score(
            pipeline, X_train, y_train, cv=StratifiedKFold(5, shuffle=True, random_state=42), scoring="f1_macro"
        )

        results.append(
            {
                "model": name,
                "Accuracy": round(acc, 4),
                "Precision_macro": round(prec_macro, 4),
                "Recall_macro": round(rec_macro, 4),
                "F1_macro": round(f1_macro, 4),
                "Recall_High_Risk": round(rec_high, 4),
                "ROC_AUC_macro": round(auc, 4) if auc is not None else None,
                "CV_F1_macro_mean": round(cv_scores.mean(), 4),
                "train_time_sec": round(train_time, 3),
            }
        )
        fitted_pipelines[name] = pipeline
        print(
            f"[{name}] Acc={acc:.3f}  F1_macro={f1_macro:.3f}  "
            f"Recall_High={rec_high:.3f}  AUC={auc if auc is None else round(auc,3)}"
        )

    comparison_df = pd.DataFrame(results).sort_values(
        ["F1_macro", "Recall_High_Risk"], ascending=False
    ).reset_index(drop=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    comparison_df.to_csv(REPORTS_DIR / "dropout_model_comparison.csv", index=False)

    best_name = comparison_df.iloc[0]["model"]
    best_pipeline = fitted_pipelines[best_name]
    print(f"\nBest dropout model: {best_name}")

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(best_pipeline, MODELS_DIR / "dropout_model.pkl")

    # --- Confusion matrix ---
    preds_best = best_pipeline.predict(X_test)
    cm = confusion_matrix(y_test, preds_best, labels=DROPOUT_CLASS_ORDER)
    fig, ax = plt.subplots(figsize=(5.5, 5))
    disp = ConfusionMatrixDisplay(confusion_matrix=cm, display_labels=DROPOUT_CLASS_ORDER)
    disp.plot(ax=ax, cmap="Blues", colorbar=False)
    ax.set_title(f"Confusion Matrix — {best_name} (Dropout Risk)")
    fig.tight_layout()
    fig.savefig(REPORTS_DIR / "figures" / "dropout_confusion_matrix.png", dpi=140)
    plt.close(fig)

    # --- Feature importance ---
    feature_names = _get_output_feature_names(best_pipeline)
    model_step = best_pipeline.named_steps["model"]
    importances = None
    if hasattr(model_step, "feature_importances_"):
        importances = model_step.feature_importances_
    elif hasattr(model_step, "coef_"):
        importances = np.abs(model_step.coef_).mean(axis=0)

    if importances is not None:
        imp_df = pd.DataFrame({"feature": feature_names, "importance": importances})
        imp_df = imp_df.sort_values("importance", ascending=False).head(12)
        fig, ax = plt.subplots(figsize=(7, 5))
        ax.barh(imp_df["feature"][::-1], imp_df["importance"][::-1], color="#f72585")
        ax.set_title(f"Top Feature Importances — {best_name} (Dropout Model)")
        fig.tight_layout()
        fig.savefig(REPORTS_DIR / "figures" / "dropout_feature_importance.png", dpi=140)
        plt.close(fig)
        imp_df.to_csv(REPORTS_DIR / "dropout_feature_importance.csv", index=False)

    metrics = {
        "best_model": best_name,
        "has_xgboost": HAS_XGBOOST,
        "comparison": comparison_df.to_dict(orient="records"),
        "best_model_metrics": comparison_df.iloc[0].to_dict(),
        "confusion_matrix_labels": DROPOUT_CLASS_ORDER,
        "confusion_matrix": cm.tolist(),
    }
    with open(MODELS_DIR / "dropout_metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)

    print(f"Saved best model -> {MODELS_DIR / 'dropout_model.pkl'}")
    print(f"Saved comparison -> {REPORTS_DIR / 'dropout_model_comparison.csv'}")


def _get_output_feature_names(pipeline):
    preprocessor = pipeline.named_steps["preprocessor"]
    try:
        return list(preprocessor.get_feature_names_out())
    except Exception:
        return [f"f{i}" for i in range(20)]


if __name__ == "__main__":
    main()
