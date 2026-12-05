"""
app.py
------
Flask backend for the "AI-Based Student Performance and Dropout Prediction"
system. Serves:

  GET  /                    Dashboard (overview stats + charts)
  GET  /predict             Prediction form (teacher/admin enters a student)
  POST /predict              -> renders result on the same page
  GET  /analytics           Model comparison, feature importance, EDA figures
  GET  /students            Sample student table with batch predictions
  GET  /about               Project / methodology summary

  POST /api/predict         JSON API: predict for one student
  GET  /api/dashboard-data  JSON API: summary stats used by dashboard charts
  GET  /figures/<filename>  Serves generated report figures (PNG)

Run with:
    python app/backend/app.py
Then open http://127.0.0.1:5000
"""

import os
import re
import secrets
import smtplib
import socket
import ssl
import sys
from datetime import datetime, timedelta
from pathlib import Path

from flask import (
    Flask,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from flask_login import current_user, login_user
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))  # allow `import predictor`

from predictor import predictor, FRIENDLY_NAMES  # noqa: E402
from chatbot import get_answer  # noqa: E402
from notifications import (  # noqa: E402
    appreciation_tier,
    compose_alert,
    compose_appreciation,
    sms_number,
)
import college_analytics as ca  # noqa: E402
import complaints as complaint_store  # noqa: E402
import report_service  # noqa: E402
import sms_service  # noqa: E402
import auth as auth_helpers  # noqa: E402
from models import User, db  # noqa: E402
from user_auth import auth_bp, login_manager  # noqa: E402

import pandas as pd

FRONTEND_DIR = ROOT / "app" / "frontend"
REPORTS_DIR = ROOT / "reports"
PROCESSED_DIR = ROOT / "data" / "processed"

app = Flask(
    __name__,
    template_folder=str(FRONTEND_DIR / "templates"),
    static_folder=str(FRONTEND_DIR / "static"),
)

# ---------------------------------------------------------------------------
# Security: CSRF protection, rate limiting, secure session
# ---------------------------------------------------------------------------
app.secret_key = auth_helpers.get_secret_key()  # kept in data/secret_key.txt so sign-ins survive a restart
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"  # set to 1 when served over HTTPS
app.config["SESSION_COOKIE_HTTPONLY"] = True  # No JS access
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"  # CSRF protection
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL") or (
    "sqlite:///" + (ROOT / "data" / "users.db").as_posix()
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

csrf = CSRFProtect(app)
limiter = Limiter(
    app=app,
    key_func=get_remote_address,
    default_limits=["3000 per day", "800 per hour"],
    default_limits_exempt_when=lambda: request.endpoint == "static",
    storage_uri="memory://",
)

# ---------------------------------------------------------------------------
# Accounts for authorized users (sign up / log in / approve) - see user_auth.py
# ---------------------------------------------------------------------------
(ROOT / "data").mkdir(exist_ok=True)
db.init_app(app)
login_manager.init_app(app)
limiter.limit("30 per minute")(auth_bp)  # throttle sign-in / sign-up traffic
app.register_blueprint(auth_bp)
with app.app_context():
    db.create_all()

# ---------------------------------------------------------------------------
# Sign in / sign up: ONE switch
# ---------------------------------------------------------------------------
# REQUIRE_LOGIN = True  -> every page needs an account: people use Sign up to create
#                          one and Sign in to open the dashboard.
# REQUIRE_LOGIN = False -> no sign-in or sign-up at all: every visitor is signed in
#                          automatically as the administrator (fine when only you use
#                          this computer; the server listens on 127.0.0.1 only).
# Setting the environment variable REQUIRE_LOGIN=0 does the same as False.
REQUIRE_LOGIN = os.environ.get("REQUIRE_LOGIN", "1").strip().lower() not in ("0", "false", "no", "off")

# Pages that stay open even when sign-in is required: the sign-in / sign-up /
# password-reset pages themselves, static files, and the students' and parents'
# help page (with the chat it talks to).
PUBLIC_ENDPOINTS = {
    "auth.login",
    "auth.signup",
    "auth.forgot_password",
    "auth.reset_password",
    "auth.check_username",
    "auth.check_email",
    "auth.logout",
    "static",
    "student_help",
    "api_chat",
}

# Account pages that are pointless when sign-in is switched off.
LOGIN_PAGES = {
    "auth.login",
    "auth.signup",
    "auth.forgot_password",
    "auth.reset_password",
    "auth.logout",
}


def _default_account():
    """The administrator account used for the automatic sign-in when sign-in is off
    (created if missing)."""
    user = User.query.filter_by(role="admin", is_active=True).order_by(User.id).first()
    if user is None:
        user = User(
            username="local_admin",
            email="admin@localhost",
            full_name="Administrator",
            role="admin",
            is_active=True,
        )
        user.set_password(secrets.token_urlsafe(24))  # never used: nobody types a password
        db.session.add(user)
        db.session.commit()
    return user


@app.before_request
def access_control():
    if request.endpoint is None or request.endpoint == "static":
        return None

    if not REQUIRE_LOGIN:  # sign-in switched off: everyone is the administrator
        if request.endpoint in LOGIN_PAGES:
            return redirect(url_for("dashboard"))
        if not current_user.is_authenticated:
            login_user(_default_account())
        return None

    if request.endpoint in PUBLIC_ENDPOINTS or current_user.is_authenticated:
        return None
    if request.path.startswith("/api/"):
        return jsonify({"error": "Please sign in first."}), 401
    return login_manager.unauthorized()  # sends them to the sign-in page, then back here


