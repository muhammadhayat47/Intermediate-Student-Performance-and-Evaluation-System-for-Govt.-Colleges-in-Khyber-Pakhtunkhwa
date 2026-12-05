"""
reports.py
----------
Automatic performance-evaluation report generation and submission.

Audiences (from the supervisor's notes):
  * College administration  - one college-wide report
  * Teaching staff          - one report per program (summary + high-risk list)
  * Students                - one short personal report per flagged student
  * Students' parents       - one short alert per flagged student

How "submission" works (kept honest about what can run offline):
  * Every report is ALWAYS saved as a text file in reports/outbox/<timestamp>/.
  * Reports for administration and teaching staff are ALSO e-mailed, if
      - SMTP settings are present in environment variables
        (SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM), and
      - recipient e-mail addresses are listed in data/recipients.json
        (see data/recipients.example.json).
  * Students/parents have only a phone number in the dataset (no e-mail), so
    their reports are saved with the phone number for the college office to
    forward (e.g. via WhatsApp/SMS) - the system never pretends to have sent them.

Run automatically on a schedule with scripts/send_reports.py
(e.g. Windows Task Scheduler, weekly).
"""

import json
import os
import smtplib
import ssl
import threading
import time
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

import pandas as pd

import college_analytics as ca
from notifications import COLLEGE_NAME

ROOT = Path(__file__).resolve().parents[2]
OUTBOX_DIR = ROOT / "reports" / "outbox"
RECIPIENTS_PATH = ROOT / "data" / "recipients.json"
SMTP_PATH = ROOT / "data" / "smtp.json"

MAX_INDIVIDUAL_REPORTS = 50  # per audience, worst-affected first


# ---------------------------------------------------------------- configuration

