"""
predictor.py
------------
Loads the trained performance & dropout pipelines (and their metrics/
feature-importance artifacts) once at import time, and exposes a single
`predict_student(input_dict)` function used by the Flask routes.

Explainability approach
------------------------
Two complementary layers are used (this is explicitly noted in the UI so it
is not mis-represented as more than it is):

  1. GLOBAL explainability — the actual `feature_importances_` /
     coefficients learned by the best model, shown as bar charts on the
     Analytics page (reports/*_feature_importance.csv).

  2. PER-STUDENT explanation — a transparent, rule-based comparison of the
     submitted student's values against dataset benchmarks (median /
     25th / 75th percentile, computed from the real training data), used
     to surface plain-language "contributing factors" for that specific
     prediction. This is a common, defensible lightweight alternative to
     full SHAP/LIME explanations for a project of this scope.
"""

import json
from pathlib import Path

import joblib
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
MODELS_DIR = ROOT / "models"
PROCESSED_DIR = ROOT / "data" / "processed"
REPORTS_DIR = ROOT / "reports"

NUMERIC_FEATURES = [
    "age",
    "distance_from_institution_km",
    "attendance_percentage",
    "study_hours_per_week",
    "class_participation_score",
    "discipline_score",
    "previous_gpa_pct",
    "assignment_marks_avg",
    "quiz_marks_avg",
    "midterm_marks",
    "failed_subjects_count",
]
CATEGORICAL_FEATURES = [
    "gender",
    "program",
    "parental_education",
    "family_income_level",
    "internet_access",
    "part_time_job",
    "extra_curricular_activity",
]
ALL_FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES

FRIENDLY_NAMES = {
    "attendance_percentage": "Attendance",
    "study_hours_per_week": "Weekly study hours",
    "class_participation_score": "Class participation",
    "discipline_score": "Discipline / uniform score",
    "previous_gpa_pct": "Previous academic record",
    "assignment_marks_avg": "Assignment marks",
    "quiz_marks_avg": "Quiz marks",
    "midterm_marks": "Midterm marks",
    "failed_subjects_count": "Failed subjects",
    "distance_from_institution_km": "Distance from institution",
    "program": "Program",
    "family_income_level": "Family income level",
    "internet_access": "Internet access",
    "part_time_job": "Part-time job",
    "parental_education": "Parental education",
    "extra_curricular_activity": "Extra-curricular involvement",
}


def _load_json(path):
    if not path.exists():
        return None
    with open(path) as f:
        return json.load(f)


