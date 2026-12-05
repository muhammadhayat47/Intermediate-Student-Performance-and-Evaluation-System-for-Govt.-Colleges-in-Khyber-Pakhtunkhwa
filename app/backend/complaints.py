"""
complaints.py
-------------
Tiny CSV-backed store for student / parent complaints and queries that
arrive through the chat assistant ("student compliance" chatbot).

Stored in data/complaints.csv so it works offline with no database.
"""

import csv
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPLAINTS_PATH = ROOT / "data" / "complaints.csv"
COLUMNS = ["complaint_id", "submitted_at", "roll_no", "student_name", "message", "status"]


def _read_all() -> list:
    if not COMPLAINTS_PATH.exists():
        return []
    with open(COMPLAINTS_PATH, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def add_complaint(roll_no: str, student_name: str, message: str) -> int:
    """Appends a complaint and returns its new ID."""
    rows = _read_all()
    new_id = (max((int(r["complaint_id"]) for r in rows), default=0)) + 1
    COMPLAINTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    is_new_file = not COMPLAINTS_PATH.exists()
    with open(COMPLAINTS_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        if is_new_file:
            writer.writeheader()
        writer.writerow(
            {
                "complaint_id": new_id,
                "submitted_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "roll_no": roll_no,
                "student_name": student_name,
                "message": message.strip(),
                "status": "Open",
            }
        )
    return new_id


def list_complaints() -> list:
    """Newest first."""
    return list(reversed(_read_all()))