@app.context_processor
def inject_globals():
    from chatbot import sample_roll_no  # a real roll number for on-screen examples

    pending = 0
    if current_user.is_authenticated and current_user.is_admin():
        pending = User.query.filter_by(is_active=False).count()
    return {"example_roll": sample_roll_no(), "pending_users": pending, "auth_enabled": REQUIRE_LOGIN}


@app.route("/student-help")
def student_help():
    """Public page for students/parents: check status by roll number and file
    a complaint (uses the same chat endpoint as the admin widget)."""
    return render_template("student_help.html")

FORM_FIELDS = {
    "identity": [
        ("roll_no", "Roll No", "e.g. CS-1-0001"),
        ("student_name", "Student Name", "e.g. Hamza Khan"),
        ("father_name", "Father Name", "e.g. Gul Zaman"),
        ("father_mobile", "Father Mobile", "e.g. 0300-1234567"),
        ("father_email", "Father Email", "e.g. parent@gmail.com"),
    ],
    "numeric": [
        ("attendance_percentage", "Attendance (%)", 0, 100, 1, 85),
        ("study_hours_per_week", "Weekly Study Hours", 0, 40, 1, 12),
        ("class_participation_score", "Class Participation (0-10)", 0, 10, 0.5, 6),
        ("discipline_score", "Discipline / Uniform Score (0-10)", 0, 10, 0.5, 7),
        ("previous_gpa_pct", "Previous Academic Record (%)", 0, 100, 1, 70),
        ("assignment_marks_avg", "Average Assignment Marks (%)", 0, 100, 1, 70),
        ("quiz_marks_avg", "Average Quiz Marks (%)", 0, 100, 1, 68),
        ("midterm_marks", "Midterm Marks (%)", 0, 100, 1, 65),
        ("failed_subjects_count", "Previously Failed Subjects", 0, 10, 1, 0),
        ("distance_from_institution_km", "Distance from Institution (km)", 0, 60, 1, 5),
        ("age", "Age", 15, 40, 1, 20),
    ],
    "categorical": [
        ("gender", "Gender", ["Male", "Female"]),
        ("program", "Program", ["FA", "Computer Science", "Pre-Medical", "Pre-Engineering"]),
        ("parental_education", "Parental Education", ["No_Formal_Education", "Primary", "Secondary", "Graduate", "Postgraduate"]),
        ("family_income_level", "Family Income Level", ["Low", "Medium", "High"]),
        ("internet_access", "Internet Access at Home", ["Yes", "No"]),
        ("part_time_job", "Has a Part-time Job", ["Yes", "No"]),
        ("extra_curricular_activity", "Extra-curricular Activities", ["Yes", "No"]),
    ],
}

# Full feature set required by the prediction models (kept in one place so
# every route that builds a payload for predictor.predict() stays in sync).
FEATURE_COLS = [
    "attendance_percentage", "study_hours_per_week", "class_participation_score", "discipline_score",
    "previous_gpa_pct", "assignment_marks_avg", "quiz_marks_avg", "midterm_marks", "failed_subjects_count",
    "distance_from_institution_km", "age", "gender", "program", "parental_education",
    "family_income_level", "internet_access", "part_time_job", "extra_curricular_activity",
]


def _dashboard_stats():
    stats = {
        "total_students": None,
        "avg_attendance": None,
        "avg_final_marks": None,
        "dropout_counts": {},
        "performance_counts": {},
        "performance_best_model": None,
        "performance_r2": None,
        "dropout_best_model": None,
        "dropout_f1": None,
        "has_xgboost": False,
    }
    clean_path = PROCESSED_DIR / "student_data_clean.csv"
    if clean_path.exists():
        df = pd.read_csv(clean_path)
        stats["total_students"] = int(len(df))
        stats["avg_attendance"] = round(float(df["attendance_percentage"].mean()), 1)
        stats["avg_final_marks"] = round(float(df["final_marks"].mean()), 1)
        stats["dropout_counts"] = df["dropout_risk"].value_counts().reindex(["Low", "Medium", "High"]).fillna(0).astype(int).to_dict()
        stats["performance_counts"] = (
            df["performance_category"].value_counts().reindex(["Poor", "Average", "Good", "Excellent"]).fillna(0).astype(int).to_dict()
        )

    if predictor.performance_metrics:
        stats["performance_best_model"] = predictor.performance_metrics["best_model"]
        stats["performance_r2"] = predictor.performance_metrics["best_model_metrics"]["R2"]
        stats["has_xgboost"] = predictor.performance_metrics.get("has_xgboost", False)
    if predictor.dropout_metrics:
        stats["dropout_best_model"] = predictor.dropout_metrics["best_model"]
        stats["dropout_f1"] = predictor.dropout_metrics["best_model_metrics"]["F1_macro"]

    return stats


@app.route("/")
def dashboard():
    now = datetime.now()
    greeting = "Good morning" if now.hour < 12 else ("Good afternoon" if now.hour < 17 else "Good evening")
    return render_template(
        "index.html",
        stats=_dashboard_stats(),
        college=_dashboard_college(),
        causes=ca.CAUSE_GROUPS,
        greeting=greeting,
        today=f"{now:%A}, {now.day} {now:%B %Y}",
        models_ready=predictor.ready,
        automation=_dashboard_automation(),
    )