class Predictor:
    def __init__(self):
        self.ready = False
        self.error = None
        try:
            self.performance_model = joblib.load(MODELS_DIR / "performance_model.pkl")
            self.dropout_model = joblib.load(MODELS_DIR / "dropout_model.pkl")
            self.performance_metrics = _load_json(MODELS_DIR / "performance_metrics.json")
            self.dropout_metrics = _load_json(MODELS_DIR / "dropout_metrics.json")
            self.benchmarks = self._compute_benchmarks()
            self.ready = True
        except FileNotFoundError as e:
            self.error = str(e)

    def _compute_benchmarks(self):
        clean_path = PROCESSED_DIR / "student_data_clean.csv"
        if not clean_path.exists():
            return {}
        df = pd.read_csv(clean_path)
        stats = {}
        for col in NUMERIC_FEATURES:
            stats[col] = {
                "p25": float(df[col].quantile(0.25)),
                "median": float(df[col].median()),
                "p75": float(df[col].quantile(0.75)),
            }
        return stats

    @staticmethod
    def _performance_category(marks: float) -> str:
        if marks >= 85:
            return "Excellent"
        if marks >= 70:
            return "Good"
        if marks >= 50:
            return "Average"
        return "Poor"

    def _contributing_factors(self, student: dict):
        """Rule-based, per-student explanation (see module docstring).
        Risk factors are phrased to line up with the project's own
        justifiable-cause taxonomy (Absent / Disobedient / Fail in
        Mid-term) wherever applicable."""
        factors = []
        b = self.benchmarks

        def flag(cond, text, kind):
            if cond:
                factors.append({"text": text, "type": kind})

        att = student["attendance_percentage"]
        if b:
            flag(att < b["attendance_percentage"]["p25"], f"Attendance ({att}%) is well below the typical range — Absent.", "risk")
            flag(att >= b["attendance_percentage"]["p75"], f"Attendance ({att}%) is strong, above most peers.", "support")

        fails = student["failed_subjects_count"]
        flag(fails >= 3, f"{fails} previously failed subject(s) — Fail in Mid-term risk signal.", "risk")
        flag(fails == 0, "No previously failed subjects.", "support")

        study = student["study_hours_per_week"]
        if b:
            flag(study < b["study_hours_per_week"]["p25"], f"Weekly study time ({study}h) is low compared to peers.", "risk")
            flag(study >= b["study_hours_per_week"]["p75"], f"Weekly study time ({study}h) is above average.", "support")

        part = student["class_participation_score"]
        if b:
            flag(part < b["class_participation_score"]["p25"], "Class participation score is low.", "risk")
            flag(part >= b["class_participation_score"]["p75"], "Class participation score is high.", "support")

        discipline = student.get("discipline_score")
        if discipline is not None and b.get("discipline_score"):
            flag(discipline < 4, f"Discipline/uniform score ({discipline}/10) is low — Disobedient.", "risk")
            flag(discipline >= b["discipline_score"]["p75"], "Discipline/uniform compliance is strong.", "support")

        gpa = student["previous_gpa_pct"]
        if b:
            flag(gpa < b["previous_gpa_pct"]["p25"], "Previous academic record is below average.", "risk")
            flag(gpa >= b["previous_gpa_pct"]["p75"], "Previous academic record is strong.", "support")

        if student["family_income_level"] == "Low":
            factors.append({"text": "Family income level is Low — associated with higher dropout risk in the data.", "type": "risk"})
        if student["internet_access"] == "No":
            factors.append({"text": "No reliable internet access at home.", "type": "risk"})
        if student["part_time_job"] == "Yes":
            factors.append({"text": "Balancing a part-time job alongside studies.", "type": "risk"})
        if student["parental_education"] in ("Graduate", "Postgraduate"):
            factors.append({"text": "Higher parental education level — associated with stronger support systems.", "type": "support"})

        # Keep it readable: cap at 6, prioritizing risk factors first
        factors.sort(key=lambda f: 0 if f["type"] == "risk" else 1)
        return factors[:6]

    def predict_frame(self, df: pd.DataFrame) -> pd.DataFrame:
        """Vectorised prediction for many students at once (used by the
        college-wide pages, where calling predict() row by row would be slow).
        Returns a DataFrame aligned with df's index with columns:
        predicted_marks, predicted_category, predicted_dropout, high_risk_prob."""
        if not self.ready:
            raise RuntimeError(
                "Models are not trained yet. Run `python scripts/run_pipeline.py` first."
            )
        X = df[ALL_FEATURES]
        marks = pd.Series(self.performance_model.predict(X), index=df.index).clip(0, 100).round(1)
        out = pd.DataFrame(index=df.index)
        out["predicted_marks"] = marks
        out["predicted_category"] = marks.map(self._performance_category)
        out["predicted_dropout"] = self.dropout_model.predict(X)
        if hasattr(self.dropout_model, "predict_proba"):
            classes = list(self.dropout_model.classes_)
            probs = self.dropout_model.predict_proba(X)
            out["high_risk_prob"] = probs[:, classes.index("High")] if "High" in classes else 0.0
        else:
            out["high_risk_prob"] = (out["predicted_dropout"] == "High").astype(float)
        return out

    def predict(self, raw_input: dict) -> dict:
        if not self.ready:
            raise RuntimeError(
                "Models are not trained yet. Run `python scripts/run_pipeline.py` first."
            )

        row = {k: raw_input[k] for k in ALL_FEATURES}
        X = pd.DataFrame([row])

        predicted_marks = float(self.performance_model.predict(X)[0])
        predicted_marks = max(0.0, min(100.0, predicted_marks))
        performance_category = self._performance_category(predicted_marks)

        dropout_pred = self.dropout_model.predict(X)[0]
        proba = None
        if hasattr(self.dropout_model, "predict_proba"):
            classes = list(self.dropout_model.classes_)
            probs = self.dropout_model.predict_proba(X)[0]
            proba = {cls: round(float(p), 4) for cls, p in zip(classes, probs)}

        factors = self._contributing_factors(row)

        return {
            "predicted_marks": round(predicted_marks, 1),
            "performance_category": performance_category,
            "dropout_risk": str(dropout_pred),
            "dropout_probabilities": proba,
            "contributing_factors": factors,
            "input_echo": row,
        }


predictor = Predictor()
