"""
eda.py
------
Exploratory Data Analysis (EDA). Generates and saves figures to
reports/figures/ that summarize the cleaned dataset:

  - distribution of final marks
  - dropout risk class balance
  - correlation heatmap of numeric features
  - attendance vs final marks scatter
  - failed subjects vs dropout risk
  - performance category counts

These are used both in the written report and are re-used as static images
in the web dashboard's "Analytics" page.
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

ROOT = Path(__file__).resolve().parents[2]
CLEAN_PATH = ROOT / "data" / "processed" / "student_data_clean.csv"
FIG_DIR = ROOT / "reports" / "figures"

sns.set_theme(style="whitegrid", palette="deep")
PALETTE = ["#4361ee", "#3a0ca3", "#7209b7", "#f72585", "#4cc9f0"]


def save(fig, name):
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    path = FIG_DIR / name
    fig.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved -> {path}")


def main():
    df = pd.read_csv(CLEAN_PATH)

    # 1. Final marks distribution
    fig, ax = plt.subplots(figsize=(7, 4.5))
    sns.histplot(df["final_marks"], bins=25, kde=True, color=PALETTE[0], ax=ax)
    ax.set_title("Distribution of Final Marks")
    ax.set_xlabel("Final Marks (%)")
    save(fig, "final_marks_distribution.png")

    # 2. Dropout risk class balance
    fig, ax = plt.subplots(figsize=(6, 4.5))
    order = ["Low", "Medium", "High"]
    sns.countplot(x="dropout_risk", data=df, order=order, palette=PALETTE[:3], ax=ax)
    ax.set_title("Dropout Risk Class Distribution")
    save(fig, "dropout_risk_distribution.png")

    # 3. Correlation heatmap
    numeric_cols = [
        "attendance_percentage", "study_hours_per_week", "class_participation_score",
        "previous_gpa_pct", "assignment_marks_avg", "midterm_marks",
        "failed_subjects_count", "final_marks",
    ]
    fig, ax = plt.subplots(figsize=(8, 6.5))
    sns.heatmap(df[numeric_cols].corr(), annot=True, fmt=".2f", cmap="coolwarm", center=0, ax=ax)
    ax.set_title("Correlation Between Academic Features")
    save(fig, "correlation_heatmap.png")

    # 4. Attendance vs final marks
    fig, ax = plt.subplots(figsize=(7, 4.5))
    sns.scatterplot(
        x="attendance_percentage", y="final_marks", hue="dropout_risk",
        hue_order=order, palette=PALETTE[:3], data=df, alpha=0.6, ax=ax,
    )
    ax.set_title("Attendance vs Final Marks (colored by Dropout Risk)")
    save(fig, "attendance_vs_marks.png")

    # 5. Failed subjects vs dropout risk
    fig, ax = plt.subplots(figsize=(7, 4.5))
    sns.boxplot(x="dropout_risk", y="failed_subjects_count", order=order, palette=PALETTE[:3], data=df, ax=ax)
    ax.set_title("Failed Subjects by Dropout Risk Category")
    save(fig, "failed_subjects_vs_dropout.png")

    # 6. Performance category counts
    fig, ax = plt.subplots(figsize=(6, 4.5))
    perf_order = ["Poor", "Average", "Good", "Excellent"]
    sns.countplot(x="performance_category", order=perf_order, palette=PALETTE, data=df, ax=ax)
    ax.set_title("Student Performance Category Distribution")
    save(fig, "performance_category_distribution.png")

    print("EDA complete.")


if __name__ == "__main__":
    main()