def _dashboard_automation():
    """Status of the automatic features, for the dashboard cards (or None if
    anything goes wrong - the cards are then simply left out)."""
    try:
        hours = report_service.auto_interval_hours()
        state = report_service.load_auto_state()
        next_run = None
        if hours > 0 and state.get("last_run_ts"):
            next_run = datetime.fromtimestamp(float(state["last_run_ts"]) + hours * 3600).strftime("%d %b %Y, %H:%M")

        items, counts = _appreciation_items(_load_clean_df())
        sms = sms_service.status()
        return {
            "reports": {
                "on": hours > 0,
                "hours": hours,
                "last_run": state.get("last_run"),
                "status": state.get("status"),
                "saved": state.get("saved"),
                "emailed": state.get("emailed"),
                "next_run": next_run,
                "email_ready": report_service.email_is_ready(),
            },
            "sms": {
                "mode": sms["mode"],
                "auto_send": sms["auto_send"],
                "bonus": counts["Bonus"],
                "extra": counts["Extra"],
                "pending": sum(1 for a in items if not a["sent_at"] and a["sms_number"]),
                "sent_total": sms["sent_total"],
            },
        }
    except Exception:  # noqa: BLE001 - the dashboard must always open
        return None


def _dashboard_college():
    """College-wide numbers for the home page, or None when the processed
    data is missing / out of date (the page then shows how to regenerate it)."""
    df = _load_clean_df()
    if df is None:
        return None
    summary = ca.college_summary(df)
    return {
        "overall": summary["overall"],
        "programs": summary["programs"],
        "eval": ca.evaluation_summary(df, n_extremes=1)["overall"],
        "watch": ca.watchlist(df, limit=6),
        "open_complaints": sum(1 for c in complaint_store.list_complaints() if c.get("status") == "Open"),
    }


@app.route("/predict", methods=["GET", "POST"])
def predict_page():
    result = None
    error = None
    submitted = {}

    if request.method == "POST":
        try:
            submitted = {k: request.form.get(k) for k, *_ in FORM_FIELDS["identity"]}
            submitted.update({k: request.form.get(k) for k, *_ in FORM_FIELDS["numeric"]})
            submitted.update({k: request.form.get(k) for k, *_ in FORM_FIELDS["categorical"]})

            # The e-mail is compulsory (the alert messages are sent to it).
            father_email = (request.form.get("father_email") or "").strip()
            if len(father_email) > 254 or not EMAIL_RE.match(father_email):
                raise RuntimeError("Please enter a valid email address in the Father Email field. It is required.")

            payload = {}
            for key, *_ in FORM_FIELDS["numeric"]:
                payload[key] = float(request.form.get(key))
            for key, *_ in FORM_FIELDS["categorical"]:
                payload[key] = request.form.get(key)

            result = predictor.predict(payload)
            result["roll_no"] = request.form.get("roll_no", "").strip()
            result["student_name"] = request.form.get("student_name", "").strip()
            result["father_name"] = request.form.get("father_name", "").strip()
            result["father_mobile"] = request.form.get("father_mobile", "").strip()
            result["father_email"] = father_email
            result["program"] = request.form.get("program", "").strip()
        except RuntimeError as e:
            error = str(e)
        except (TypeError, ValueError):
            error = "Please fill in every field with a valid value."

    return render_template(
        "predict.html",
        form_fields=FORM_FIELDS,
        result=result,
        error=error,
        submitted=submitted,
        models_ready=predictor.ready,
    )


@app.route("/api/predict-live", methods=["POST"])
@limiter.limit("300 per minute")  # the Predict page calls this while the form is being filled in
def api_predict_live():
    """Automatic (live) prediction for the Predict page: the numbers are
    calculated as the form is filled in, with no button press. It only
    calculates - nothing is saved and no message is sent. An incomplete or
    out-of-range form is answered with ok=false instead of an error."""
    if not predictor.ready:
        return jsonify({"ok": False, "error": "Models are not trained yet. Run scripts/run_pipeline.py first."}), 503

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"ok": False, "error": "Send the form values as JSON."}), 400

    payload = {}
    for key, label, low, high, _step, _default in FORM_FIELDS["numeric"]:
        try:
            value = float(data.get(key))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": f"Enter a number for {label}."})
        if not (low <= value <= high):  # also rejects NaN / infinity
            return jsonify({"ok": False, "error": f"{label} must be between {low} and {high}."})
        payload[key] = value
    for key, label, options in FORM_FIELDS["categorical"]:
        value = data.get(key)
        if value not in options:
            return jsonify({"ok": False, "error": f"Choose a value for {label}."})
        payload[key] = value

    result = predictor.predict(payload)
    return jsonify(
        {
            "ok": True,
            "predicted_marks": result["predicted_marks"],
            "performance_category": result["performance_category"],
            "dropout_risk": result["dropout_risk"],
            "dropout_probabilities": result["dropout_probabilities"],
            "contributing_factors": result["contributing_factors"],
        }
    )


@app.route("/analytics")
def analytics():
    perf_metrics = predictor.performance_metrics
    drop_metrics = predictor.dropout_metrics
    return render_template(
        "analytics.html",
        perf_metrics=perf_metrics,
        drop_metrics=drop_metrics,
        models_ready=predictor.ready,
    )


@app.route("/programs")
def programs():
    clean_path = PROCESSED_DIR / "student_data_clean.csv"
    rows = []
    if clean_path.exists():
        df = pd.read_csv(clean_path)
        for prog, g in df.groupby("program"):
            dropout_counts = g["dropout_risk"].value_counts().reindex(["Low", "Medium", "High"]).fillna(0).astype(int)
            rows.append(
                {
                    "program": prog,
                    "total_students": int(len(g)),
                    "avg_marks": round(float(g["final_marks"].mean()), 1),
                    "avg_attendance": round(float(g["attendance_percentage"].mean()), 1),
                    "avg_discipline": round(float(g["discipline_score"].mean()), 1) if "discipline_score" in g else None,
                    "low_risk": int(dropout_counts.get("Low", 0)),
                    "medium_risk": int(dropout_counts.get("Medium", 0)),
                    "high_risk": int(dropout_counts.get("High", 0)),
                    "high_risk_pct": round(100 * dropout_counts.get("High", 0) / len(g), 1) if len(g) else 0,
                }
            )
        rows.sort(key=lambda r: r["high_risk_pct"], reverse=True)
    return render_template("programs.html", rows=rows, models_ready=predictor.ready)


