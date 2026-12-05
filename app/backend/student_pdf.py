"""
student_pdf.py
--------------
One student's own report as a PDF: personal details, attendance and marks,
the evaluation score, the model's prediction with its reasons, and the
month-by-month trend when that history exists.

Needs the `reportlab` package (it is in requirements.txt). If it is missing,
build_student_pdf() raises ImportError and the web page explains how to
install it.
"""

import math
from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape

import college_analytics as ca
from notifications import COLLEGE_NAME


def _txt(value, suffix="") -> str:
    """Text for any value; a dash when it is missing."""
    if value is None:
        return "-"
    if isinstance(value, float):
        if math.isnan(value):
            return "-"
        value = f"{value:.1f}".rstrip("0").rstrip(".")  # 85.0 -> 85, 78.45 -> 78.5
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return "-"
    return text + suffix


def build_student_pdf(record: dict, result: dict, trend=None) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    navy = colors.HexColor("#14213d")
    line = colors.HexColor("#d5d9e2")
    grey = colors.HexColor("#5b6478")
    soft = colors.HexColor("#f3f5fa")
    risk_hex = {"Low": "#1f8a4c", "Medium": "#b7791f", "High": "#c0392b"}
    width = 17.4 * cm  # A4 minus the side margins

    base = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=base["Normal"], fontName="Helvetica", fontSize=9.5, leading=13)
    small = ParagraphStyle("small", parent=body, fontSize=8, leading=11, textColor=grey)
    label = ParagraphStyle("label", parent=body, fontSize=8.5, leading=11, textColor=grey)
    h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=12, leading=15,
                        textColor=navy, spaceBefore=14, spaceAfter=5)
    college_style = ParagraphStyle("college", parent=body, fontName="Helvetica-Bold", fontSize=13, leading=16,
                                   textColor=colors.white)
    sub_style = ParagraphStyle("sub", parent=body, fontSize=9, leading=12, textColor=colors.HexColor("#c9d1e6"))
    name_style = ParagraphStyle("name", parent=body, fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=navy)
    big = ParagraphStyle("big", parent=body, fontName="Helvetica-Bold", fontSize=20, leading=24,
                         textColor=navy, alignment=1)
    big_label = ParagraphStyle("biglabel", parent=small, alignment=1)

    def pairs_table(pairs):
        """Label/value pairs laid out two per row."""
        rows = []
        for i in range(0, len(pairs), 2):
            left = pairs[i]
            right = pairs[i + 1] if i + 1 < len(pairs) else None
            rows.append(
                [
                    Paragraph(escape(left[0]), label),
                    Paragraph(f"<b>{escape(left[1])}</b>", body),
                    Paragraph(escape(right[0]), label) if right else "",
                    Paragraph(f"<b>{escape(right[1])}</b>", body) if right else "",
                ]
            )
        t = Table(rows, colWidths=[3.5 * cm, 5.2 * cm, 3.5 * cm, 5.2 * cm])
        t.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.25, line),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ]
            )
        )
        return t

    # ---- header + name ----------------------------------------------------
    header = Table(
        [[Paragraph(escape(COLLEGE_NAME), college_style)],
         [Paragraph("Individual Student Performance Report", sub_style)]],
        colWidths=[width],
    )
    header.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), navy),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, 0), 10),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 10),
            ]
        )
    )

    story = [
        header,
        Spacer(1, 0.5 * cm),
        Paragraph(escape(_txt(record.get("student_name"))), name_style),
        Paragraph(
            escape(f"S/O {_txt(record.get('father_name'))}  |  Roll No {_txt(record.get('roll_no'))}  |  "
                   f"{_txt(record.get('program'))}, {_txt(record.get('class_year'))}"),
            body,
        ),
        Paragraph(escape(f"Generated {datetime.now():%d %B %Y, %H:%M}"), small),
    ]

    # ---- student information ---------------------------------------------
    story.append(Paragraph("Student information", h2))
    story.append(
        pairs_table(
            [
                ("Roll No", _txt(record.get("roll_no"))),
                ("Student ID", f"#{_txt(record.get('student_id'))}"),
                ("Father name", _txt(record.get("father_name"))),
                ("Father mobile", _txt(record.get("father_mobile"))),
                ("Program", _txt(record.get("program"))),
                ("Class", _txt(record.get("class_year"))),
                ("Gender", _txt(record.get("gender"))),
                ("Age", _txt(record.get("age"))),
                ("Date of birth", _txt(record.get("date_of_birth"))),
                ("Student contact", _txt(record.get("contact_number"))),
                ("Address", _txt(record.get("address"))),
            ]
        )
    )

    # ---- academic record --------------------------------------------------
    try:
        score = float(record.get("eval_score"))
        evaluation = f"{score:.0f} / 100 ({ca.eval_grade(score)})"
    except (TypeError, ValueError):
        evaluation = "-"
    story.append(Paragraph("Attendance, marks and discipline", h2))
    story.append(
        pairs_table(
            [
                ("Overall attendance", _txt(record.get("attendance_percentage"), "%")),
                ("Class attendance", _txt(record.get("class_attendance_percentage"), "%")),
                ("Mid-term attendance", _txt(record.get("midterm_attendance_percentage"), "%")),
                ("Quiz attendance", _txt(record.get("quiz_attendance_percentage"), "%")),
                ("Final marks (recorded)", _txt(record.get("actual_marks"), "%")),
                ("Mid-term marks", _txt(record.get("midterm_marks"), "%")),
                ("Assignment average", _txt(record.get("assignment_marks_avg"), "%")),
                ("Quiz average", _txt(record.get("quiz_marks_avg"), "%")),
                ("Previous record", _txt(record.get("previous_gpa_pct"), "%")),
                ("Failed subjects", _txt(record.get("failed_subjects_count"))),
                ("Class participation", _txt(record.get("class_participation_score"), " / 10")),
                ("Discipline / uniform", _txt(record.get("discipline_score"), " / 10")),
                ("Weekly study hours", _txt(record.get("study_hours_per_week"))),
                ("Evaluation score", evaluation),
            ]
        )
    )

    # ---- prediction -------------------------------------------------------
    risk = str(result.get("dropout_risk", "-"))
    colour = risk_hex.get(risk, "#14213d")
    prediction = Table(
        [
            [
                Paragraph(f"{_txt(result.get('predicted_marks'))}%", big),
                Paragraph(escape(_txt(result.get("performance_category"))), big),
                Paragraph(f'<font color="{colour}">{escape(risk)}</font>', big),
            ],
            [
                Paragraph("Predicted final marks", big_label),
                Paragraph("Predicted performance", big_label),
                Paragraph("Predicted dropout risk", big_label),
            ],
        ],
        colWidths=[width / 3] * 3,
    )
    prediction.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), soft),
                ("BOX", (0, 0), (-1, -1), 0.5, line),
                ("LINEAFTER", (0, 0), (1, -1), 0.5, line),
                ("TOPPADDING", (0, 0), (-1, 0), 10),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
            ]
        )
    )
    story.append(Paragraph("Prediction", h2))
    story.append(prediction)

    probs = result.get("dropout_probabilities") or {}
    prob_text = "  |  ".join(f"{k} {float(probs.get(k, 0)) * 100:.0f}%" for k in ("Low", "Medium", "High")) if probs else ""
    story.append(Spacer(1, 0.2 * cm))
    story.append(
        Paragraph(
            escape(f"Recorded outcome on file: {_txt(record.get('actual_dropout'))} dropout risk."
                   + (f"  Model probabilities: {prob_text}." if prob_text else "")),
            small,
        )
    )

    # ---- why ---------------------------------------------------------------
    factors = result.get("contributing_factors") or []
    story.append(Paragraph("What is behind this result", h2))
    if factors:
        for f in factors:
            is_risk = f.get("type") == "risk"
            tag = '<font color="#c0392b"><b>Risk</b></font>' if is_risk else '<font color="#1f8a4c"><b>Strength</b></font>'
            story.append(Paragraph(f"{tag} &nbsp; {escape(str(f.get('text', '')))}", body))
            story.append(Spacer(1, 0.1 * cm))
    else:
        story.append(Paragraph("No strong factors detected: this student's profile is close to the college average.", body))

    causes = record.get("causes") or []
    if causes:
        story.append(Spacer(1, 0.15 * cm))
        main = record.get("main_cause")
        text = "Problems flagged: " + ", ".join(str(c) for c in causes) + "."
        if main:
            text += f" Main cause: {main}."
        story.append(Paragraph(escape(text), body))

    # ---- background -------------------------------------------------------
    story.append(Paragraph("Background", h2))
    story.append(
        pairs_table(
            [
                ("Parental education", _txt(record.get("parental_education"))),
                ("Family income", _txt(record.get("family_income_level"))),
                ("Internet at home", _txt(record.get("internet_access"))),
                ("Part-time job", _txt(record.get("part_time_job"))),
                ("Extra-curricular", _txt(record.get("extra_curricular_activity"))),
                ("Distance to college", _txt(record.get("distance_from_institution_km"), " km")),
            ]
        )
    )

    # ---- month-by-month history -------------------------------------------
    if trend and trend.get("labels"):
        rows = [["Month", "Attendance", "Test marks"]]
        for period, att, marks in list(zip(trend["labels"], trend["attendance"], trend["marks"]))[-12:]:
            rows.append([str(period), f"{att:.0f}%", f"{marks:.0f}%"])
        t = Table(rows, colWidths=[5.8 * cm] * 3, repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), navy),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, soft]),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.25, line),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(Paragraph("Month-by-month history", h2))
        story.append(t)

    story.append(Spacer(1, 0.6 * cm))
    story.append(
        Paragraph(
            "This report is a risk indicator from a machine-learning early-warning system, to support early "
            "help for the student. It is not a final judgment about the student.",
            small,
        )
    )

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(grey)
        canvas.drawString(1.8 * cm, 1.0 * cm, f"Student Insight  |  {_txt(record.get('student_name'))}  |  {_txt(record.get('roll_no'))}")
        canvas.drawRightString(A4[0] - 1.8 * cm, 1.0 * cm, f"Page {doc.page}")
        canvas.restoreState()

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.5 * cm, bottomMargin=1.8 * cm,
        title=f"Student report - {_txt(record.get('student_name'))}", author="Student Insight",
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
