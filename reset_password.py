"""
reset_password.py
-----------------
Sets a new password for an account (for example when you forgot the
administrator password). Run it from the project folder:

    venv\Scripts\activate
    python reset_password.py your-email@gmail.com

It also marks the account as approved/active, so you can sign in straight away.
The password must follow the same rules as the sign-up page.
"""

import getpass
import re
import sqlite3
import sys
from pathlib import Path

from werkzeug.security import generate_password_hash

DB_PATH = Path(__file__).resolve().parent / "data" / "users.db"


def problems(password: str) -> list:
    found = []
    if len(password) < 8:
        found.append("at least 8 characters")
    if not re.search(r"[A-Z]", password):
        found.append("an uppercase letter")
    if not re.search(r"\d", password):
        found.append("a number")
    if not re.search(r"[^A-Za-z0-9]", password):
        found.append("a special character (for example ! @ # $)")
    return found


def main() -> int:
    if not DB_PATH.exists():
        print(f"Could not find {DB_PATH}. Run this from the project folder.")
        return 1

    identifier = (sys.argv[1] if len(sys.argv) > 1 else input("Email (or username) of the account: ")).strip().lower()
    con = sqlite3.connect(DB_PATH)
    row = con.execute(
        "SELECT id, username, email, role FROM users WHERE lower(email) = ? OR lower(username) = ?",
        (identifier, identifier),
    ).fetchone()
    if row is None:
        print("No account with that email or username. Existing accounts:")
        for r in con.execute("SELECT email, role FROM users ORDER BY id"):
            print(f"  {r[0]}  ({r[1]})")
        return 1

    user_id, username, email, role = row
    print(f"Account found: {email}  ({role})")

    password = getpass.getpass("New password (typing is hidden): ")
    issues = problems(password)
    if issues:
        print("That password needs " + ", ".join(issues) + ".")
        return 1
    if getpass.getpass("Type it again: ") != password:
        print("The two passwords do not match. Nothing was changed.")
        return 1

    con.execute(
        "UPDATE users SET password_hash = ?, is_active = 1 WHERE id = ?",
        (generate_password_hash(password, method="pbkdf2:sha256"), user_id),
    )
    con.commit()
    con.close()
    print("Done. Restart the app, then sign in with this email and the new password.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
