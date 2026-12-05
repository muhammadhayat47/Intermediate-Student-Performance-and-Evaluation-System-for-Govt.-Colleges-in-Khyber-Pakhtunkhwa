"""
send_reports.py
---------------
Generates and submits the automatic performance-evaluation reports
(administration, teaching staff, students, parents) WITHOUT opening the
dashboard. Schedule this with Windows Task Scheduler to make report
submission fully automatic, e.g. every Monday morning:

    venv\\Scripts\\python.exe scripts\\send_reports.py

Reports are always saved to reports/outbox/<timestamp>/ and are e-mailed to
administration/staff if SMTP settings and data/recipients.json are set up
(see app/backend/report_service.py).
"""

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "backend"))

import college_analytics as ca  # noqa: E402
import report_service  # noqa: E402


def main():
    clean_path = ROOT / "data" / "processed" / "student_data_clean.csv"
    if not clean_path.exists():
        sys.exit("No processed data found. Run: python scripts/run_pipeline.py --force")
    df = pd.read_csv(clean_path)
    if not ca.has_required_columns(df):
        sys.exit("Processed data is out of date. Run: python scripts/run_pipeline.py --force")

    reports = report_service.build_all(df)
    result = report_service.deliver(reports)

    print(f"Reports generated : {len(reports)}")
    print(f"Saved to          : {result['folder']}")
    print(f"E-mailed          : {result['emailed']}")
    if result["skipped_no_smtp"]:
        print(f"Not e-mailed (SMTP not configured): {result['skipped_no_smtp']}")
    for err in result["errors"]:
        print(f"E-mail error: {err}")


if __name__ == "__main__":
    main()
