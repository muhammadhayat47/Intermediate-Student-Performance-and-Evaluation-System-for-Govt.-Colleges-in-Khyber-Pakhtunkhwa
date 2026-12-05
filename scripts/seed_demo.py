"""
seed_demo.py
------------
Fills the project with believable DEMO records so every page has something
to show when you present to your teacher / supervisor.

What it adds
  * users            - 3 approved teacher accounts + 2 accounts "waiting for
                       approval" (so you can demo the approve / remove feature)
  * login_attempts   - a few past successful and failed sign-in attempts
  * complaints.csv   - 8 student complaints (some Open, some Resolved) that use
                       REAL roll numbers and names from your student data

What it never touches
  * your student CSV files, the trained models, the reports, the admin account,
    or any real complaint / user that already exists.
  * It sends NO SMS and NO e-mail.

Run it from the project folder:

    python scripts\\seed_demo.py            # add the demo records
    python scripts\\seed_demo.py --status   # show what is currently loaded
    python scripts\\seed_demo.py --clear    # remove ONLY the demo records again
    python scripts\\seed_demo.py --reset    # clear, then add them fresh

Every record it creates is remembered in data/demo_seed_state.json, so
--clear removes exactly those records and nothing else. Running the script
twice never creates duplicates.

Demo password for the demo accounts: Demo@12345
"""

import argparse
import csv
import json
import random
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "users.db"
COMPLAINTS = ROOT / "data" / "complaints.csv"
CLEAN_CSV = ROOT / "data" / "processed" / "student_data_clean.csv"
STATE = ROOT / "data" / "demo_seed_state.json"

COMPLAINT_COLUMNS = ["complaint_id", "submitted_at", "roll_no", "student_name", "message", "status"]
DEMO_PASSWORD = "Demo@12345"
FALLBACK_STUDENT = ("CS-1-0001", "Demo Student")

# (email, full name, role, approved?)
DEMO_USERS = [
    ("imran.khan@demo.local", "Prof. Imran Khan (Computer Science)", "teacher", True),
    ("sadia.noor@demo.local", "Madam Sadia Noor (Pre-Medical)", "teacher", True),
    ("fazal.wahid@demo.local", "Mr. Fazal Wahid (FA)", "teacher", True),
    ("hidayat.shah@demo.local", "Mr. Hidayat Shah (waiting for approval)", "teacher", False),
    ("rukhsana.bibi@demo.local", "Madam Rukhsana Bibi (waiting for approval)", "teacher", False),
]

# (message, status)
DEMO_COMPLAINTS = [
    ("My attendance for last month is recorded wrongly. I was present on all days.", "Open"),
    ("Please re-check my mid-term marks. One answer does not seem to be counted.", "Open"),
    ("We did not receive the SMS about the parents meeting. My father's number may have changed.", "Open"),
    ("Request to change my section to the evening shift because of my part-time job.", "Open"),
    ("I want to know why my dropout risk is shown as High on the dashboard.", "Open"),
    ("My roll number is shown with the wrong program in the class list.", "Resolved"),
    ("The quiz marks of last week are not uploaded yet.", "Resolved"),
    ("Please correct the spelling of my father's name in the record.", "Resolved"),
]


# ----------------------------------------------------------------- helpers

def _fmt(dt: datetime) -> str:
    """Same text format SQLAlchemy uses for DateTime columns in SQLite."""
    return dt.strftime("%Y-%m-%d %H:%M:%S.%f")


