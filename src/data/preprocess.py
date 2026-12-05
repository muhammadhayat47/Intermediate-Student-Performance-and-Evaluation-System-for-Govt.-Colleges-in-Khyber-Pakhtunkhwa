"""
preprocess.py
-------------
Cleans the raw student dataset:
  - drops exact duplicate rows
  - imputes missing numeric values (median) — flagged, not silently guessed
  - clips extreme outliers using the IQR rule
  - performs sanity-range checks (e.g. attendance must be 0-100)
  - writes a clean CSV to data/processed/student_data_clean.csv
  - writes a train/test split (80/20, stratified on dropout_risk) to
    data/processed/train.csv and data/processed/test.csv

This step deliberately keeps categorical columns as human-readable strings
(e.g. "Low"/"Medium"/"High") — encoding is handled later, inside each model's
own sklearn Pipeline, so the saved model can accept raw form input directly.
"""

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[2]
RAW_PATH = ROOT / "data" / "raw" / "student_data.csv"
PROCESSED_DIR = ROOT / "data" / "processed"

NUMERIC_COLS = [
    "age",
    "distance_from_institution_km",
    "attendance_percentage",
    "class_attendance_percentage",
    "midterm_attendance_percentage",
    "quiz_attendance_percentage",
    "study_hours_per_week",
    "class_participation_score",
    "discipline_score",
    "previous_gpa_pct",
    "assignment_marks_avg",
    "quiz_marks_avg",
    "midterm_marks",
    "failed_subjects_count",
    "final_marks",
]

PERCENT_BOUNDED_COLS = [
    "attendance_percentage",
    "class_attendance_percentage",
    "midterm_attendance_percentage",
    "quiz_attendance_percentage",
    "previous_gpa_pct",
    "assignment_marks_avg",
    "quiz_marks_avg",
    "midterm_marks",
    "final_marks",
]


def load_raw() -> pd.DataFrame:
    if not RAW_PATH.exists():
        raise FileNotFoundError(
            f"Raw dataset not found at {RAW_PATH}. Run `python src/data/generate_dataset.py` "
            "first, or place your own dataset at that path."
        )
    return pd.read_csv(RAW_PATH)


def clean(df: pd.DataFrame) -> pd.DataFrame:
    report = {}

    before = len(df)
    df = df.drop_duplicates(subset=[c for c in df.columns if c != "student_id"]).copy()
    report["duplicates_removed"] = before - len(df)

    # Impute missing numeric values with the column median
    missing_before = df[NUMERIC_COLS].isna().sum().sum()
    for col in NUMERIC_COLS:
        if df[col].isna().any():
            df[col] = df[col].fillna(df[col].median())
    report["numeric_values_imputed"] = int(missing_before)

    # Clip out-of-range percentage-like columns to [0, 100]
    for col in PERCENT_BOUNDED_COLS:
        df[col] = df[col].clip(lower=0, upper=100)
    df["discipline_score"] = df["discipline_score"].clip(lower=0, upper=10)

    df["age"] = df["age"].clip(lower=16, upper=40)
    df["failed_subjects_count"] = df["failed_subjects_count"].clip(lower=0, upper=10).round().astype(int)

    # IQR-based outlier clipping for continuous columns (keeps rows, just tames extremes)
    for col in ["distance_from_institution_km", "study_hours_per_week"]:
        q1, q3 = df[col].quantile([0.25, 0.75])
        iqr = q3 - q1
        lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        df[col] = df[col].clip(lower=max(lower, 0), upper=upper)

    df = df.reset_index(drop=True)
    return df, report


def add_derived_features(df: pd.DataFrame) -> pd.DataFrame:
    """Light feature engineering used across both models, plus a
    'primary_cause' column that classifies each flagged student into the
    project's own justifiable-cause taxonomy (Absent / Disobedient / Fail
    in Mid-term / Absent in Mid-term), for display in reports and alerts.
    """
    df = df.copy()
    df["avg_assessment_score"] = df[["assignment_marks_avg", "quiz_marks_avg", "midterm_marks"]].mean(axis=1)
    df["attendance_band"] = pd.cut(
        df["attendance_percentage"],
        bins=[-1, 60, 75, 90, 101],
        labels=["Very Low", "Low", "Good", "Excellent"],
    ).astype(str)
    df["performance_category"] = pd.cut(
        df["final_marks"],
        bins=[-1, 49.999, 69.999, 84.999, 100],
        labels=["Poor", "Average", "Good", "Excellent"],
    ).astype(str)

    def classify_cause(row):
        causes = []
        if row["class_attendance_percentage"] < 60:
            causes.append("Absent")
        if row["discipline_score"] < 4:
            causes.append("Disobedient")
        if row["midterm_marks"] < 50:
            causes.append("Fail in Mid-term")
        if row["midterm_attendance_percentage"] < 60:
            causes.append("Absent in Mid-term")
        return "; ".join(causes) if causes else "No concerns flagged"

    df["primary_cause"] = df.apply(classify_cause, axis=1)
    return df


def split_and_save(df: pd.DataFrame):
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(PROCESSED_DIR / "student_data_clean.csv", index=False)

    train_df, test_df = train_test_split(
        df, test_size=0.2, random_state=42, stratify=df["dropout_risk"]
    )
    train_df.to_csv(PROCESSED_DIR / "train.csv", index=False)
    test_df.to_csv(PROCESSED_DIR / "test.csv", index=False)
    return train_df, test_df


def main():
    df = load_raw()
    df, report = clean(df)
    df = add_derived_features(df)
    train_df, test_df = split_and_save(df)

    print("=== Preprocessing report ===")
    for k, v in report.items():
        print(f"  {k}: {v}")
    print(f"  final row count: {len(df)}")
    print(f"  train rows: {len(train_df)} | test rows: {len(test_df)}")
    print(f"Saved -> {PROCESSED_DIR / 'student_data_clean.csv'}")
    print(f"Saved -> {PROCESSED_DIR / 'train.csv'}")
    print(f"Saved -> {PROCESSED_DIR / 'test.csv'}")


if __name__ == "__main__":
    main()