def load_recipients() -> dict:
    if not RECIPIENTS_PATH.exists():
        return {"administration": [], "teaching_staff": {}}
    try:
        with open(RECIPIENTS_PATH, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {"administration": [], "teaching_staff": {}}
    data.setdefault("administration", [])
    data.setdefault("teaching_staff", {})
    return data


def smtp_settings():
    """Returns SMTP settings dict, or None when e-mail is not configured.

    Settings come from environment variables (SMTP_HOST, SMTP_PORT, SMTP_USER,
    SMTP_PASSWORD, SMTP_FROM) or, more simply, from data/smtp.json
    (copy data/smtp.example.json). Environment variables win if both exist.
    """
    file_cfg = {}
    if SMTP_PATH.exists():
        try:
            with open(SMTP_PATH, encoding="utf-8") as f:
                file_cfg = json.load(f)
        except (OSError, ValueError):
            file_cfg = {}

    def pick(env_key, json_key, default=None):
        return os.environ.get(env_key) or file_cfg.get(json_key) or default

    host = pick("SMTP_HOST", "host")
    sender = pick("SMTP_FROM", "from") or pick("SMTP_USER", "user")
    if not host or not sender:
        return None
    return {
        "host": host,
        "port": int(pick("SMTP_PORT", "port", 587)),
        "user": pick("SMTP_USER", "user"),
        "password": pick("SMTP_PASSWORD", "password"),
        "sender": sender,
    }


# --------------------------------------------------------------- report writing

def _causes_text(causes: list) -> str:
    return ", ".join(causes) if causes else "no specific cause flagged"


def build_admin_report(df: pd.DataFrame) -> dict:
    s = ca.college_summary(df)["overall"]
    programs = ca.college_summary(df)["programs"]
    ev = ca.evaluation_summary(df)
    lines = [
        f"Performance Evaluation Report - {COLLEGE_NAME}",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "",
        "COLLEGE-WIDE RESULT",
        f"  Students evaluated      : {s['total_students']}",
        f"  Pass result (marks>=50) : {s['pass_pct']}%",
        f"  Average marks           : {s['avg_marks']}%",
        f"  Overall attendance      : {s['avg_attendance']}%  "
        f"(class {s['avg_class_attendance']}%, mid-term {s['avg_midterm_attendance']}%, quiz {s['avg_quiz_attendance']}%)",
        f"  Students below 75% att. : {s['below_75_attendance_pct']}%",
        f"  Evaluation score        : {ev['overall']['avg_score']} ({ev['overall']['grade']})",
        f"  High dropout risk       : {s['high_risk_count']} students ({s['high_risk_pct']}%)",
        "",
        "JUSTIFIABLE CAUSES AMONG HIGH-RISK STUDENTS (each student counted once, under their main cause)",
    ]
    for cause in ca.CAUSE_GROUPS:
        lines.append(f"  {cause:<20}: {s['cause_counts'][cause]} ({s['cause_pct_of_high_risk'][cause]}%)")
    lines += ["", "PROGRAM-WISE", f"  {'Program':<18}{'Students':>9}{'Pass %':>8}{'Attend.':>9}{'High risk %':>13}"]
    for p in programs:
        lines.append(
            f"  {p['program']:<18}{p['total_students']:>9}{p['pass_pct']:>8}{p['avg_attendance']:>9}{p['high_risk_pct']:>13}"
        )
    lines += [
        "",
        "Note: figures are risk indicators from a machine-learning early-warning system, "
        "not final judgments about any student.",
    ]
    return {
        "audience": "Administration",
        "name": "College administration",
        "subject": f"Performance evaluation report - {COLLEGE_NAME}",
        "body": "\n".join(lines),
        "emails": load_recipients()["administration"],
        "phone": "",
    }


def build_staff_reports(df: pd.DataFrame) -> list:
    recipients = load_recipients()["teaching_staff"]
    reports = []
    for prog, g in df.groupby("program"):
        s = ca._group_summary(g)  # noqa: SLF001 - same package
        wl = ca.watchlist(g, limit=25)
        lines = [
            f"Program Report: {prog} - {COLLEGE_NAME}",
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            "",
            f"Students: {s['total_students']} | Pass: {s['pass_pct']}% | Avg marks: {s['avg_marks']}% | "
            f"Attendance: {s['avg_attendance']}% | High dropout risk: {s['high_risk_count']} ({s['high_risk_pct']}%)",
            "",
            f"HIGH-RISK STUDENTS (showing {wl['shown']} of {wl['total']}, lowest attendance first)",
        ]
        for r in wl["rows"]:
            lines.append(
                f"  {r['roll_no']:<12} {r['student_name']:<18} S/O {r['father_name']:<18} "
                f"att {r['attendance']}%  main cause: {r['main_cause']}"
                + (f"  (also: {_causes_text(r['other_causes'])})" if r["other_causes"] else "")
            )
        reports.append(
            {
                "audience": "Teaching staff",
                "name": f"{prog} teaching staff",
                "subject": f"{prog}: students needing attention - {COLLEGE_NAME}",
                "body": "\n".join(lines),
                "emails": recipients.get(prog, []),
                "phone": "",
            }
        )
    return reports


def _flagged(df: pd.DataFrame) -> pd.DataFrame:
    flagged = df[(df["dropout_risk"] == "High") | (df["performance_category"] == "Poor")].copy()
    flagged["_p"] = flagged["dropout_risk"].map({"High": 0, "Medium": 1, "Low": 2}).fillna(2)
    return flagged.sort_values(["_p", "attendance_percentage"]).head(MAX_INDIVIDUAL_REPORTS)


def build_student_and_parent_reports(df: pd.DataFrame) -> list:
    reports = []
    for _, r in _flagged(df).iterrows():
        causes = ca.split_causes(r["primary_cause"])
        score = ca.eval_score_value(r["attendance_percentage"], r["final_marks"], r["discipline_score"])
        facts = (
            f"  Attendance: {r['attendance_percentage']}% | Marks: {r['final_marks']}% | "
            f"Discipline: {r['discipline_score']}/10 | Evaluation score: {score} ({ca.eval_grade(score)})\n"
            f"  Dropout risk: {r['dropout_risk']} | Areas to improve: {_causes_text(causes)}"
        )
        student_body = (
            f"Dear {r['student_name']} ({r['roll_no']}),\n\n"
            f"Your latest performance summary at {COLLEGE_NAME}:\n{facts}\n\n"
            "Please speak with your teachers if you need help improving. We want you to succeed.\n\n"
            f"Regards,\n{COLLEGE_NAME}"
        )
        parent_body = (
            f"Respected {r['father_name']},\n\n"
            f"This is an update from {COLLEGE_NAME} about {r['student_name']} ({r['roll_no']}, {r['program']}).\n"
            f"{facts}\n\n"
            "We would welcome a short conversation to discuss how we can support your child. "
            "Please contact the college office at your convenience.\n\n"
            f"Regards,\n{COLLEGE_NAME}"
        )
        phone = str(r.get("contact_number", "") or "")
        father_phone = str(r.get("father_mobile", "") or "") or phone
        reports.append(
            {
                "audience": "Student",
                "name": f"{r['student_name']} ({r['roll_no']})",
                "subject": f"Your performance summary - {COLLEGE_NAME}",
                "body": student_body,
                "emails": [],
                "phone": phone,
            }
        )
        reports.append(
            {
                "audience": "Parent",
                "name": f"Parent of {r['student_name']} ({r['roll_no']})",
                "subject": f"Academic update regarding {r['student_name']} - {COLLEGE_NAME}",
                "body": parent_body,
                "emails": [],
                "phone": father_phone,
            }
        )
    return reports


def build_all(df: pd.DataFrame) -> list:
    return [build_admin_report(df)] + build_staff_reports(df) + build_student_and_parent_reports(df)


# -------------------------------------------------------------------- delivery

def _safe(text: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in text)[:60]


def _is_placeholder(value) -> bool:
    """True while smtp.json still holds the example text (PASTE-..., your-...)."""
    return (value or "").strip().lower().startswith(("paste-", "put-", "your-"))


def _send_email(cfg: dict, to_addrs: list, subject: str, body: str):
    msg = EmailMessage()
    msg["From"] = cfg["sender"]
    msg["To"] = ", ".join(to_addrs)
    msg["Subject"] = subject
    msg.set_content(body)
    port = int(cfg["port"])
    if port == 465:  # implicit SSL - the alternative when port 587 is blocked on the network
        server = smtplib.SMTP_SSL(cfg["host"], port, timeout=30, context=ssl.create_default_context())
    else:
        server = smtplib.SMTP(cfg["host"], port, timeout=30)
    with server:
        if port != 465:
            server.starttls(context=ssl.create_default_context())
        if cfg["user"] and cfg["password"]:
            server.login(cfg["user"], cfg["password"])
        server.send_message(msg)


def email_is_ready() -> bool:
    """True when smtp.json (or the environment) holds real e-mail settings, not the example text."""
    cfg = smtp_settings()
    return cfg is not None and not _is_placeholder(cfg.get("password")) and not _is_placeholder(cfg.get("user"))


def send_email(to_addrs: list, subject: str, body: str) -> None:
    """Sends ONE e-mail right now using the SMTP settings (data/smtp.json or
    environment variables). Raises RuntimeError if e-mail is not set up; any
    SMTP problem (wrong password, no internet...) is raised as it happens."""
    cfg = smtp_settings()
    if not email_is_ready():
        raise RuntimeError("E-mail is not set up yet.")
    _send_email(cfg, to_addrs, subject, body)


def deliver(reports: list) -> dict:
    """Saves every report to the outbox and e-mails those that have e-mail
    recipients (only if SMTP is configured). Returns a summary dict."""
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    folder = OUTBOX_DIR / stamp
    folder.mkdir(parents=True, exist_ok=True)
    cfg = smtp_settings()

    saved = emailed = skipped_no_smtp = 0
    errors = []
    for i, rep in enumerate(reports, start=1):
        header = [f"Audience : {rep['audience']}", f"To       : {rep['name']}"]
        if rep["emails"]:
            header.append("E-mail   : " + ", ".join(rep["emails"]))
        if rep["phone"]:
            header.append(f"Phone    : {rep['phone']}  (forward manually - no e-mail on record)")
        header.append(f"Subject  : {rep['subject']}")
        text = "\n".join(header) + "\n" + "-" * 60 + "\n" + rep["body"] + "\n"
        (folder / f"{i:03d}_{_safe(rep['audience'])}_{_safe(rep['name'])}.txt").write_text(text, encoding="utf-8")
        saved += 1

        if rep["emails"]:
            if cfg is None:
                skipped_no_smtp += 1
                continue
            try:
                _send_email(cfg, rep["emails"], rep["subject"], rep["body"])
                emailed += 1
            except Exception as e:  # noqa: BLE001
                errors.append(f"{rep['name']}: {e}")

    return {
        "folder": str(folder),
        "saved": saved,
        "emailed": emailed,
        "skipped_no_smtp": skipped_no_smtp,
        "errors": errors,
        "smtp_configured": cfg is not None,
    }


# ------------------------------------------------------------------ PDF export

def report_to_pdf_bytes(title: str, body: str) -> bytes:
    """Renders a plain-text report as a simple, clean PDF. Requires the
    optional `reportlab` package (pip install reportlab); raises ImportError
    if it is missing."""
    from io import BytesIO

    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, Preformatted, SimpleDocTemplate, Spacer

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm,
        title=title,
    )
    styles = getSampleStyleSheet()
    mono = ParagraphStyle("mono", parent=styles["Code"], fontName="Courier", fontSize=7.5, leading=10)
    story = [Paragraph(title, styles["Title"]), Spacer(1, 0.4 * cm), Preformatted(body, mono)]
    doc.build(story)
    return buf.getvalue()


