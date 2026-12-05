"""
user_auth.py
------------
Accounts for authorized users: sign up, sign in, sign out, profile, change
password, and (for administrators) approving or removing accounts.

How "authorized" works
  * The very first account created becomes the administrator and is active
    straight away.
  * Everyone who signs up after that gets a teacher account that is INACTIVE
    until an administrator approves it on the Users page. Until then they
    cannot sign in.
  * Every page except sign in / sign up and the public student help page
    needs an approved account (enforced in app.py).
"""

import re
import secrets
import smtplib
import ssl
import threading
from email.message import EmailMessage
from functools import wraps

from email_validator import EmailNotValidError, validate_email
from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from flask_login import LoginManager, current_user, login_required, login_user, logout_user
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from auth import (
    get_client_ip,
    is_rate_limited,
    record_failed_attempt,
    reset_attempts,
    sanitize_input,
    validate_redirect_url,
)
from models import LoginAttempt, User, db

auth_bp = Blueprint("auth", __name__)

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please sign in to continue."
login_manager.login_message_category = "warning"

USERNAME_RE = re.compile(r"^[a-z0-9_.]{3,30}$")

# Checked against a made-up hash when the account doesn't exist, so a wrong
# username takes as long to reject as a wrong password (no account probing).
_DUMMY_HASH = generate_password_hash("this-is-not-a-real-password")


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