@app.route("/students")
def students():
    clean_path = PROCESSED_DIR / "student_data_clean.csv"
    rows = []
    if clean_path.exists() and predictor.ready:
        df = pd.read_csv(clean_path).sort_values("student_id").head(20)
        for _, r in df.iterrows():
            payload = {c: r[c] for c in FEATURE_COLS}
            pred = predictor.predict(payload)
            rows.append(
                {
                    "student_id": int(r["student_id"]),
                    "roll_no": r.get("roll_no", "—"),
                    "student_name": r.get("student_name", "—"),
                    "father_name": r.get("father_name", "—"),
                    "father_mobile": r.get("father_mobile", "—"),
                    "program": r.get("program", "—"),
                    "age": int(r["age"]),
                    "attendance": r["attendance_percentage"],
                    "actual_marks": r["final_marks"],
                    "assignment": r.get("assignment_marks_avg"),
                    "quiz": r.get("quiz_marks_avg"),
                    "predicted_marks": pred["predicted_marks"],
                    "predicted_category": pred["performance_category"],
                    "actual_dropout": r["dropout_risk"],
                    "predicted_dropout": pred["dropout_risk"],
                }
            )
    return render_template("students.html", rows=rows, models_ready=predictor.ready)


@app.route("/class/<program_name>/<class_year>")
def class_list(program_name, class_year):
    """All students of one program in one class (e.g. Pre-Engineering, 1st Year).
    Optional ?risk=Low|Medium|High narrows it to that dropout-risk level."""
    df = _load_clean_df()
    if df is None:
        return render_template(
            "class_list.html", rows=None, summary=None, program=program_name,
            class_year=class_year, risk="", models_ready=predictor.ready,
        )
    g = df[(df["program"] == program_name) & (df["class_year"] == class_year)]
    if g.empty:
        return render_template(
            "class_list.html", rows=[], summary=None, program=program_name,
            class_year=class_year, risk="", models_ready=predictor.ready,
        ), 404

    summary = ca._group_summary(g)  # noqa: SLF001 - same package
    risk = request.args.get("risk", "").strip()
    if risk in ca.RISK_LEVELS:
        g = g[g["dropout_risk"] == risk]
    else:
        risk = ""

    rows = [
        {
            "student_id": int(r["student_id"]),
            "roll_no": r.get("roll_no", "—"),
            "student_name": r["student_name"],
            "father_name": r["father_name"],
            "attendance": r["attendance_percentage"],
            "marks": r["final_marks"],
            "discipline": r.get("discipline_score"),
            "risk": r["dropout_risk"],
            "category": r["performance_category"],
        }
        for _, r in g.sort_values("student_id").iterrows()
    ]
    return render_template(
        "class_list.html", rows=rows, summary=summary, program=program_name,
        class_year=class_year, risk=risk, models_ready=predictor.ready,
    )


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/notifications")
def notifications():
    clean_path = PROCESSED_DIR / "student_data_clean.csv"
    alerts = []
    total_flagged = 0

    if clean_path.exists() and predictor.ready:
        df = pd.read_csv(clean_path)
        flagged = df[(df["dropout_risk"] == "High") | (df["performance_category"] == "Poor")].copy()
        total_flagged = len(flagged)

        priority = flagged["dropout_risk"].map({"High": 0, "Medium": 1, "Low": 2}).fillna(2)
        flagged = flagged.assign(_priority=priority).sort_values(
            ["_priority", "attendance_percentage"]
        ).head(30)

        feature_cols = FEATURE_COLS
        for _, r in flagged.iterrows():
            payload = {c: r[c] for c in feature_cols}
            result = predictor.predict(payload)
            record = {
                "student_id": int(r["student_id"]),
                "student_name": r.get("student_name", "—"),
                "father_name": r.get("father_name", "—"),
            }
            father_mobile = r.get("father_mobile", "")
            father_email = r.get("father_email", "")
            father_email = "" if pd.isna(father_email) else str(father_email).strip()
            message = compose_alert(record, result)
            alerts.append(
                {
                    "student_id": record["student_id"],
                    "student_name": record["student_name"],
                    "father_name": record["father_name"],
                    "father_mobile": father_mobile,
                    "father_email": father_email,
                    "dropout_risk": result["dropout_risk"],
                    "performance_category": result["performance_category"],
                    "predicted_marks": result["predicted_marks"],
                    "subject": message["subject"],
                    "body": message["body"],
                }
            )

    return render_template(
        "notifications.html",
        alerts=alerts,
        total_flagged=total_flagged,
        smtp_ready=report_service.email_is_ready(),
        models_ready=predictor.ready,
    )


EMAIL_RE = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")


