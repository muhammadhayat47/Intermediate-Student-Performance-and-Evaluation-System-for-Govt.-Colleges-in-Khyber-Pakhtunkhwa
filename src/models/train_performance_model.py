"""
train_performance_model.py
---------------------------
Trains several regression algorithms to predict a student's `final_marks`
from academic + demographic features, compares them on held-out test data,
and persists:

  - models/performance_model.pkl          (best full sklearn Pipeline)
  - reports/performance_model_comparison.csv
  - reports/figures/performance_feature_importance.png
  - reports/figures/performance_actual_vs_predicted.png
  - models/performance_metrics.json
"""

import json
import time

import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.svm import SVR
from sklearn.tree import DecisionTreeRegressor

from utils import (
    ALL_FEATURES,
    MODELS_DIR,
    PERFORMANCE_TARGET,
    PROCESSED_DIR,
    REPORTS_DIR,
    build_preprocessor,
)

try:
    from xgboost import XGBRegressor
    HAS_XGBOOST = True
except ImportError:
    HAS_XGBOOST = False


def get_candidate_models():
    models = {
        "Linear Regression": LinearRegression(),
        "Decision Tree": DecisionTreeRegressor(max_depth=8, random_state=42),
        "Random Forest": RandomForestRegressor(n_estimators=300, max_depth=12, random_state=42, n_jobs=-1),
        "Support Vector Regressor": SVR(kernel="rbf", C=10, epsilon=0.5),
        "Gradient Boosting": GradientBoostingRegressor(n_estimators=250, max_depth=3, learning_rate=0.05, random_state=42),
    }
    if HAS_XGBOOST:
        models["XGBoost"] = XGBRegressor(
            n_estimators=300, max_depth=4, learning_rate=0.05, random_state=42, verbosity=0
        )
    return models


def main():
    train_df = pd.read_csv(PROCESSED_DIR / "train.csv")
    test_df = pd.read_csv(PROCESSED_DIR / "test.csv")

    X_train, y_train = train_df[ALL_FEATURES], train_df[PERFORMANCE_TARGET]
    X_test, y_test = test_df[ALL_FEATURES], test_df[PERFORMANCE_TARGET]

    results = []
    fitted_pipelines = {}

    for name, model in get_candidate_models().items():
        pipeline = Pipeline(steps=[("preprocessor", build_preprocessor()), ("model", model)])

        t0 = time.time()
        pipeline.fit(X_train, y_train)
        train_time = time.time() - t0

        preds = pipeline.predict(X_test)
        mae = mean_absolute_error(y_test, preds)
        rmse = float(np.sqrt(mean_squared_error(y_test, preds)))
        r2 = r2_score(y_test, preds)

        cv_scores = cross_val_score(pipeline, X_train, y_train, cv=KFold(5, shuffle=True, random_state=42), scoring="r2")

        results.append(
            {
                "model": name,
                "MAE": round(mae, 3),
                "RMSE": round(rmse, 3),
                "R2": round(r2, 4),
                "CV_R2_mean": round(cv_scores.mean(), 4),
                "CV_R2_std": round(cv_scores.std(), 4),
                "train_time_sec": round(train_time, 3),
            }
        )
        fitted_pipelines[name] = pipeline
        print(f"[{name}] MAE={mae:.2f}  RMSE={rmse:.2f}  R2={r2:.3f}  CV_R2={cv_scores.mean():.3f}")

    comparison_df = pd.DataFrame(results).sort_values("R2", ascending=False).reset_index(drop=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    comparison_df.to_csv(REPORTS_DIR / "performance_model_comparison.csv", index=False)

    best_name = comparison_df.iloc[0]["model"]
    best_pipeline = fitted_pipelines[best_name]
    print(f"\nBest performance model: {best_name}")

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(best_pipeline, MODELS_DIR / "performance_model.pkl")

    # --- Feature importance (best-effort; only for models that expose it) ---
    feature_names = _get_output_feature_names(best_pipeline)
    model_step = best_pipeline.named_steps["model"]
    importances = None
    if hasattr(model_step, "feature_importances_"):
        importances = model_step.feature_importances_
    elif hasattr(model_step, "coef_"):
        importances = np.abs(model_step.coef_)

    if importances is not None:
        imp_df = pd.DataFrame({"feature": feature_names, "importance": importances})
        imp_df = imp_df.sort_values("importance", ascending=False).head(12)
        fig, ax = plt.subplots(figsize=(7, 5))
        ax.barh(imp_df["feature"][::-1], imp_df["importance"][::-1], color="#4361ee")
        ax.set_title(f"Top Feature Importances — {best_name} (Performance Model)")
        fig.tight_layout()
        fig.savefig(REPORTS_DIR / "figures" / "performance_feature_importance.png", dpi=140)
        plt.close(fig)
        imp_df.to_csv(REPORTS_DIR / "performance_feature_importance.csv", index=False)

    # --- Actual vs predicted scatter for the best model ---
    preds_best = best_pipeline.predict(X_test)
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.scatter(y_test, preds_best, alpha=0.4, color="#3a0ca3")
    lims = [0, 100]
    ax.plot(lims, lims, "r--", linewidth=1)
    ax.set_xlabel("Actual Final Marks")
    ax.set_ylabel("Predicted Final Marks")
    ax.set_title(f"Actual vs Predicted — {best_name}")
    fig.tight_layout()
    fig.savefig(REPORTS_DIR / "figures" / "performance_actual_vs_predicted.png", dpi=140)
    plt.close(fig)

    metrics = {
        "best_model": best_name,
        "has_xgboost": HAS_XGBOOST,
        "comparison": comparison_df.to_dict(orient="records"),
        "best_model_metrics": comparison_df.iloc[0].to_dict(),
    }
    with open(MODELS_DIR / "performance_metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)

    print(f"Saved best model -> {MODELS_DIR / 'performance_model.pkl'}")
    print(f"Saved comparison -> {REPORTS_DIR / 'performance_model_comparison.csv'}")


def _get_output_feature_names(pipeline):
    preprocessor = pipeline.named_steps["preprocessor"]
    try:
        return list(preprocessor.get_feature_names_out())
    except Exception:
        return [f"f{i}" for i in range(pipeline.named_steps["model"].n_features_in_)]


if __name__ == "__main__":
    main()