def _pdf_value(value, suffix: str = "") -> str:
    """Text for one cell of the student PDF: blanks and NaN become a dash."""
    if value is None:
        return "\u2014"
    try:
        if value != value:  # NaN
            return "\u2014"
    except Exception:  # noqa: BLE001
        pass
    text = f"{value:.1f}" if isinstance(value, float) else str(value).strip()
    return f"{text}{suffix}" if text else "\u2014"


def student_report_pdf_bytes(record: dict, result: dict, trend: dict | None = None) -> bytes:
    """One student's own report as a PDF: personal details, academic record,
    evaluation score, prediction, contributing factors, dropout causes and the
    month-by-month history. Needs the optional `reportlab` package (raises
    ImportError if it is missing)."""
    from io import BytesIO
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    cell = ParagraphStyle("cell", parent=styles["Normal"], fontSize=9, leading=11.5)
    cell_bold = ParagraphStyle("cell_bold", parent=cell, fontName="Helvetica-Bold")
    big = ParagraphStyle("big", parent=cell, fontName="Helvetica-Bold", fontSize=11, leading=14)
    note = ParagraphStyle("note", parent=cell, fontSize=8, textColor=colors.HexColor("#666666"))
    college_style = ParagraphStyle(
        "college", parent=styles["Title"], fontSize=16, leading=20, alignment=TA_CENTER, spaceAfter=2
    )
    centered = ParagraphStyle(
        "centered", parent=cell, fontSize=10, alignment=TA_CENTER, textColor=colors.HexColor("#444444")
    )
    heading = ParagraphStyle(
        "heading", parent=styles["Heading2"], fontSize=12, spaceBefore=12, spaceAfter=5,
        textColor=colors.HexColor("#1f3a68"),
    )

    line = colors.HexColor("#c9d1e0")
    shade = colors.HexColor("#eef2fa")
    width = 17.4 * cm  # A4 width minus the two 1.8 cm margins
    grid = [
        ("GRID", (0, 0), (-1, -1), 0.4, line),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]

    def para(text, style=cell):
        return Paragraph(escape(str(text)), style)

    def coloured(text, hex_colour):
        return Paragraph(f'<font color="{hex_colour}">{escape(str(text))}</font>', big)

    def key_value(rows):
        table = Table([[para(k, cell_bold), para(v)] for k, v in rows], colWidths=[5.6 * cm, width - 5.6 * cm])
        table.setStyle(TableStyle(grid + [("BACKGROUND", (0, 0), (0, -1), shade)]))
        return table

    def label_of(item):
        if isinstance(item, dict):
            return item.get("label") or item.get("text") or str(item)
        return str(item)

    def rec(key, suffix=""):
        return _pdf_value(record.get(key), suffix)

    # ---- headline numbers
    score = record.get("eval_score")
    try:
        grade = ca.eval_grade(float(score))
    except (TypeError, ValueError):
        grade = "\u2014"
    risk = str(result.get("dropout_risk", "\u2014"))
    category = str(result.get("performance_category", "\u2014"))
    risk_colour = {"High": "#c0392b", "Medium": "#d68910", "Low": "#1e8449"}.get(risk, "#222222")
    category_colour = {"Poor": "#c0392b", "Average": "#d68910", "Good": "#1e8449", "Excellent": "#1e8449"}.get(
        category, "#222222"
    )
    summary = Table(
        [
            [para("Evaluation score", cell_bold), para("Predicted marks", cell_bold),
             para("Performance", cell_bold), para("Dropout risk", cell_bold)],
            [para(f"{_pdf_value(score)} / 100  ({grade})", big),
             para(_pdf_value(result.get("predicted_marks"), "%"), big),
             coloured(category, category_colour), coloured(risk, risk_colour)],
        ],
        colWidths=[width / 4] * 4,
    )
    summary.setStyle(TableStyle(grid + [("BACKGROUND", (0, 0), (-1, 0), shade)]))

    probabilities = result.get("dropout_probabilities") or {}
    prediction_rows = [
        ("Recorded final marks", rec("actual_marks", "%")),
        ("Recorded dropout risk", rec("actual_dropout")),
    ]
    if probabilities:
        prediction_rows.append(
            ("Dropout probability", ", ".join(f"{k} {probabilities.get(k, 0) * 100:.0f}%" for k in ("Low", "Medium", "High")))
        )

    story = [
        Paragraph(escape(COLLEGE_NAME), college_style),
        Paragraph("Student Performance Report", centered),
        Paragraph(f"Generated on {datetime.now().strftime('%d %B %Y')}", centered),
        Spacer(1, 0.3 * cm),
        Paragraph("Student details", heading),
        key_value([
            ("Student name", rec("student_name")), ("Father's name", rec("father_name")),
            ("Father's mobile", rec("father_mobile")), ("Roll no", rec("roll_no")),
            ("Student ID", rec("student_id")), ("Program", rec("program")),
            ("Class / year", rec("class_year")), ("Gender", rec("gender")), ("Age", rec("age")),
            ("Date of birth", rec("date_of_birth")), ("Contact number", rec("contact_number")),
            ("Address", rec("address")),
        ]),
        Paragraph("Evaluation and prediction", heading),
        summary,
        Spacer(1, 0.2 * cm),
        key_value(prediction_rows),
        Paragraph("Academic record", heading),
        key_value([
            ("Overall attendance", rec("attendance_percentage", "%")),
            ("Class attendance", rec("class_attendance_percentage", "%")),
            ("Mid-term attendance", rec("midterm_attendance_percentage", "%")),
            ("Quiz attendance", rec("quiz_attendance_percentage", "%")),
            ("Assignment marks (average)", rec("assignment_marks_avg", "%")),
            ("Quiz marks (average)", rec("quiz_marks_avg", "%")),
            ("Mid-term marks", rec("midterm_marks", "%")),
            ("Previous GPA", rec("previous_gpa_pct", "%")),
            ("Failed subjects", rec("failed_subjects_count")),
            ("Study hours per week", rec("study_hours_per_week")),
            ("Class participation score", rec("class_participation_score")),
            ("Discipline score", rec("discipline_score", " / 10")),
        ]),
    ]

    factors = result.get("contributing_factors") or []
    if factors:
        rows = [
            [para("Risk" if f.get("type") == "risk" else "Strength", cell_bold), para(f.get("text", ""))]
            for f in factors
        ]
        table = Table(rows, colWidths=[2.4 * cm, width - 2.4 * cm])
        table.setStyle(TableStyle(grid + [("BACKGROUND", (0, 0), (0, -1), shade)]))
        story += [Paragraph("Contributing factors", heading), table]

    causes = record.get("causes") or []
    if causes:
        rows = [[para("\u2022"), para(label_of(c))] for c in causes]
        table = Table(rows, colWidths=[0.8 * cm, width - 0.8 * cm])
        table.setStyle(TableStyle(grid))
        story += [Paragraph("Dropout causes", heading)]
        if record.get("main_cause"):
            story += [para(f"Main cause: {label_of(record['main_cause'])}", cell_bold), Spacer(1, 0.15 * cm)]
        story += [table]

    if trend and trend.get("labels"):
        rows = [[para("Month", cell_bold), para("Attendance %", cell_bold), para("Test marks %", cell_bold)]]
        for label, att, marks in zip(trend["labels"], trend["attendance"], trend["marks"]):
            rows.append([para(label), para(_pdf_value(float(att))), para(_pdf_value(float(marks)))])
        table = Table(rows, colWidths=[width / 3] * 3)
        table.setStyle(TableStyle(grid + [("BACKGROUND", (0, 0), (-1, 0), shade)]))
        story += [Paragraph("Month-by-month history", heading), table]

    story += [
        Spacer(1, 0.5 * cm),
        Paragraph(
            "Predictions come from a machine-learning model trained on sample data. They are guidance for "
            "teachers and parents, not a final decision about the student.",
            note,
        ),
    ]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#777777"))
        canvas.drawString(1.8 * cm, 1.0 * cm, f"{COLLEGE_NAME} - student report")
        canvas.drawRightString(A4[0] - 1.8 * cm, 1.0 * cm, f"Page {doc.page}")
        canvas.restoreState()

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.6 * cm, bottomMargin=1.8 * cm,
        title=f"Student report - {record.get('student_name', '')}",
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


