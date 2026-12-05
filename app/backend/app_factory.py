"""
app_factory.py
--------------
Flask app factory with database and authentication setup.
"""

import os
from pathlib import Path

from flask import Flask
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager

from models import db
from user_auth import auth_bp, login_manager

ROOT = Path(__file__).resolve().parents[2]


def create_app(config=None):
    """Create and configure Flask app."""
    app = Flask(
        __name__,
        template_folder=str(ROOT / "app" / "frontend" / "templates"),
        static_folder=str(ROOT / "app" / "frontend" / "static"),
    )

    # Default config
    app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get(
        'DATABASE_URL',
        f'sqlite:///{ROOT / "app" / "backend" / "auth.db"}'
    )
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY') or os.urandom(32)
    app.config['SESSION_COOKIE_SECURE'] = True
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['PERMANENT_SESSION_LIFETIME'] = 3600

    # Override with custom config if provided
    if config:
        app.config.update(config)

    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    CSRFProtect(app)
    Limiter(app=app, key_func=get_remote_address)

    # Register blueprints
    app.register_blueprint(auth_bp, url_prefix='/')

    # Create database tables
    with app.app_context():
        db.create_all()

    return app
