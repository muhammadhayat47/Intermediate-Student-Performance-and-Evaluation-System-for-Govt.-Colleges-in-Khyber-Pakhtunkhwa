"""
run_pipeline.py
-----------------
Runs the entire ML pipeline end-to-end, in order:

  1. Generate the dataset (skipped if data/raw/student_data.csv already exists
     — delete it, or pass --force, to regenerate)
  2. Preprocess / clean the data
  3. Run exploratory data analysis (saves figures)
  4. Train + compare performance-prediction models
  5. Train + compare dropout-risk models

Usage:
    python scripts/run_pipeline.py
    python scripts/run_pipeline.py --force   # regenerate the synthetic dataset
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DATA = ROOT / "data" / "raw" / "student_data.csv"


def run(step_name, cmd, cwd=None):
    print("\n" + "=" * 70)
    print(f"STEP: {step_name}")
    print("=" * 70)
    result = subprocess.run(cmd, cwd=cwd or ROOT)
    if result.returncode != 0:
        print(f"\n[FAILED] Step '{step_name}' exited with code {result.returncode}.")
        sys.exit(result.returncode)


def main():
    force = "--force" in sys.argv

    if force or not RAW_DATA.exists():
        run("1/5 Generate dataset", [sys.executable, "src/data/generate_dataset.py"])
    else:
        print(f"Dataset already exists at {RAW_DATA} — skipping generation (use --force to regenerate).")

    run("2/5 Preprocess data", [sys.executable, "src/data/preprocess.py"])
    run("3/5 Exploratory data analysis", [sys.executable, "src/visualization/eda.py"])
    run("4/5 Train performance model", [sys.executable, "train_performance_model.py"], cwd=ROOT / "src" / "models")
    run("5/5 Train dropout model", [sys.executable, "train_dropout_model.py"], cwd=ROOT / "src" / "models")

    print("\n" + "=" * 70)
    print("PIPELINE COMPLETE")
    print("=" * 70)
    print("Trained models saved in: models/")
    print("Reports & figures saved in: reports/")
    print("\nNext step: launch the dashboard with:")
    print("    python app/backend/app.py")


if __name__ == "__main__":
    main()