def admin_required(view):
    """Only an approved administrator may open this view."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            return login_manager.unauthorized()
        if not current_user.is_admin():
            abort(403)
        return view(*args, **kwargs)

    return wrapper


def password_problems(password: str) -> list:
    """What is missing from a password (empty list = it is acceptable)."""
    problems = []
    if len(password) < 8:
        problems.append("at least 8 characters")
    if not re.search(r"[A-Z]", password):
        problems.append("an uppercase letter")
    if not re.search(r"\d", password):
        problems.append("a number")
    if not re.search(r"[^A-Za-z0-9]", password):
        problems.append("a special character")
    return problems


# ---------------------------------------------------------------- sign up

def _make_username(email: str) -> str:
    """People sign up and sign in with their email only. The database still
    keeps a unique username, so one is made from the part before the @."""
    base = re.sub(r"[^a-z0-9_.]", "_", email.split("@")[0].lower())[:24].strip("_.") or "user"
    if len(base) < 3:
        base = (base + "user")[:24]
    candidate, n = base, 1
    while User.query.filter_by(username=candidate).first():
        n += 1
        candidate = f"{base[:24]}{n}"
    return candidate


@auth_bp.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    error = None
    form = {}
    first_user = User.query.count() == 0

    if request.method == "POST":
        email = sanitize_input(request.form.get("email", ""), max_length=120).lower()
        full_name = sanitize_input(request.form.get("full_name", ""), max_length=120)
        password = request.form.get("password", "")[:200]
        confirm = request.form.get("password_confirm", "")[:200]
        form = {"email": email, "full_name": full_name}

        if password != confirm:
            error = "The two passwords do not match."
        else:
            problems = password_problems(password)
            if problems:
                error = "Your password needs " + ", ".join(problems) + "."

        if not error:
            try:
                validate_email(email, check_deliverability=False)
            except EmailNotValidError:
                error = "Please enter a valid email address."

        if not error and User.query.filter_by(email=email).first():
            error = "That email is already registered."

        if not error:
            username = _make_username(email)
            user = User(
                username=username,
                email=email,
                full_name=full_name or username,
                role="admin" if first_user else "teacher",
                is_active=True,  # no approval step: a new account works straight away
            )
            user.set_password(password)
            db.session.add(user)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                error = "That email is already registered, or the account could not be created. Please try again."
            else:
                login_user(user)
                session.permanent = True
                if first_user:
                    flash("Welcome! You are the first user, so this is the administrator account.", "success")
                else:
                    flash("Account created. Welcome!", "success")
                return redirect(url_for("dashboard"))

    return render_template("signup.html", error=error, form=form, first_user=first_user)


# ---------------------------------------------------------------- sign in / out

@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    error = None
    if request.method == "POST":
        ip = get_client_ip()
        identifier = sanitize_input(
            request.form.get("email") or request.form.get("username", ""), max_length=120
        ).lower()
        # Failed attempts are counted per account being tried (not for the whole
        # computer), so mistyping someone else's email can never lock your own account.
        lock_key = f"{ip}|{identifier}"
        if is_rate_limited(lock_key):
            return (
                render_template(
                    "login.html",
                    error="Too many failed attempts for this account. Please wait 15 minutes and try again, or use Forgot password.",
                ),
                429,
            )

        password = request.form.get("password", "")[:500]  # never trimmed or altered

        user = None
        if identifier:
            user = User.query.filter((User.username == identifier) | (User.email == identifier)).first()
        password_ok = check_password_hash(user.password_hash if user else _DUMMY_HASH, password)

        if user and password_ok:
            if not user.is_active:
                error = "Your account is waiting for approval by an administrator."
            else:
                session.clear()  # start a fresh session after signing in
                login_user(user, remember=request.form.get("remember") == "on")
                session.permanent = True
                user.update_last_login(ip)
                db.session.add(LoginAttempt(username=user.username, ip_address=ip, success=True))
                db.session.commit()
                reset_attempts(lock_key)
                flash(f"Welcome back, {user.full_name or user.username}.", "success")
                return redirect(validate_redirect_url(request.args.get("next", "")))
        else:
            record_failed_attempt(lock_key)
            db.session.add(LoginAttempt(username=(identifier or "-")[:80], ip_address=ip, success=False))
            db.session.commit()
            error = "Incorrect email or password."

    return render_template("login.html", error=error)


@auth_bp.route("/logout")
def logout():
    if current_user.is_authenticated:
        logout_user()
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))


# ---------------------------------------------------------------- profile

# ---------------------------------------------------------------- forgot / reset password

RESET_MAX_AGE_SECONDS = 3600  # an emailed reset link works for one hour


def _reset_serializer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="password-reset")


def _reset_token(user) -> str:
    # The end of the current password hash is part of the token, so the link
    # stops working the moment the password changes (one use only).
    return _reset_serializer().dumps({"uid": user.id, "fp": user.password_hash[-12:]})


def _user_from_reset_token(token):
    try:
        data = _reset_serializer().loads(token, max_age=RESET_MAX_AGE_SECONDS)
    except BadSignature:  # also covers an expired link
        return None
    user = db.session.get(User, data.get("uid"))
    if user is None or user.password_hash[-12:] != data.get("fp"):
        return None
    return user


def _smtp_settings():
    import report_service  # imported here because it loads pandas (slow)

    return report_service.smtp_settings()


def _email_reset_link(smtp: dict, to_address: str, link: str) -> None:
    """Sends the reset e-mail. Runs in a background thread; failures are ignored
    on purpose (the page gives the same answer whether or not it worked)."""
    msg = EmailMessage()
    msg["Subject"] = "Reset your Student Insight password"
    msg["From"] = smtp["sender"]
    msg["To"] = to_address
    msg.set_content(
        "Someone asked to reset the password for this email address on Student Insight.\n\n"
        f"Open this link within one hour to choose a new password:\n{link}\n\n"
        "If you did not ask for this, you can ignore this email; your password stays the same."
    )
    try:
        if int(smtp["port"]) == 465:
            server = smtplib.SMTP_SSL(smtp["host"], 465, timeout=20, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(smtp["host"], int(smtp["port"]), timeout=20)
            server.starttls(context=ssl.create_default_context())
        with server:
            if smtp.get("user") and smtp.get("password"):
                server.login(smtp["user"], smtp["password"])
            server.send_message(msg)
    except Exception:  # noqa: BLE001
        pass


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for("auth.change_password"))

    smtp = _smtp_settings()
    sent = False
    if request.method == "POST" and smtp:
        email = sanitize_input(request.form.get("email", ""), max_length=120).lower()
        user = User.query.filter_by(email=email).first() if email else None
        if user and user.is_active:
            link = url_for("auth.reset_password", token=_reset_token(user), _external=True)
            threading.Thread(target=_email_reset_link, args=(smtp, user.email, link), daemon=True).start()
        sent = True  # same answer whether or not the account exists
    return render_template("forgot_password.html", email_ready=bool(smtp), sent=sent)


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    user = _user_from_reset_token(token)
    if user is None:
        flash("That reset link is invalid or has expired. Please ask for a new one.", "warning")
        return redirect(url_for("auth.forgot_password"))

    error = None
    if request.method == "POST":
        new_password = request.form.get("password", "")[:200]
        confirm = request.form.get("password_confirm", "")[:200]
        if new_password != confirm:
            error = "The two passwords do not match."
        else:
            problems = password_problems(new_password)
            if problems:
                error = "Your password needs " + ", ".join(problems) + "."
        if not error:
            user.set_password(new_password)  # an unapproved account stays unapproved
            db.session.commit()
            flash("Your password was changed. You can sign in now.", "success")
            return redirect(url_for("auth.login"))
    return render_template("reset_password.html", error=error, email=user.email)


# ---------------------------------------------------------------- profile

@auth_bp.route("/profile")
@login_required
def profile():
    return render_template("profile.html", user=current_user)


@auth_bp.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    error = None
    success = None

    if request.method == "POST":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")[:200]
        confirm = request.form.get("new_password_confirm", "")[:200]

        if not current_user.check_password(current_password):
            error = "Your current password is incorrect."
        elif new_password != confirm:
            error = "The new passwords do not match."
        elif new_password == current_password:
            error = "The new password must be different from the current one."
        else:
            problems = password_problems(new_password)
            if problems:
                error = "Your new password needs " + ", ".join(problems) + "."

        if not error:
            current_user.set_password(new_password)
            db.session.commit()
            success = "Password changed successfully."

    return render_template("change_password.html", error=error, success=success)


# ---------------------------------------------------------------- administrators

@auth_bp.route("/users")
@admin_required
def users():
    accounts = User.query.order_by(User.is_active.asc(), User.created_at.desc()).all()
    return render_template("users.html", accounts=accounts)


def _temporary_password() -> str:
    """A random 11-character password that passes the sign-up rules."""
    chars = [
        secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ"),
        secrets.choice("23456789"),
        secrets.choice("!@#$%"),
    ] + [secrets.choice("abcdefghijkmnpqrstuvwxyz") for _ in range(8)]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


@auth_bp.route("/users/<int:user_id>/<action>", methods=["POST"])
@admin_required
def user_action(user_id, action):
    target = db.session.get(User, user_id)
    if target is None:
        abort(404)
    if target.id == current_user.id:
        flash("You cannot change your own account from this page.", "warning")
        return redirect(url_for("auth.users"))

    name = target.full_name or target.username
    if action == "approve":
        target.is_active = True
        message = f"{name} can now sign in."
    elif action == "deactivate":
        target.is_active = False
        message = f"{name} is deactivated and can no longer sign in."
    elif action == "make-admin":
        target.role = "admin"
        message = f"{name} is now an administrator."
    elif action == "make-teacher":
        target.role = "teacher"
        message = f"{name} is now a teacher (no access to the Users page)."
    elif action == "reset-password":
        temp = _temporary_password()
        target.set_password(temp)
        message = (
            f"New temporary password for {name}: {temp}  — give it to them privately and ask them "
            "to change it after signing in (Profile → Change password)."
        )
    elif action == "delete":
        db.session.delete(target)
        message = f"{name}'s account was deleted."
    else:
        abort(404)

    db.session.commit()
    flash(message, "success")
    return redirect(url_for("auth.users"))


# ---------------------------------------------------------------- sign-up helpers

@auth_bp.route("/api/check-username")
def check_username():
    username = request.args.get("username", "").strip().lower()
    if not USERNAME_RE.match(username):
        return jsonify({"available": False, "message": "3 to 30 characters: letters, numbers, dot or underscore."})
    taken = User.query.filter_by(username=username).first() is not None
    return jsonify(
        {"available": not taken, "message": "Username already taken." if taken else "Username is available."}
    )


@auth_bp.route("/api/check-email")
def check_email():
    email = request.args.get("email", "").strip().lower()
    try:
        validate_email(email, check_deliverability=False)
    except EmailNotValidError:
        return jsonify({"available": False, "message": "Enter a valid email address."})
    taken = User.query.filter_by(email=email).first() is not None
    return jsonify(
        {"available": not taken, "message": "Email already registered." if taken else "Email looks good."}
    )