@app.route("/notifications/send-email", methods=["POST"])
@limiter.limit("20 per minute")
def send_alert_email():
    """Sends the alert for ONE flagged student to the father's e-mail address,
    straight from the server (SMTP) - no mail app opens. The message is
    rebuilt here from the data; the browser only supplies which student and
    which address to send to."""
    try:
        student_id = int(request.form.get("student_id", ""))
    except ValueError:
        flash("That student was not recognised.", "danger")
        return redirect(url_for("notifications"))

    to_addr = request.form.get("email", "").strip()
    if len(to_addr) > 254 or not EMAIL_RE.match(to_addr):
        flash("Please enter a valid email address.", "danger")
        return redirect(url_for("notifications"))

    record, result = _load_student_record(student_id)
    if record is None:
        flash("That student could not be found (or the models are not ready).", "danger")
        return redirect(url_for("notifications"))

    message = compose_alert(record, result)
    try:
        report_service.send_email([to_addr], message["subject"], message["body"])
    except RuntimeError:
        flash(
            "Email is not set up yet. Open data/smtp.json, replace the PASTE-... text with your Gmail App Password "
            "(16 letters, no spaces), save the file, then restart the app.",
            "warning",
        )
    except smtplib.SMTPAuthenticationError:
        flash(
            "Gmail refused the login. In data/smtp.json, 'user' must be your Gmail address and 'password' the "
            "16-letter App Password (not your normal Gmail password). Save the file and restart the app.",
            "danger",
        )
    except smtplib.SMTPRecipientsRefused:
        flash(f"The mail server rejected the address {to_addr}. Please check it.", "danger")
    except (smtplib.SMTPServerDisconnected, ConnectionError, TimeoutError, socket.gaierror, ssl.SSLError):
        flash(
            "Could not connect to the email server (the connection was closed). Check your internet. If it keeps "
            "happening, open data/smtp.json, change \"port\": 587 to \"port\": 465, save, and restart the app. "
            "Also make sure your antivirus or firewall is not blocking Python.",
            "danger",
        )
    except Exception as e:  # noqa: BLE001 - wrong password, no internet, rejected address...
        flash(f"The email could not be sent: {e}", "danger")
    else:
        flash(f"Email sent to {to_addr} about {record['student_name']}.", "success")
    return redirect(url_for("notifications"))


def _appreciation_items(df):
    """Every student who qualifies for a good-news SMS (bonus first, highest
    score first) plus the Bonus/Extra counts. Used by the page, the send
    button and the automatic schedule, so they always agree."""
    counts = {"Bonus": 0, "Extra": 0}
    items = []
    if df is None:
        return items, counts

    sent = sms_service.sent_lookup()
    d = ca.add_evaluation(df)
    for _, r in d.iterrows():
        found = appreciation_tier(r)
        if not found:
            continue
        tier, highlights = found
        counts[tier] += 1
        record = {
            "student_id": int(r["student_id"]),
            "student_name": r.get("student_name", ""),
            "father_name": r.get("father_name", ""),
        }
        score = float(r["eval_score"])
        message = compose_appreciation(record, tier, highlights, score)
        father_mobile = r.get("father_mobile", "")
        log_entry = sent.get((record["student_id"], tier))
        items.append(
            {
                "student_id": record["student_id"],
                "student_name": record["student_name"],
                "father_name": record["father_name"],
                "father_mobile": father_mobile,
                "sms_number": sms_number(father_mobile),
                "program": r.get("program", ""),
                "tier": tier,
                "score": round(score, 1),
                "sms": message["sms"],
                "sent_at": log_entry.get("time") if log_entry else None,
                "_sort": (0 if tier == "Bonus" else 1, -score),
            }
        )
    items.sort(key=lambda a: a["_sort"])
    return items, counts


@app.route("/notifications/appreciation")
def notifications_appreciation():
    """Good-news SMS for parents of students with bonus (outstanding) or extra
    performance. They can be sent straight from the server once an SMS gateway
    is set up (data/sms.json), or opened in the person's own SMS app, or copied."""
    tier_filter = request.args.get("tier", "").strip().capitalize()
    if tier_filter not in ("Bonus", "Extra"):
        tier_filter = ""

    df = _load_clean_df()
    all_items, counts = _appreciation_items(df)
    items = [a for a in all_items if not tier_filter or a["tier"] == tier_filter]
    pending = sum(1 for a in items if not a["sent_at"] and a["sms_number"])
    return render_template(
        "appreciation.html",
        items=items[:30],
        total=len(items),
        pending=pending,
        counts=counts,
        tier=tier_filter,
        sms=sms_service.status(),
        data_missing=df is None,
        models_ready=predictor.ready,
    )


@app.route("/notifications/appreciation/send", methods=["POST"])
def send_appreciation_sms():
    """Sends good-news SMS straight from the server: one student (student_id)
    or everyone still waiting (optionally only one tier). The message and the
    phone number are rebuilt here from the data - nothing is taken from the
    browser except which student / tier to send."""
    tier = request.form.get("tier", "").strip().capitalize()
    if tier not in ("Bonus", "Extra"):
        tier = ""

    all_items, _ = _appreciation_items(_load_clean_df())
    student_id = request.form.get("student_id", "").strip()
    force = False
    if student_id:
        try:
            wanted = int(student_id)
        except ValueError:
            flash("That student was not recognised.", "danger")
            return redirect(url_for("notifications_appreciation", tier=tier or None))
        selected = [a for a in all_items if a["student_id"] == wanted]
        force = request.form.get("resend") == "1"
    else:
        selected = [a for a in all_items if not tier or a["tier"] == tier]

    if not selected:
        flash("No matching student to send to.", "info")
    else:
        category, text = sms_service.summary_message(sms_service.send_many(selected, force=force))
        flash(text, category)
    return redirect(url_for("notifications_appreciation", tier=tier or None))


