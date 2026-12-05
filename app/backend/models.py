"""
models.py
---------
Database models for user authentication and authorization.
"""

from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

db = SQLAlchemy()


class User(UserMixin, db.Model):
    """User model for authentication."""
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120), nullable=True)
    role = db.Column(db.String(20), default='user')  # 'admin', 'teacher', 'user'
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime, nullable=True)
    last_ip = db.Column(db.String(45), nullable=True)  # IPv6 support

    def set_password(self, password: str):
        """Hash and set password."""
        self.password_hash = generate_password_hash(
            password, method='pbkdf2:sha256', salt_length=16
        )

    def check_password(self, password: str) -> bool:
        """Check password against hash."""
        return check_password_hash(self.password_hash, password)

    def update_last_login(self, ip_address: str):
        """Update last login timestamp and IP."""
        self.last_login = datetime.utcnow()
        self.last_ip = ip_address

    def is_admin(self) -> bool:
        """Check if user is admin."""
        return self.role == 'admin'

    def is_teacher(self) -> bool:
        """Check if user is teacher."""
        return self.role in ('admin', 'teacher')

    def __repr__(self):
        return f'<User {self.username}>'


class LoginAttempt(db.Model):
    """Track login attempts for security."""
    __tablename__ = 'login_attempts'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), nullable=False, index=True)
    ip_address = db.Column(db.String(45), nullable=False)
    success = db.Column(db.Boolean, default=False)
    attempted_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    def __repr__(self):
        return f'<LoginAttempt {self.username} from {self.ip_address}>'
