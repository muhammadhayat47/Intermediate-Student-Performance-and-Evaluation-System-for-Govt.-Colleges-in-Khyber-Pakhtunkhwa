"""
init_db.py
----------
Initialize the database with tables for user authentication.

Usage:
    python init_db.py
"""

import os
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from app import app  # the real application (accounts are set up in app.py)
from models import db, User

ROOT = Path(__file__).resolve().parents[2]


def init_database():
    """Initialize database and create tables."""
    print("\n🗄️  Database Initialization")
    print("=" * 50)

    # Create Flask app context
    os.chdir(ROOT)

    with app.app_context():
        # Create all tables
        print("📝 Creating database tables...")
        db.create_all()
        print("✅ Database tables created successfully!")

        # Count existing users
        user_count = User.query.count()
        print(f"\n📊 Current users in database: {user_count}")

        # Option to create admin user
        if user_count == 0:
            print("\n👤 No users found. Would you like to create an admin user? (y/n): ", end="")
            if input().lower() == 'y':
                create_admin_user()

        print("\n✅ Database initialization complete!")


def create_admin_user():
    """Create first admin user interactively."""
    print("\n👑 Create Admin User")
    print("-" * 50)

    while True:
        username = input("Enter admin username: ").strip().lower()
        if len(username) < 3:
            print("❌ Username must be at least 3 characters.")
            continue

        # Check if user exists
        if User.query.filter_by(username=username).first():
            print(f"❌ Username '{username}' already exists.")
            continue

        break

    while True:
        email = input("Enter admin email: ").strip().lower()
        if '@' not in email:
            print("❌ Invalid email address.")
            continue

        # Check if email exists
        if User.query.filter_by(email=email).first():
            print(f"❌ Email '{email}' already registered.")
            continue

        break

    full_name = input("Enter full name (optional): ").strip() or username

    while True:
        password = input("Enter admin password (min 8 chars): ").strip()
        if len(password) < 8:
            print("❌ Password must be at least 8 characters.")
            continue

        password_confirm = input("Confirm password: ").strip()
        if password != password_confirm:
            print("❌ Passwords don't match.")
            continue

        break

    # Create user
    try:
        admin = User(
            username=username,
            email=email,
            full_name=full_name,
            role='admin'
        )
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()

        print(f"\n✅ Admin user '{username}' created successfully!")
        print(f"   Email: {email}")
        print(f"   Role: Administrator")
        return True
    except Exception as e:
        db.session.rollback()
        print(f"\n❌ Error creating user: {str(e)}")
        return False


if __name__ == '__main__':
    init_database()
