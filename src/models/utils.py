"""
utils.py
--------
Shared constants and helpers used by both the performance-prediction and
dropout-prediction model-training scripts, and by the Flask app at
inference time.
"""

from pathlib import Path

from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = ROOT / "data" / "processed"
MODELS_DIR = ROOT / "models"
REPORTS_DIR = ROOT / "reports"

# Feature columns shared by both models (raw, human-readable form input)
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

PERFORMANCE_TARGET = "final_marks"
DROPOUT_TARGET = "dropout_risk"

CATEGORY_ORDER = {
    "gender": ["Male", "Female"],
    "program": ["FA", "Computer Science", "Pre-Medical", "Pre-Engineering"],
    "parental_education": ["No_Formal_Education", "Primary", "Secondary", "Graduate", "Postgraduate"],
    "family_income_level": ["Low", "Medium", "High"],
    "internet_access": ["Yes", "No"],
    "part_time_job": ["Yes", "No"],
    "extra_curricular_activity": ["Yes", "No"],
}

DROPOUT_CLASS_ORDER = ["Low", "Medium", "High"]


def build_preprocessor() -> ColumnTransformer:
    """Builds the shared preprocessing block (imputation + scaling + one-hot)
    that gets embedded as the first step of every model Pipeline. Because
    it lives inside the saved Pipeline object, the Flask app can call
    `pipeline.predict(raw_dataframe)` directly on raw form input — no
    separate encoder/scaler files to keep in sync."""

    numeric_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore")),
        ]
    )
    preprocessor = ColumnTransformer(
        transformers=[
            ("num", numeric_transformer, NUMERIC_FEATURES),
            ("cat", categorical_transformer, CATEGORICAL_FEATURES),
        ]
    )
    return preprocessor


def performance_category(marks: float) -> str:
    if marks >= 85:
        return "Excellent"
    if marks >= 70:
        return "Good"
    if marks >= 50:
        return "Average"
    return "Poor"
