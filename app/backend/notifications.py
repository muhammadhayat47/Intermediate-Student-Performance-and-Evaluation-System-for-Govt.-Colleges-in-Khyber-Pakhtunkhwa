"""
notifications.py
-----------------
Composes ready-to-send parent/student alert messages for students the
models have flagged as High dropout risk or Poor predicted performance.

IMPORTANT — what this module does NOT do:
This system has no real phone numbers or emails (the dataset is synthetic),
and sending real SMS/WhatsApp messages automatically requires a paid,
internet-connected provider (e.g. Twilio) with verified contact numbers.
Building that in would be dishonest about what a free, offline student
project can actually do. Instead, this module generates the message text;
the email is then sent by the server itself (SMTP, see app.py::send_alert_email);
WhatsApp is not used. The person using the app types the father's email address.
"""

COLLEGE_NAME = "Govt. Post Graduate College, Landikotal"


def whatsapp_number(mobile) -> str:
    """Converts a Pakistani mobile like '0300-1234567' to the international
    digits wa.me expects ('923001234567'). Returns '' if there's no number."""
    digits = "".join(ch for ch in str(mobile or "") if ch.isdigit())
    if not digits:
        return ""
    if digits.startswith("0"):
        digits = "92" + digits[1:]
    elif not digits.startswith("92"):
        digits = "92" + digits
    return digits


def compose_alert(record: dict, result: dict) -> dict:
    """Builds a subject + body message for one flagged student.

    `record` / `result` follow the shapes produced by
    app.py::_load_student_record (or the equivalent inline dict built in
    the /notifications route).
    """
    student_name = record.get("student_name") or "the student"
    father_name = record.get("father_name") or "Guardian"
    student_id = record.get("student_id")
    risk = result.get("dropout_risk")
    category = result.get("performance_category")
    marks = result.get("predicted_marks")
    factors = result.get("contributing_factors") or []

    risk_factors = [f["text"] for f in factors if f.get("type") == "risk"][:4]

    subject = f"Academic update regarding {student_name} (ID #{student_id})"

    lines = [
        f"Respected {father_name},",
        "",
        f"This is an update from {COLLEGE_NAME} regarding {student_name} (ID #{student_id}).",
        "",
        "Based on recent academic records, our early-warning system has flagged:",
        f"  - Dropout risk: {risk}",
        f"  - Predicted performance: {category} ({marks}%)",
    ]

    if risk_factors:
        lines.append("")
        lines.append("Key factors noted:")
        for f in risk_factors:
            lines.append(f"  - {f}")

    lines += [
        "",
        f"We would welcome a short conversation with {student_name} and are happy to discuss "
        "additional academic support. Please feel free to contact us at your convenience.",
        "",
        "Regards,",
        COLLEGE_NAME,
    ]

    body = "\n".join(lines)
    return {"subject": subject, "body": body}


# ---------------------------------------------------------------------------
# Appreciation SMS for parents (OPTIONAL) - extra / bonus performance
#
# Good-news messages for students doing well. Nothing is sent automatically:
# the page drafts a short SMS and the person opens it in their own phone's SMS
# app (sms: link), WhatsApp, or copies it - same approach as the alerts above.
#
# Change the numbers below to change who counts as "Bonus" or "Extra".
#   Bonus = Outstanding overall (evaluation score at or above BONUS_MIN_SCORE:
#           40% attendance + 40% marks + 20% discipline).
#   Extra = not Bonus, but stands out in at least one area (very high
#           attendance, discipline or marks), is passing, and is not High
#           dropout risk.
# ---------------------------------------------------------------------------
BONUS_MIN_SCORE = 80
EXTRA_ATTENDANCE = 95
EXTRA_DISCIPLINE = 9
EXTRA_MARKS = 85
PASS_MARK = 50


def sms_number(mobile) -> str:
    """International format for an sms: link ('+923001234567'), or ''."""
    digits = whatsapp_number(mobile)
    return f"+{digits}" if digits else ""


def appreciation_tier(row):
    """Returns ("Bonus" | "Extra", [standout points]) for a student who
    deserves a good-news message, or None. `row` needs eval_score,
    attendance_percentage, discipline_score and final_marks (and optionally
    dropout_risk)."""
    attendance = float(row["attendance_percentage"])
    discipline = float(row["discipline_score"])
    marks = float(row["final_marks"])
    score = float(row["eval_score"])

    highlights = []
    if attendance >= EXTRA_ATTENDANCE:
        highlights.append(f"excellent attendance ({attendance:.0f}%)")
    if discipline >= EXTRA_DISCIPLINE:
        highlights.append("exemplary discipline")
    if marks >= EXTRA_MARKS:
        highlights.append(f"high marks ({marks:.0f}%)")

    if score >= BONUS_MIN_SCORE:
        return "Bonus", highlights
    if highlights and marks >= PASS_MARK and row.get("dropout_risk") != "High":
        return "Extra", highlights
    return None


def _join_phrases(items) -> str:
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def compose_appreciation(record: dict, tier: str, highlights, score: float) -> dict:
    """A short, SMS-length good-news message for one student's parent.
    This is recognition only - it does not promise marks, fees or prizes."""
    student = record.get("student_name") or "your child"
    father = record.get("father_name") or "Guardian"
    student_id = record.get("student_id")

    if tier == "Bonus":
        news = f"{student} (ID #{student_id}) has achieved outstanding performance this term"
    else:
        news = f"{student} (ID #{student_id}) has shown extra effort this term"
    detail = f" with {_join_phrases(highlights)}" if highlights else ""

    sms = (
        f"Respected {father}, we are pleased to share that {news}{detail} "
        f"(overall score {score:.0f}/100). Congratulations, and thank you for your support. "
        f"- {COLLEGE_NAME}"
    )
    return {"subject": f"Well done, {student}", "sms": sms}
