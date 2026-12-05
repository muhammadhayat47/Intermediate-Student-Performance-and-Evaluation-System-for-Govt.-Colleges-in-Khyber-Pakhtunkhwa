#!/usr/bin/env python
"""
setup_security.py
-----------------
Quick setup script to help configure secure authentication.

Usage:
    python setup_security.py
"""

import sys
from pathlib import Path

def generate_password_hash():
    """Generate a secure password hash."""
    try:
        from werkzeug.security import generate_password_hash
    except ImportError:
        print("❌ Werkzeug not installed. Run: pip install -r requirements.txt")
        return None

    print("\n🔐 Generate Admin Password Hash")
    print("=" * 50)
    password = input("Enter admin password (min 8 chars): ").strip()

    if len(password) < 8:
        print("❌ Password too short. Use at least 8 characters.")
        return None

    password_confirm = input("Confirm password: ").strip()

    if password != password_confirm:
        print("❌ Passwords don't match.")
        return None

    hash_value = generate_password_hash(password, method='pbkdf2:sha256', salt_length=16)
    print(f"\n✅ Password hash generated:")
    print(f"\n{hash_value}\n")
    print("Copy this and add to .env file as:")
    print(f"ADMIN_PASSWORD_HASH={hash_value}\n")

    return hash_value


def check_dependencies():
    """Check if all required packages are installed."""
    print("\n📦 Checking dependencies...")
    print("=" * 50)

    required = {
        'flask': 'Flask',
        'flask_wtf': 'Flask-WTF',
        'flask_limiter': 'Flask-Limiter',
        'werkzeug': 'Werkzeug',
    }

    missing = []
    for module, name in required.items():
        try:
            __import__(module)
            print(f"✅ {name}")
        except ImportError:
            print(f"❌ {name} (missing)")
            missing.append(name)

    if missing:
        print(f"\n⚠️  Missing packages: {', '.join(missing)}")
        print("\nInstall with:")
        print("  pip install -r requirements.txt")
        return False

    print("\n✅ All dependencies installed!")
    return True


def create_env_file():
    """Create .env file from .env.example."""
    root = Path(__file__).parent
    env_example = root / ".env.example"
    env_file = root / ".env"

    print("\n📝 Setting up .env file")
    print("=" * 50)

    if env_file.exists():
        print(f"⚠️  .env already exists at {env_file}")
        return env_file

    if not env_example.exists():
        print(f"❌ .env.example not found at {env_example}")
        return None

    import shutil
    shutil.copy(env_example, env_file)
    print(f"✅ Created {env_file}")
    print("⚠️  Edit .env and add your ADMIN_PASSWORD_HASH or ADMIN_PASSWORD")

    return env_file


def main():
    print("\n" + "=" * 50)
    print("🔐 Student Insight - Secure Setup")
    print("=" * 50)

    # Check dependencies
    if not check_dependencies():
        print("\n❌ Cannot proceed without dependencies.")
        sys.exit(1)

    # Create .env file
    env_file = create_env_file()

    # Generate password hash
    print("\nWould you like to generate a password hash? (y/n): ", end="")
    if input().lower() == 'y':
        generate_password_hash()

    print("\n" + "=" * 50)
    print("✅ Setup complete!")
    print("=" * 50)
    print("\nNext steps:")
    print("1. Edit .env and add ADMIN_PASSWORD_HASH")
    print("2. Run: python app/backend/app.py")
    print("3. Visit: http://localhost:5000/login")
    print("\nFor more details, see SECURITY_SETUP.md\n")


if __name__ == "__main__":
    main()