def _load_state() -> dict:
    if STATE.exists():
        try:
            return json.loads(STATE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return {"emails": [], "complaint_ids": []}


def _save_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _real_students(n: int) -> list:
    """n (roll_no, name) pairs taken from the real student data."""
    pairs = []
    if CLEAN_CSV.exists():
        seen = set()
        with open(CLEAN_CSV, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                roll, name = row.get("roll_no"), row.get("student_name")
                if roll and name and roll not in seen:
                    seen.add(roll)
                    pairs.append((roll, name))
    if not pairs:
        return [FALLBACK_STUDENT] * n
    return random.Random(2026).sample(pairs, min(n, len(pairs)))


def _read_complaints() -> list:
    if not COMPLAINTS.exists():
        return []
    with open(COMPLAINTS, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _write_complaints(rows: list) -> None:
    COMPLAINTS.parent.mkdir(parents=True, exist_ok=True)
    with open(COMPLAINTS, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COMPLAINT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _connect() -> sqlite3.Connection:
    if not DB.exists():
        sys.exit(f"Database not found: {DB}\nStart the app once (start.bat) so it creates the database, then run this again.")
    con = sqlite3.connect(DB)
    has_users = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
    if not has_users:
        con.close()
        sys.exit("The 'users' table does not exist yet. Start the app once (start.bat), then run this again.")
    return con


def _unique_username(con: sqlite3.Connection, email: str) -> str:
    base = email.split("@")[0].lower().replace("-", "_")[:24]
    name, n = base, 1
    while con.execute("SELECT 1 FROM users WHERE username = ?", (name,)).fetchone():
        n += 1
        name = f"{base[:22]}{n}"
    return name


# ----------------------------------------------------------------- actions

def seed() -> None:
    state = _load_state()
    now = datetime.utcnow()
    added_users = added_attempts = added_complaints = 0

    # ---- users + login attempts (SQLite) ----
    con = _connect()
    try:
        has_attempts = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='login_attempts'"
        ).fetchone()
        pw_hash = generate_password_hash(DEMO_PASSWORD, method="pbkdf2:sha256", salt_length=16)
        rng = random.Random(7)

        for i, (email, full_name, role, approved) in enumerate(DEMO_USERS):
            if con.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
                continue  # already there (or a real account uses this e-mail)
            created = now - timedelta(days=20 - 3 * i)
            last_login = (now - timedelta(days=rng.randint(0, 4), hours=rng.randint(0, 10))) if approved else None
            con.execute(
                "INSERT INTO users (username, email, password_hash, full_name, role, is_active, "
                "created_at, last_login, last_ip) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    _unique_username(con, email), email, pw_hash, full_name, role,
                    1 if approved else 0, _fmt(created),
                    _fmt(last_login) if last_login else None,
                    "127.0.0.1" if approved else None,
                ),
            )
            state["emails"].append(email)
            added_users += 1

            if has_attempts and approved:
                for _ in range(rng.randint(3, 5)):
                    when = now - timedelta(days=rng.randint(1, 14), hours=rng.randint(0, 20))
                    con.execute(
                        "INSERT INTO login_attempts (username, ip_address, success, attempted_at) VALUES (?, ?, ?, ?)",
                        (email, "127.0.0.1", 1, _fmt(when)),
                    )
                    added_attempts += 1
                # one old failed attempt from a made-up address (backdated, so nobody is rate-limited)
                con.execute(
                    "INSERT INTO login_attempts (username, ip_address, success, attempted_at) VALUES (?, ?, ?, ?)",
                    (email, "192.0.2.15", 0, _fmt(now - timedelta(days=rng.randint(5, 12)))),
                )
                added_attempts += 1
        con.commit()
    finally:
        con.close()

    # ---- complaints (CSV) ----
    if state["complaint_ids"]:
        print("Demo complaints are already loaded - skipping them (use --reset to reload).")
    else:
        rows = _read_complaints()
        next_id = max((int(r["complaint_id"]) for r in rows), default=0) + 1
        students = _real_students(len(DEMO_COMPLAINTS))
        for i, ((message, status), (roll, name)) in enumerate(zip(DEMO_COMPLAINTS, students)):
            when = datetime.now() - timedelta(days=len(DEMO_COMPLAINTS) - i, hours=(i * 5) % 11)
            rows.append(
                {
                    "complaint_id": next_id,
                    "submitted_at": when.strftime("%Y-%m-%d %H:%M"),
                    "roll_no": roll,
                    "student_name": name,
                    "message": message,
                    "status": status,
                }
            )
            state["complaint_ids"].append(next_id)
            next_id += 1
            added_complaints += 1
        _write_complaints(rows)

    _save_state(state)

    print("\nDemo data loaded")
    print("-" * 40)
    print(f"  user accounts added   : {added_users}")
    print(f"  login attempts added  : {added_attempts}")
    print(f"  complaints added      : {added_complaints}")
    print(f"\nDemo account password   : {DEMO_PASSWORD}")
    print("Open the app and look at: Users page, Complaints page, Dashboard (open complaints).")
    print("To remove everything again: python scripts\\seed_demo.py --clear")


def clear() -> None:
    state = _load_state()
    emails = state.get("emails", [])
    ids = {str(i) for i in state.get("complaint_ids", [])}
    removed_users = removed_attempts = removed_complaints = 0

    if emails and DB.exists():
        con = sqlite3.connect(DB)
        try:
            has_attempts = con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='login_attempts'"
            ).fetchone()
            for email in emails:
                if has_attempts:
                    removed_attempts += con.execute("DELETE FROM login_attempts WHERE username = ?", (email,)).rowcount
                removed_users += con.execute("DELETE FROM users WHERE email = ?", (email,)).rowcount
            con.commit()
        finally:
            con.close()

    if ids and COMPLAINTS.exists():
        rows = _read_complaints()
        kept = [r for r in rows if r["complaint_id"] not in ids]
        removed_complaints = len(rows) - len(kept)
        _write_complaints(kept)

    if STATE.exists():
        STATE.unlink()

    print("\nDemo data removed")
    print("-" * 40)
    print(f"  user accounts removed  : {removed_users}")
    print(f"  login attempts removed : {removed_attempts}")
    print(f"  complaints removed     : {removed_complaints}")


def status() -> None:
    state = _load_state()
    print("\nDemo data currently loaded")
    print("-" * 40)
    print(f"  demo user accounts : {len(state.get('emails', []))}")
    print(f"  demo complaints    : {len(state.get('complaint_ids', []))}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Add or remove demo records for presentations.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--clear", action="store_true", help="remove only the demo records")
    group.add_argument("--reset", action="store_true", help="remove the demo records, then add them again")
    group.add_argument("--status", action="store_true", help="show what is loaded")
    args = parser.parse_args()

    if args.clear:
        clear()
    elif args.status:
        status()
    elif args.reset:
        clear()
        seed()
    else:
        seed()
    return 0


if __name__ == "__main__":
    sys.exit(main())