def _load_student_record(student_id):
    """Looks up one student by ID in the clean dataset and returns
    (record_dict, result_dict), or (None, None) if not found / not ready.
    Shared by /student/<id> and /compare."""
    clean_path = PROCESSED_DIR / "student_data_clean.csv"
    if not clean_path.exists() or not predictor.ready:
        return None, None

    df = pd.read_csv(clean_path)
    match = df[df["student_id"] == student_id]
    if match.empty:
        return None, None

    r = match.iloc[0]
    payload = {c: r[c] for c in FEATURE_COLS}
    result = predictor.predict(payload)
    result["student_name"] = r.get("student_name", "")
    result["father_name"] = r.get("father_name", "")

    record = {
        "student_id": int(r["student_id"]),
        "roll_no": r.get("roll_no", "—"),
        "student_name": r.get("student_name", "—"),
        "father_name": r.get("father_name", "—"),
        "father_mobile": r.get("father_mobile", "—"),
        "date_of_birth": r.get("date_of_birth", "—"),
        "contact_number": r.get("contact_number", "—"),
        "address": r.get("address", "—"),
        "program": r.get("program", "—"),
        "class_year": r.get("class_year", "—"),
        "age": int(r["age"]),
        "gender": r["gender"],
        "attendance_percentage": r["attendance_percentage"],
        "class_attendance_percentage": r.get("class_attendance_percentage"),
        "midterm_attendance_percentage": r.get("midterm_attendance_percentage"),
        "quiz_attendance_percentage": r.get("quiz_attendance_percentage"),
        "study_hours_per_week": r["study_hours_per_week"],
        "class_participation_score": r["class_participation_score"],
        "discipline_score": r.get("discipline_score"),
        "previous_gpa_pct": r["previous_gpa_pct"],
        "assignment_marks_avg": r["assignment_marks_avg"],
        "quiz_marks_avg": r.get("quiz_marks_avg"),
        "midterm_marks": r["midterm_marks"],
        "failed_subjects_count": int(r["failed_subjects_count"]),
        "distance_from_institution_km": r["distance_from_institution_km"],
        "parental_education": r["parental_education"].replace("_", " "),
        "family_income_level": r["family_income_level"],
        "internet_access": r["internet_access"],
        "part_time_job": r["part_time_job"],
        "extra_curricular_activity": r["extra_curricular_activity"],
        "primary_cause": r.get("primary_cause", "—"),
        "causes": ca.split_causes(r.get("primary_cause")),
        "main_cause": ca.main_cause_for(r) if r.get("dropout_risk") == "High" else None,
        "eval_score": ca.eval_score_value(r["attendance_percentage"], r["final_marks"], r.get("discipline_score", 0)),
        "actual_marks": r["final_marks"],
        "actual_dropout": r["dropout_risk"],
    }
    return record, result


@app.route("/student/<int:student_id>")
def student_detail(student_id):
    record, result = _load_student_record(student_id)
    if record is None:
        status = 404 if predictor.ready else 200
        return render_template("student_detail.html", record=None, models_ready=predictor.ready), status
    return render_template(
        "student_detail.html",
        record=record,
        result=result,
        trend=_load_trend(student_id),
        models_ready=predictor.ready,
    )


@app.route("/student/<int:student_id>/pdf")
def student_pdf(student_id):
    """Downloads this one student's own report as a PDF."""
    record, result = _load_student_record(student_id)
    if record is None:
        flash("That student could not be found (or the models are not ready).", "danger")
        return redirect(url_for("students"))
    try:
        pdf = report_service.student_report_pdf_bytes(record, result, _load_trend(student_id))
    except ImportError:
        flash("PDF export needs the reportlab package. Run: pip install reportlab, then restart the app.", "warning")
        return redirect(url_for("student_detail", student_id=student_id))
    roll = report_service._safe(str(record["roll_no"]))
    name = report_service._safe(str(record["student_name"]))
    return Response(
        pdf,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="student_{roll}_{name}.pdf"'},
    )


def _load_trend(student_id):
    """Month-by-month attendance / test-marks history for one student, or
    None if the history file isn't there (e.g. real data without it)."""
    terms_path = ROOT / "data" / "raw" / "student_terms.csv"
    if not terms_path.exists():
        return None
    t = pd.read_csv(terms_path)
    t = t[t["student_id"] == student_id].sort_values("period")
    if t.empty:
        return None
    return {
        "labels": t["period"].tolist(),
        "attendance": [float(x) for x in t["attendance_pct"]],
        "marks": [float(x) for x in t["test_marks_pct"]],
    }