# ------------------------------------------------- automatic (scheduled) submission

AUTO_STATE_PATH = ROOT / "data" / "auto_reports_state.json"
DEFAULT_AUTO_HOURS = 168.0  # weekly


def auto_interval_hours() -> float:
    """How often reports are submitted automatically while the app is running.
    Set the AUTO_REPORTS_HOURS environment variable to change it; 0 turns
    automatic submission off."""
    raw = os.environ.get("AUTO_REPORTS_HOURS", "").strip()
    if not raw:
        return DEFAULT_AUTO_HOURS
    try:
        return max(0.0, float(raw))
    except ValueError:
        return DEFAULT_AUTO_HOURS


def load_auto_state() -> dict:
    if not AUTO_STATE_PATH.exists():
        return {}
    try:
        with open(AUTO_STATE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_auto_state(state: dict) -> None:
    try:
        AUTO_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(AUTO_STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
    except OSError:
        pass


def run_auto_submission(load_df) -> dict:
    """Generates and submits every report once, and records when it happened."""
    df = load_df()
    if df is None:
        state = {"last_run": datetime.now().strftime("%Y-%m-%d %H:%M"),
                 "status": "waiting: no up-to-date data yet (run the pipeline); will retry hourly"}
        _save_auto_state(state)
        return state
    result = deliver(build_all(df))
    state = {
        "last_run_ts": time.time(),
        "last_run": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "status": "ok" if not result["errors"] else "finished with e-mail errors",
        "saved": result["saved"],
        "emailed": result["emailed"],
        "folder": result["folder"],
    }
    _save_auto_state(state)
    return state


def start_auto_submission(load_df) -> bool:
    """Starts a background thread that submits all reports every
    AUTO_REPORTS_HOURS hours (default: weekly) while the app is running.
    Returns False if automatic submission is switched off."""
    hours = auto_interval_hours()
    if hours <= 0:
        return False

    def loop():
        while True:
            last = float(load_auto_state().get("last_run_ts", 0))
            due_in = last + hours * 3600 - time.time()
            if due_in <= 0:
                try:
                    run_auto_submission(load_df)
                except Exception as e:  # noqa: BLE001 - never let the thread die
                    _save_auto_state({"last_run_ts": time.time(), "last_run": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                      "status": f"error: {e}"})
                due_in = hours * 3600
            time.sleep(min(max(due_in, 60), 3600))

    threading.Thread(target=loop, name="auto-report-submission", daemon=True).start()
    return True


def counts_by_audience(reports: list) -> dict:
    out = {}
    for r in reports:
        out[r["audience"]] = out.get(r["audience"], 0) + 1
    return out
