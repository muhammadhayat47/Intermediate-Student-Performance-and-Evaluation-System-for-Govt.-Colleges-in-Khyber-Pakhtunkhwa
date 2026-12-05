"""
auth.py
-------
Secure authentication module with password hashing, rate limiting,
and CSRF protection for admin login.
"""

import os
import hashlib
import secrets
from pathlib import Path
from datetime import datetime, timedelta
from functools import wraps

from flask import session, redirect, url_for, request
from werkzeug.security import generate_password_hash, check_password_hash

# In-memory rate limiting (IP-based). For production, use Redis.
LOGIN_ATTEMPTS = {}
MAX_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2 (werkzeug). Store this in your .env"""
    return generate_password_hash(password, method='pbkdf2:sha256', salt_length=16)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against its hash."""
    return check_password_hash(password_hash, password)


def get_admin_password_hash() -> str:
    """Get the admin password hash from environment.

    For first-time setup, generate a hash:
        python -c "from app.backend.auth import hash_password; print(hash_password('your-password'))"

    Then set it in .env:
        ADMIN_PASSWORD_HASH=<the-hash>

    Or for backward compatibility with plain-text ADMIN_PASSWORD:
        ADMIN_PASSWORD=<plain-password>
    """
    # Check for hashed password first (preferred)
    hashed = os.environ.get("ADMIN_PASSWORD_HASH", "")
    if hashed:
        return hashed

    # Fall back to plain-text password, hash it on-the-fly (for migration)
    plain = os.environ.get("ADMIN_PASSWORD", "")
    if plain:
        return hash_password(plain)

    return ""


def is_rate_limited(ip_address: str) -> bool:
    """Check if an IP is rate-limited after too many failed attempts."""
    if ip_address not in LOGIN_ATTEMPTS:
        return False

    attempts, locked_until = LOGIN_ATTEMPTS[ip_address]

    # If lockout period has passed, reset
    if datetime.now() > locked_until:
        del LOGIN_ATTEMPTS[ip_address]
        return False

    # Still in lockout
    if attempts >= MAX_ATTEMPTS:
        return True

    return False


def record_failed_attempt(ip_address: str):
    """Record a failed login attempt for rate limiting."""
    if ip_address not in LOGIN_ATTEMPTS:
        LOGIN_ATTEMPTS[ip_address] = [0, datetime.now()]

    attempts, _ = LOGIN_ATTEMPTS[ip_address]
    attempts += 1
    locked_until = datetime.now() + timedelta(minutes=LOCKOUT_MINUTES)
    LOGIN_ATTEMPTS[ip_address] = [attempts, locked_until]


def reset_attempts(ip_address: str):
    """Clear failed attempts after successful login."""
    if ip_address in LOGIN_ATTEMPTS:
        del LOGIN_ATTEMPTS[ip_address]


def get_secret_key() -> str:
    """The key that signs login cookies and CSRF tokens.

    Uses the SECRET_KEY environment variable if set; otherwise a random key is
    created ONCE and kept in data/secret_key.txt, so people are not signed out
    every time the server restarts. Never commit that file."""
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    path = Path(__file__).resolve().parents[2] / "data" / "secret_key.txt"
    try:
        if path.exists():
            stored = path.read_text(encoding="utf-8").strip()
            if len(stored) >= 32:
                return stored
        path.parent.mkdir(parents=True, exist_ok=True)
        key = secrets.token_hex(32)
        path.write_text(key, encoding="utf-8")
        return key
    except OSError:
        return secrets.token_hex(32)


def get_client_ip() -> str:
    """The client's IP address as seen by the server.

    X-Forwarded-For is deliberately NOT trusted: anyone can send that header
    with a made-up value, which would let them dodge the sign-in lockout.
    If the app is ever put behind a reverse proxy, configure werkzeug's
    ProxyFix for that proxy instead."""
    return request.remote_addr or "unknown"


def require_admin_login(f):
    """Decorator: redirect to login if not authenticated."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return decorated_function


def sanitize_input(user_input: str, max_length: int = 100) -> str:
    """Basic input sanitization: remove dangerous characters."""
    if not isinstance(user_input, str):
        return ""

    # Limit length
    user_input = user_input[:max_length]

    # Remove null bytes and control characters
    user_input = ''.join(ch for ch in user_input if ord(ch) >= 32 or ch == '\n')

    return user_input.strip()


def generate_csrf_token() -> str:
    """Generate a cryptographically secure CSRF token."""
    return secrets.token_hex(32)


def validate_redirect_url(url: str) -> str:
    """Prevent open redirects: only allow relative URLs starting with /"""
    if not isinstance(url, str):
        return url_for("dashboard")

    url = url.strip()

    # Only allow relative URLs
    if not url.startswith("/") or url.startswith("//"):
        return url_for("dashboard")

    # Basic validation: no null bytes, no control chars
    if any(ord(ch) < 32 for ch in url):
        return url_for("dashboard")

    return url