@app.route("/compare")
def compare():
    id1_raw = request.args.get("id1", "").strip()
    id2_raw = request.args.get("id2", "").strip()
    name1_raw = request.args.get("name1", "").strip()
    name2_raw = request.args.get("name2", "").strip()

    student_a = None
    student_b = None
    error = None
    candidates1 = None
    candidates2 = None

    def resolve_id(id_raw, name_raw):
        """Prefer the hidden numeric ID (set when a suggestion was clicked);
        fall back to searching by the typed name if no ID was captured.
        Returns (resolved_id, error_message, candidates_list_if_ambiguous)."""
        if id_raw:
            try:
                return int(id_raw), None, None
            except ValueError:
                pass
        if name_raw:
            clean_path = PROCESSED_DIR / "student_data_clean.csv"
            if clean_path.exists():
                df = pd.read_csv(clean_path)
                match = df[df["student_name"].str.lower() == name_raw.lower()]
                if match.empty:
                    match = df[df["student_name"].str.lower().str.contains(name_raw.lower(), na=False)]
                if len(match) == 1:
                    return int(match.iloc[0]["student_id"]), None, None
                if len(match) > 1:
                    candidates = [
                        {"id": int(m["student_id"]), "name": m["student_name"], "father_name": m.get("father_name", "")}
                        for _, m in match.head(8).iterrows()
                    ]
                    return None, f"Multiple students are named '{name_raw}' — pick the right one below.", candidates
            return None, f"No student named '{name_raw}' was found.", None
        return None, None, None

    if (id1_raw or name1_raw) and (id2_raw or name2_raw):
        resolved_id1, err1, candidates1 = resolve_id(id1_raw, name1_raw)
        resolved_id2, err2, candidates2 = resolve_id(id2_raw, name2_raw)
        if err1 or err2:
            error = err1 or err2
        elif resolved_id1 is None or resolved_id2 is None:
            error = "Please enter or select both students."
        else:
            rec1, res1 = _load_student_record(resolved_id1)
            rec2, res2 = _load_student_record(resolved_id2)
            if rec1 is None or rec2 is None:
                error = "One or both students weren't found. Check the name/ID and try again."
            else:
                student_a = {"record": rec1, "result": res1}
                student_b = {"record": rec2, "result": res2}

    return render_template(
        "compare.html",
        student_a=student_a,
        student_b=student_b,
        error=error,
        name1=name1_raw,
        name2=name2_raw,
        id1=id1_raw,
        id2=id2_raw,
        candidates1=candidates1,
        candidates2=candidates2,
        models_ready=predictor.ready,
    )


@app.route("/api/students-search")
def api_students_search():
    q = (request.args.get("q") or "").strip().lower()
    clean_path = PROCESSED_DIR / "student_data_clean.csv"
    if not q or not clean_path.exists():
        return jsonify([])
    df = pd.read_csv(clean_path)
    match = df[df["student_name"].str.lower().str.contains(q, na=False)].head(10)
    results = [
        {
            "id": int(r["student_id"]),
            "name": r["student_name"],
            "father_name": r.get("father_name", ""),
        }
        for _, r in match.iterrows()
    ]
    return jsonify(results)


@app.route("/college")
def college_overview():
    """Whole-college + program-wise results, attendance and dropout chance."""
    clean_path = PROCESSED_DIR / "student_data_clean.csv"
    summary = None
    if clean_path.exists() and ca.has_required_columns(pd.read_csv(clean_path, nrows=1)):
        df = pd.read_csv(clean_path)
        preds = None
        if predictor.ready:
            try:
                preds = predictor.predict_frame(df)
            except Exception:  # noqa: BLE001 - stale models/data: still show recorded numbers
                preds = None
        summary = ca.college_summary(df, preds)
    return render_template(
        "college.html",
        summary=summary,
        causes=ca.CAUSE_GROUPS,
        models_ready=predictor.ready,
    )


@app.route("/dropouts")
def dropouts():
    """List of High dropout-risk students with their justifiable causes.
    Filter by program and/or cause; click a name for full detail."""
    clean_path = PROCESSED_DIR / "student_data_clean.csv"
    program = request.args.get("program", "").strip()
    cause = request.args.get("cause", "").strip()
    result = None
    programs = []
    if clean_path.exists() and ca.has_required_columns(pd.read_csv(clean_path, nrows=1)):
        df = pd.read_csv(clean_path)
        programs = sorted(df["program"].dropna().unique().tolist())
        result = ca.watchlist(df, program=program, cause=cause)
    return render_template(
        "dropouts.html",
        result=result,
        programs=programs,
        causes=ca.CAUSE_GROUPS,
        sel_program=program,
        sel_cause=cause,
        models_ready=predictor.ready,
    )


@app.route("/search")
def search_student():
    """Find a particular student by roll no or father name (both unique) and
    show their prediction."""
    clean_path = PROCESSED_DIR / "student_data_clean.csv"
    q = request.args.get("q", "").strip()
    by = request.args.get("by", "roll_no").strip()
    if by not in ca.SEARCH_FIELDS:
        by = "roll_no"
    rows = []
    searched = bool(q)
    if q and clean_path.exists() and ca.has_required_columns(pd.read_csv(clean_path, nrows=1)):
        df = pd.read_csv(clean_path)
        found = ca.search_students(df, q, field=by)
        if len(found) == 1:  # roll no / father name are unique: go straight to that student
            return redirect(url_for("student_detail", student_id=int(found.iloc[0]["student_id"])))
        preds = None
        if len(found) and predictor.ready:
            try:
                preds = predictor.predict_frame(found)
            except Exception:  # noqa: BLE001
                preds = None
        for idx, r in found.iterrows():
            p = preds.loc[idx] if preds is not None else None
            rows.append(
                {
                    "student_id": int(r["student_id"]),
                    "roll_no": r.get("roll_no", "—"),
                    "student_name": r["student_name"],
                    "father_name": r["father_name"],
                    "father_mobile": r.get("father_mobile", "—"),
                    "program": r.get("program", "—"),
                    "class_year": r.get("class_year", "—"),
                    "attendance": r["attendance_percentage"],
                    "actual_marks": r["final_marks"],
                    "eval_score": ca.eval_score_value(r["attendance_percentage"], r["final_marks"], r["discipline_score"]),
                    "eval_grade": ca.eval_grade(ca.eval_score_value(r["attendance_percentage"], r["final_marks"], r["discipline_score"])),
                    "predicted_marks": p["predicted_marks"] if p is not None else None,
                    "predicted_category": p["predicted_category"] if p is not None else None,
                    "predicted_dropout": p["predicted_dropout"] if p is not None else None,
                    "causes": ca.split_causes(r.get("primary_cause")),
                }
            )
    return render_template(
        "search.html", q=q, by=by, fields=ca.SEARCH_FIELDS, rows=rows, searched=searched,
        models_ready=predictor.ready,
    )


