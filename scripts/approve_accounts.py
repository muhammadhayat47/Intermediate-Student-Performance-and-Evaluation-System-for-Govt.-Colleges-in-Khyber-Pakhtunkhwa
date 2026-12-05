"""
approve_accounts.py
-------------------
Approves accounts that are stuck on "Your account is waiting for approval by an
administrator", straight in the database - no need to sign in as the admin.

Run it from the project folder:

    python scripts\approve_accounts.py                      # approve everyone who is waiting
    python scripts\approve_accounts.py a@gmail.com b@x.com  # approve only these emails

It only switches the account on (is_active = 1). Passwords and roles are not touched.
"""

import sqlite3
import sys
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "data" / "users.db"


def main() -> int:
    if not DB.exists():
        print(f"Database not found: {DB}")
        return 1

    wanted = [a.strip().lower() for a in sys.argv[1:]]
    con = sqlite3.connect(DB)
    try:
        waiting = con.execute(
            "SELECT id, email, full_name FROM users WHERE is_active = 0 ORDER BY id"
        ).fetchall()
        if wanted:
            waiting = [row for row in waiting if row[1].lower() in wanted]

        if not waiting:
            print("No accounts are waiting for approval.")
            return 0

        for user_id, email, full_name in waiting:
            con.execute("UPDATE users SET is_active = 1 WHERE id = ?", (user_id,))
            print(f"Approved: {email}  ({full_name})")
        con.commit()
    finally:
        con.close()

    print("\nDone. These accounts can sign in now.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