@app.route("/program/<path:program_name>")
def program_detail(program_name):
    """One department's own page: results, attendance, dropout risk, causes
    and the students who need attention, all for that program only."""
    df = _load_clean_df()
    data = None
    if df is not None:
        group = df[df["program"] == program_name]
        preds = None
        if len(group) and predictor.ready:
            try:
                preds = predictor.predict_frame(group)
            except Exception:  # noqa: BLE001 - stale models: show recorded numbers only
                preds = None
        data = ca.program_overview(df, program_name, preds)
    status = 200 if (data or df is None) else 404
    return (
        render_template(
            "program.html",
            data=data,
            program=program_name,
            data_missing=df is None,
            causes=ca.CAUSE_GROUPS,
            models_ready=predictor.ready,
        ),
        status,
    )


@app.route("/evaluation")
def evaluation():
    """Performance evaluation at college / program / student level using the
    supervisor's criteria: attendance, high marks, discipline/uniform."""
    clean_path = PROCESSED_DIR / "student_data_clean.csv"
    summary = None
    if clean_path.exists() and ca.has_required_columns(pd.read_csv(clean_path, nrows=1)):
        summary = ca.evaluation_summary(pd.read_csv(clean_path))
    return render_template("evaluation.html", summary=summary, models_ready=predictor.ready)


def _load_clean_df():
    clean_path = PROCESSED_DIR / "student_data_clean.csv"
    if clean_path.exists() and ca.has_required_columns(pd.read_csv(clean_path, nrows=1)):
        return pd.read_csv(clean_path)
    return None


@app.route("/reports", methods=["GET", "POST"])
def reports_page():
    """Preview the automatic reports and submit them (save to outbox + e-mail
    administration/staff when SMTP is configured)."""
    df = _load_clean_df()
    preview = None
    counts = {}
    delivery = None
    programs = []
    if df is not None:
        programs = sorted(df["program"].dropna().unique().tolist())
        all_reports = report_service.build_all(df)
        counts = report_service.counts_by_audience(all_reports)
        preview = all_reports[0]  # administration report
        if request.method == "POST":
            delivery = report_service.deliver(all_reports)
    return render_template(
        "reports.html",
        preview=preview,
        programs=programs,
        counts=counts,
        delivery=delivery,
        smtp_ready=report_service.smtp_settings() is not None,
        auto_hours=report_service.auto_interval_hours(),
        auto_state=report_service.load_auto_state(),
        recipients=report_service.load_recipients(),
        models_ready=predictor.ready,
    )


@app.route("/complaints")
def complaints_page():
    return render_template(
        "complaints.html", rows=complaint_store.list_complaints(), models_ready=predictor.ready
    )


@app.route("/reports/pdf")
def report_pdf():
    """PDF of the administration report, or of one program's staff report
    with ?program=<name>."""
    df = _load_clean_df()
    if df is None:
        return Response("No up-to-date data. Run the pipeline first.", status=409, mimetype="text/plain")
    program = request.args.get("program", "").strip()
    if program:
        match = [r for r in report_service.build_staff_reports(df) if r["name"] == f"{program} teaching staff"]
        if not match:
            return Response("Unknown program.", status=404, mimetype="text/plain")
        rep, filename = match[0], f"report_{program}.pdf"
    else:
        rep, filename = report_service.build_admin_report(df), "report_college.pdf"
    try:
        pdf = report_service.report_to_pdf_bytes(rep["subject"], rep["body"])
    except ImportError:
        return Response(
            "PDF export needs the 'reportlab' package. Run: pip install reportlab",
            status=501,
            mimetype="text/plain",
        )
    return Response(
        pdf, mimetype="application/pdf", headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@app.route("/api/predict", methods=["POST"])
@csrf.exempt  # JSON API: no browser form to carry a token (cookie is SameSite=Lax)
def api_predict():
    try:
        payload = request.get_json(force=True)
        result = predictor.predict(payload)
        return jsonify({"success": True, "result": result})
    except Exception as e:  # noqa: BLE001
        return jsonify({"success": False, "error": str(e)}), 400


@app.route("/api/dashboard-data")
def api_dashboard_data():
    return jsonify(_dashboard_stats())


@app.route("/api/chat", methods=["POST"])
@csrf.exempt  # public chat endpoint (student status / complaints); has no logged-in actions
def api_chat():
    data = request.get_json(force=True, silent=True) or {}
    message = (data.get("message") or "").strip()
    reply = get_answer(message)
    return jsonify({"reply": reply})


@app.route("/figures/<path:filename>")
def figures(filename):
    return send_from_directory(REPORTS_DIR / "figures", filename)


if __name__ == "__main__":
    debug = True
    # Automatic report submission runs in a background thread. With the debug
    # reloader the app starts twice, so only the process that actually serves
    # requests (WERKZEUG_RUN_MAIN) starts it.
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true" or not debug:
        if report_service.start_auto_submission(_load_clean_df):
            print(f"Automatic report submission is ON (every {report_service.auto_interval_hours():g} hours).")
        if sms_service.start_auto_send(lambda: _appreciation_items(_load_clean_df())[0]):
            print(f"Automatic parent SMS is ON (every {sms_service.settings()['auto_hours']:g} hours, mode: {sms_service.settings()['mode']}).")
    app.run(debug=debug, host="127.0.0.1", port=5000)
