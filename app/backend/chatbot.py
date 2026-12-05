"""
chatbot.py
----------
A fully offline assistant for the dashboard. It does four things, in this order:

  1. Student self-service: type a roll number to see your own status, or
     "complaint: ROLL-NO: message" to file a complaint.
  2. Live DATA questions answered from the same processed data and the same
     functions the dashboard uses (college_analytics), so the numbers always
     match the dashboard: "how many high risk students", "which program has
     the most dropouts", "attendance of FA", "Pre-Medical 2nd year result",
     "main causes of dropout" ...
  3. FAQ questions about the project (what R2 / F1 mean, how the models were
     chosen). Model scores in those answers are read from models/*_metrics.json,
     never hard-coded, so they stay correct after retraining.
  4. A helpful fallback.

It is NOT a general-purpose AI chatbot: no external API, no internet, no cost.
Matching is by whole words / phrases (so "this" or "which" no longer trigger the
greeting "hi").
"""

import json
import re
from pathlib import Path

import pandas as pd

import college_analytics as ca
import complaints as complaint_store

ROOT = Path(__file__).resolve().parents[2]
CLEAN_PATH = ROOT / "data" / "processed" / "student_data_clean.csv"
MODELS_DIR = ROOT / "models"
ROLL_RE = re.compile(r"\b([A-Za-z]{2})-([12])-(\d{4})\b")
COMPLAINT_PREFIXES = ("complaint", "complain", "shikayat", "shikayet")

OUT_OF_DATE = (
    "The student data on this computer is out of date (or missing), so I can't answer that yet. "
    "Run:  python scripts\\run_pipeline.py --force  and then restart the server."
)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", str(text).lower())).strip()


def _has(norm: str, phrase: str) -> bool:
    """Whole-word / whole-phrase match (so 'hi' does not match 'which')."""
    p = _normalize(phrase)
    return bool(p) and re.search(r"(?<!\w)" + re.escape(p) + r"(?!\w)", norm) is not None


def _any(norm: str, *phrases: str) -> bool:
    return any(_has(norm, p) for p in phrases)


_df_cache = {"mtime": None, "df": None}


def _load_df():
    """The processed student table, or None if missing / from an older pipeline
    run. Re-read automatically when the file changes."""
    try:
        if not CLEAN_PATH.exists():
            return None
        mtime = CLEAN_PATH.stat().st_mtime
        if _df_cache["mtime"] != mtime:
            df = pd.read_csv(CLEAN_PATH)
            _df_cache["df"] = df if ca.has_required_columns(df) else None
            _df_cache["mtime"] = mtime
        return _df_cache["df"]
    except (OSError, ValueError):
        return None


def sample_roll_no() -> str:
    """A REAL roll number from the data, so the examples shown to users
    actually work (roll numbers look like PM-1-0001: program, year, id)."""
    try:
        if CLEAN_PATH.exists():
            df = pd.read_csv(CLEAN_PATH, usecols=["roll_no"], nrows=1)
            return str(df["roll_no"].iloc[0])
    except (ValueError, OSError, KeyError, IndexError):
        pass
    return "PM-1-0001"


def _metrics(kind: str):
    try:
        return json.loads((MODELS_DIR / f"{kind}_metrics.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _best(kind: str, key: str):
    """(best model name, one of its scores) from models/<kind>_metrics.json."""
    m = _metrics(kind)
    if not m:
        return None, None
    return m.get("best_model"), (m.get("best_model_metrics") or {}).get(key)


def _student_help() -> str:
    return (
        f"Students: type your roll number (e.g. {sample_roll_no()}) to see your attendance, marks, discipline and "
        "dropout-risk status. To file a complaint type: complaint: ROLL-NO: your message\n"
        "Staff: ask about the data, e.g. \"how many high risk students\", \"which program has the most dropouts\", "
        "\"attendance of FA\", \"Pre-Medical 2nd year result\", \"main causes of dropout\"."
    )


# ---------------------------------------------------------------------------
# FAQ (model scores are read live, never hard-coded)
# ---------------------------------------------------------------------------

def _ans_r2():
    name, r2 = _best("performance", "R2")
    base = ("R\u00b2 (R-squared) shows how closely the performance model's predictions match actual marks, "
            "from 0 to 1 (closer to 1 is better).")
    if r2 is None:
        return base
    return f"{base} The best model here ({name}) scores R\u00b2 = {r2}, so it explains about {round(float(r2) * 100, 1)}% of the variation in final marks."


def _ans_f1():
    name, f1 = _best("dropout", "F1_macro")
    base = "F1-score balances precision and recall into one number for the dropout-risk model (0 to 1, higher is better)."
    if f1 is None:
        return base
    return f"{base} The best model here ({name}) scores macro F1 = {f1} ({round(float(f1) * 100, 1)}%) on unseen test data."


def _ans_mae():
    name, mae = _best("performance", "MAE")
    _, rmse = _best("performance", "RMSE")
    base = ("MAE (Mean Absolute Error) is the average size of the performance model's mistakes, in marks (lower is better). "
            "RMSE is similar but punishes big mistakes more.")
    if mae is None:
        return base
    extra = f" The best model here ({name}) has MAE = {mae}" + (f" and RMSE = {rmse}." if rmse is not None else ".")
    return base + extra


def _ans_accuracy():
    name, acc = _best("dropout", "Accuracy")
    base = "Accuracy is the share of students the dropout model puts in the right risk level (Low / Medium / High)."
    if acc is None:
        return base
    return f"{base} The best model here ({name}) reaches {round(float(acc) * 100, 1)}% on unseen test data."


def _ans_recall():
    _, rec = _best("dropout", "Recall_High_Risk")
    base = ("Recall on the High-risk class measures how many of the truly at-risk students the model actually catches. "
            "This project prioritises it, because missing an at-risk student costs more than a false alarm.")
    if rec is None:
        return base
    return f"{base} Current best model: {round(float(rec) * 100, 1)}% of High-risk students caught."


def _ans_algorithm():
    p, _ = _best("performance", "R2")
    d, _ = _best("dropout", "F1_macro")
    if p and d:
        return (f"Several algorithms were trained and compared on unseen test data. For predicting marks (regression) the best is "
                f"{p}; for dropout risk (classification) the best is {d}. See the Analytics page for the full comparison.")
    return "Several algorithms are trained and compared on unseen test data; the best one for each task is used. See the Analytics page."


def _ans_dataset():
    try:
        n = len(pd.read_csv(CLEAN_PATH, usecols=["student_id"])) if CLEAN_PATH.exists() else None
    except (OSError, ValueError):
        n = None
    size = f"{n:,} students" if n else "a few thousand students"
    return (f"This project currently runs on a realistic synthetic dataset of {size} (no real institutional data was available). "
            "A real, permitted dataset can be dropped in without code changes \u2014 see docs/PROJECT_DOCUMENTATION.md.")


FAQ = [
    {"keywords": ["r2", "r\u00b2", "r squared", "variance explained"], "answer": _ans_r2},
    {"keywords": ["f1", "f1-score", "f1 score", "macro f1"], "answer": _ans_f1},
    {"keywords": ["mae", "mean absolute error", "rmse", "root mean"], "answer": _ans_mae},
    {"keywords": ["accuracy"], "answer": _ans_accuracy},
    {"keywords": ["recall"], "answer": _ans_recall},
    {
        "keywords": ["precision"],
        "answer": "Precision measures: when the model says a student is 'High risk', how often is that actually true? High precision means fewer false alarms.",
    },
    {
        "keywords": ["low risk", "medium risk", "high risk", "dropout risk", "risk kya", "risk ka matlab"],
        "answer": (
            "Dropout risk has 3 levels: Low (likely fine), Medium (worth keeping an eye on) and High (the model recommends "
            "early support). It's an indicator to guide attention \u2014 not a guarantee that a student will or won't drop out."
        ),
    },
    {
        "keywords": ["cohort", "cohort overview"],
        "answer": (
            "'Cohort' means the whole group of students analysed together. The Dashboard summarises that group: average marks, "
            "attendance, and how many students fall into each risk / performance category."
        ),
    },
    {
        "keywords": ["dashboard", "overview page"],
        "answer": (
            "The Dashboard gives a bird's-eye view of the whole college: average marks, attendance, how many students are high "
            "dropout risk, each program split by 1st and 2nd year, and who needs attention first."
        ),
    },
    {
        "keywords": ["analytics", "model comparison", "compare model", "which model", "best algorithm"],
        "answer": (
            "The Analytics page compares the machine-learning algorithms for each task and shows why the winner (highest R\u00b2 or "
            "F1) was chosen instead of picking one by guess."
        ),
    },
    {
        "keywords": ["student record", "student list", "click row", "student detail"],
        "answer": (
            "Student Records lists students in ID order. Click any row to open that student's full page \u2014 record, causes, "
            "and a live prediction for marks and dropout risk."
        ),
    },
    {
        "keywords": ["new prediction", "predict form", "how to predict"],
        "answer": (
            "Open 'New Prediction', fill in a student's roll no, name, program, attendance, marks and background details, then "
            "click 'Run Prediction'. You get the estimated final marks, dropout risk and the factors behind them."
        ),
    },
    {
        "keywords": ["compare", "compare student", "compare two", "side by side"],
        "answer": (
            "Use 'Compare Students' (sidebar > Predict): search two students by name, pick the right ones from the suggestions, "
            "and see their predicted marks and dropout risk side by side."
        ),
    },
    {
        "keywords": ["contributing factor", "why high risk", "why prediction", "explain prediction"],
        "answer": (
            "'Contributing factors' compare a student's numbers (attendance, discipline, failed subjects, etc.) with typical values "
            "in the data and show what pulls the prediction up or down."
        ),
    },
    {
        "keywords": ["algorithm", "machine learning model", "which algorithms used", "kaunse algorithm"],
        "answer": _ans_algorithm,
    },
    {
        "keywords": ["dataset", "data used", "real data", "synthetic"],
        "answer": _ans_dataset,
    },
    {
        "keywords": ["run pipeline", "retrain", "regenerate", "how to run"],
        "answer": (
            "To regenerate the data and retrain the models: python scripts\\run_pipeline.py --force  (from the project folder). "
            "To open the dashboard afterwards, double-click start.bat."
        ),
    },
    {
        "keywords": ["server not", "connection refused", "site can't be reached", "localhost not working"],
        "answer": (
            "If the dashboard won't load, the server isn't running. Double-click start.bat in the project folder (or run "
            "venv\\Scripts\\activate then python app\\backend\\app.py) and keep that window open, then visit http://127.0.0.1:5000."
        ),
    },
    {
        "keywords": ["who made", "who built", "project by", "author", "haseen"],
        "answer": "This project was built by Haseen Ullah (222793), BS Computer Science, Govt. Post Graduate College Landikotal, University of Peshawar.",
    },
    {
        "keywords": ["limitation", "does not do", "can't do", "final decision"],
        "answer": (
            "This system gives risk indicators to support early intervention. It does not make final decisions about any student, "
            "does not replace teachers or counsellors, and gives no medical or psychological diagnoses."
        ),
    },
    {
        "keywords": ["college overview", "whole college", "entire college", "overall result", "college result", "poore college"],
        "answer": (
            "'College Overview' shows the percentage-wise result of the entire college, overall attendance, and the dropout chance "
            "for the whole college and for each program. (Ask me e.g. \"college result\" or \"overall attendance\" for the live numbers.)"
        ),
    },
    {
        "keywords": ["watchlist", "dropout list", "list of students", "justifiable", "disobedient"],
        "answer": (
            "'Dropout Watchlist' lists High-risk students with their justifiable causes: Absent (class attendance < 60%), "
            "Disobedient (discipline < 4/10), Fail in Mid-term (mid-term marks < 50%) and Absent in Mid-term (mid-term attendance "
            "< 60%). Filter by program or cause and click a name for that student's details."
        ),
    },
    {
        "keywords": ["find student", "search student", "roll no", "roll number", "father name", "search by name"],
        "answer": (
            "Use 'Find Student' (sidebar > Quick search). Choose what to search by (all fields, roll no, student name, father "
            "name or father's mobile), type it and press Search; click a result for the full record."
        ),
    },
    {
        "keywords": ["notification", "notify", "alert", "message parent", "inform parent", "sms", "whatsapp"],
        "answer": (
            "'Notifications' lists students flagged High dropout risk or Poor performance with a ready-written message. Type the "
            "father's email address on a student's card and click Send email: the message is sent automatically from the server "
            "(it needs the college email account set up in data/smtp.json)."
        ),
    },
    {
        "keywords": ["automatic report", "report submission", "send report", "reports"],
        "answer": (
            "'Automatic Reports' builds the evaluation reports for administration, teaching staff, students and parents, saves "
            "them in reports/outbox, and e-mails administration/staff when e-mail is set up (data/smtp.json)."
        ),
    },
]

FALLBACK_ANSWER = (
    "I'm not sure about that one. I can answer questions about the data (e.g. \"how many high risk students\", "
    "\"which program has the most dropouts\", \"attendance of FA\", \"Pre-Medical 2nd year result\", \"main causes of dropout\"), "
    "about the project (\"what is R\u00b2\", \"what does high risk mean\"), and students can type their roll number "
    f"(like {sample_roll_no()}) to see their status."
)

GREETINGS = {"hi", "hello", "hey", "salam", "assalam", "aoa", "assalamualaikum", "asalam", "slam"}
GREETING_ANSWER = (
    "Hi! Ask me about the data (e.g. \"how many high risk students\"), the project (e.g. \"what is R\u00b2\"), "
    f"or type a roll number like {sample_roll_no()} to see a student's status."
)


# ---------------------------------------------------------------------------
# Live data questions
# ---------------------------------------------------------------------------

PROGRAM_ALIASES = {
    "Computer Science": ["computer science", "ics", "cs", "computer"],
    "Pre-Medical": ["pre medical", "premedical", "medical"],
    "Pre-Engineering": ["pre engineering", "preengineering", "engineering"],
    "FA": ["fa", "f a", "arts"],
}
MODEL_WORDS = ("model", "models", "algorithm", "algorithms", "regression", "classifier")
DEFINITIONAL = ("mean", "meaning", "matlab", "define", "definition", "what is", "what does", "kya hai", "kya hota", "explain")


def _find_program(norm: str):
    for canonical, aliases in PROGRAM_ALIASES.items():
        if _any(norm, _normalize(canonical), *aliases):
            return canonical
    return None


def _find_year(norm: str):
    if _any(norm, "1st year", "first year", "1st", "year 1", "pehla saal", "pehle saal"):
        return "1st Year"
    if _any(norm, "2nd year", "second year", "2nd", "year 2", "doosra saal", "dusra saal"):
        return "2nd Year"
    return None


def _group_line(label: str, s: dict) -> str:
    return (
        f"{label}: {s['total_students']} students | pass {s['pass_pct']}% | avg marks {s['avg_marks']}% | "
        f"attendance {s['avg_attendance']}% | high risk {s['high_risk_count']} ({s['high_risk_pct']}%)"
    )


def _cause_text(s: dict) -> str:
    parts = [
        f"{c} {s['cause_counts'][c]}"
        for c in sorted(ca.CAUSE_GROUPS, key=lambda c: -s["cause_counts"][c])
        if s["cause_counts"][c]
    ]
    return ", ".join(parts)


def _program_answer(df, program, year, focus=None):
    g = df[df["program"] == program]
    label = program
    if year:
        g = g[g["class_year"] == year]
        label = f"{program}, {year}"
    if g.empty:
        return f"I couldn't find any students for {label}."
    s = ca._group_summary(g)
    rc = s["risk_counts"]
    lines = []
    if focus == "att":
        lines.append(
            f"{label} attendance: {s['avg_attendance']}% (class {s['avg_class_attendance']}%, mid-term "
            f"{s['avg_midterm_attendance']}%, quiz {s['avg_quiz_attendance']}%). "
            f"{s['below_75_attendance_pct']}% of students are below the 75% requirement."
        )
    lines += [_group_line(label, s), f"Dropout risk: Low {rc.get('Low', 0)}, Medium {rc.get('Medium', 0)}, High {rc.get('High', 0)}."]
    if not year:
        for y in ca._year_rows(g):
            lines.append(
                f"  {y['class_year']}: {y['students']} students, pass {y['pass_pct']}%, attendance {y['avg_attendance']}%, "
                f"high risk {y['high_risk_count']} ({y['high_risk_pct']}%)"
            )
    if s["high_risk_count"]:
        lines.append("Main causes among high-risk students: " + _cause_text(s) + ".")
    lines.append("Open the Dropout Watchlist or click the class on the Dashboard to see the student names.")
    return "\n".join(lines)


def _year_answer(df, year):
    g = df[df["class_year"] == year]
    if g.empty:
        return f"I couldn't find any {year} students."
    lines = [_group_line(year + " (whole college)", ca._group_summary(g))]
    for prog, gp in g.groupby("program"):
        lines.append("  " + _group_line(prog, ca._group_summary(gp)))
    return "\n".join(lines)


def _rank_answer(df, metric, low):
    rows = [(prog, ca._group_summary(g)) for prog, g in df.groupby("program")]
    if metric == "risk":
        key, show = (lambda r: r[1]["high_risk_pct"]), (lambda s: f"{s['high_risk_count']} high risk ({s['high_risk_pct']}%)")
        head = "Lowest dropout risk" if low else "Highest dropout risk"
    elif metric == "att":
        key, show = (lambda r: r[1]["avg_attendance"]), (lambda s: f"{s['avg_attendance']}% attendance")
        head = "Lowest attendance" if low else "Highest attendance"
    else:
        key, show = (lambda r: r[1]["pass_pct"]), (lambda s: f"{s['pass_pct']}% pass, avg marks {s['avg_marks']}%")
        head = "Weakest result" if low else "Best result"
    rows.sort(key=key, reverse=not low)
    lines = [f"{head}: {rows[0][0]} \u2014 {show(rows[0][1])}.", "Ranking:"]
    for i, (prog, s) in enumerate(rows, 1):
        lines.append(f"  {i}. {prog}: {show(s)}")
    return "\n".join(lines)


def _risk_answer(df):
    o = ca._group_summary(df)
    rc, rp = o["risk_counts"], o["risk_pct"]
    lines = [
        f"College-wide ({o['total_students']} students): High risk {rc.get('High', 0)} ({rp.get('High', 0)}%), "
        f"Medium {rc.get('Medium', 0)} ({rp.get('Medium', 0)}%), Low {rc.get('Low', 0)} ({rp.get('Low', 0)}%).",
        "High risk by program:",
    ]
    progs = sorted(((p, ca._group_summary(g)) for p, g in df.groupby("program")), key=lambda r: -r[1]["high_risk_pct"])
    for prog, s in progs:
        lines.append(f"  {prog}: {s['high_risk_count']} of {s['total_students']} ({s['high_risk_pct']}%)")
    lines.append("See the Dropout Watchlist for the students and their causes.")
    return "\n".join(lines)


def _cause_answer(df):
    o = ca._group_summary(df)
    hr = o["high_risk_count"]
    if not hr:
        return "There are no high-risk students right now."
    return (
        f"Main cause of risk among the {hr} high-risk students (each counted once): {_cause_text(o)}.\n"
        "Absent = class attendance below 60%; Disobedient = discipline below 4/10; Fail in Mid-term = mid-term marks below 50%; "
        "Absent in Mid-term = mid-term attendance below 60%. The Dropout Watchlist lists the students for each cause."
    )


def _attendance_answer(df):
    o = ca._group_summary(df)
    lines = [
        f"Overall attendance: {o['avg_attendance']}% (class {o['avg_class_attendance']}%, mid-term {o['avg_midterm_attendance']}%, "
        f"quiz {o['avg_quiz_attendance']}%). {o['below_75_attendance_pct']}% of students are below the 75% requirement.",
        "By program:",
    ]
    for prog, g in df.groupby("program"):
        s = ca._group_summary(g)
        lines.append(f"  {prog}: {s['avg_attendance']}% ({s['below_75_attendance_pct']}% below 75%)")
    return "\n".join(lines)


def _result_answer(df):
    o = ca._group_summary(df)
    cp = o["category_pct"]
    lines = [
        f"College result: pass rate {o['pass_pct']}% (marks of {ca.PASS_MARK}% or more), average marks {o['avg_marks']}%.",
        "Performance: " + ", ".join(f"{k} {cp.get(k, 0)}%" for k in ca.CATEGORIES) + ".",
        "By program:",
    ]
    for prog, g in df.groupby("program"):
        s = ca._group_summary(g)
        lines.append(f"  {prog}: pass {s['pass_pct']}%, avg marks {s['avg_marks']}%")
    return "\n".join(lines)


def _count_answer(df):
    lines = [f"Total students: {len(df)}.", "By program: " + ", ".join(f"{p} {len(g)}" for p, g in df.groupby("program")) + "."]
    lines.append("By class: " + ", ".join(f"{y} {len(g)}" for y, g in df.groupby("class_year")) + ".")
    return "\n".join(lines)


def _data_answer(norm: str):
    """Returns an answer built from live data, or None if this isn't a data question."""
    if _any(norm, *MODEL_WORDS):
        return None  # questions about the ML models go to the FAQ

    definitional = _any(norm, *DEFINITIONAL)
    asks_count = _any(norm, "how many", "kitne", "kitnay", "total", "number of", "count", "tadad")
    asks_risk = _any(norm, "dropout", "dropouts", "drop out", "high risk", "at risk", "risk", "khatre")
    asks_att = _any(norm, "attendance", "haazri", "hazri")
    asks_result = _any(norm, "result", "results", "pass", "passing", "fail", "failed", "marks", "percentage", "natija")
    asks_cause = _any(norm, "cause", "causes", "reason", "reasons", "why", "wajah", "wajuhat")
    asks_rank = _any(norm, "which", "konsa", "konsi", "kaun", "kaunsa", "kaunsi", "best", "worst", "highest", "lowest",
                     "most", "least", "top", "zyada", "kam")
    asks_students = _any(norm, "student", "students", "talba", "bache", "bachay")
    mentions_program_word = _any(norm, "program", "programs", "group", "groups")
    asks_metric = asks_risk or asks_att or asks_result
    program = _find_program(norm)
    year = _find_year(norm)

    kind = None
    if program and not definitional:
        kind = "program"
    elif year and not program and not definitional and (asks_metric or asks_count or asks_students):
        kind = "year"
    elif asks_rank and mentions_program_word and (asks_metric or _any(norm, "best", "worst", "top")):
        kind = "rank"
    elif asks_cause and asks_risk:
        kind = "cause"
    elif asks_risk and not definitional:
        kind = "risk"
    elif asks_att and not definitional:
        kind = "attendance"
    elif asks_result and not definitional:
        kind = "result"
    elif asks_count and asks_students:
        kind = "count"
    if kind is None:
        return None

    df = _load_df()
    if df is None:
        return OUT_OF_DATE

    if kind == "program":
        focus = "att" if (asks_att and not asks_risk and not asks_result) else None
        return _program_answer(df, program, year, focus)
    if kind == "year":
        return _year_answer(df, year)
    if kind == "rank":
        low = _any(norm, "lowest", "least", "worst", "kam", "kamzor", "poor")
        metric = "risk" if asks_risk else ("att" if asks_att else "result")
        return _rank_answer(df, metric, low)
    if kind == "cause":
        return _cause_answer(df)
    if kind == "risk":
        return _risk_answer(df)
    if kind == "attendance":
        return _attendance_answer(df)
    if kind == "result":
        return _result_answer(df)
    return _count_answer(df)


# ---------------------------------------------------------------------------
# Student self-service (roll number lookup + complaints)
# ---------------------------------------------------------------------------

def _load_student_row(roll_no: str):
    """Load student data safely with error handling."""
    try:
        if not CLEAN_PATH.exists():
            return None

        df = pd.read_csv(CLEAN_PATH)

        required_cols = ["roll_no", "student_name", "father_name"]
        if not all(col in df.columns for col in required_cols):
            return None

        match = df[df["roll_no"].astype(str).str.upper() == roll_no.upper()]
        return None if match.empty else match.iloc[0]
    except Exception as e:
        print(f"Error loading student row: {e}")
        return None


def _student_status(roll_no: str) -> str:
    """Get student status with safe data access."""
    r = _load_student_row(roll_no)
    if r is None:
        return f"I couldn't find roll number {roll_no.upper()}. Please check it and try again (format like {sample_roll_no()})."

    try:
        student_name = r.get("student_name", "Student")
        father_name = r.get("father_name", "Unknown")
        roll = r.get("roll_no", roll_no)
        program = r.get("program", "Unknown")
        class_year = r.get("class_year", "Unknown")

        att = float(r.get("attendance_percentage", 0)) if "attendance_percentage" in r else 0
        att_status = "meets the 75% requirement" if att >= 75 else "is BELOW the 75% requirement"

        disc = float(r.get("discipline_score", 5)) if "discipline_score" in r else 5

        causes_str = str(r.get("primary_cause", ""))
        causes = [c.strip() for c in causes_str.split(";") if c.strip() and c.strip() != "No concerns flagged"]

        class_att = r.get("class_attendance_percentage", att)
        midterm_att = r.get("midterm_attendance_percentage", att)
        quiz_att = r.get("quiz_attendance_percentage", att)

        midterm_marks = r.get("midterm_marks", "N/A")
        final_marks = r.get("final_marks", "N/A")
        dropout_risk = r.get("dropout_risk", "Unknown")

        lines = [
            f"{student_name} (S/O {father_name}) \u2014 {roll}, {program}, {class_year}",
            f"Attendance: {att}% \u2014 {att_status}. (Class {class_att}%, mid-term {midterm_att}%, quiz {quiz_att}%)",
            f"Discipline/uniform: {disc}/10 \u2014 {'good' if disc >= 6 else 'needs improvement' if disc >= 4 else 'LOW, please improve'}.",
            f"Mid-term marks: {midterm_marks}% | Final marks (record): {final_marks}%",
            f"Dropout risk: {dropout_risk}.",
            "Areas to improve: " + (", ".join(causes) if causes else "none flagged \u2014 keep it up!"),
            "To raise a complaint about this record, type: complaint: " + str(roll) + ": your message",
        ]
        return "\n".join(lines)
    except Exception as e:
        print(f"Error generating student status: {e}")
        return f"I found {roll_no.upper()} in the system, but encountered an error retrieving their details. Please try again."


def _handle_complaint(message: str) -> str:
    """Handle complaint filing with improved error handling."""
    try:
        m = ROLL_RE.search(message)
        if not m:
            return (
                "To file a complaint I need your roll number. Please type: "
                f"complaint: ROLL-NO: your message  (e.g. complaint: {sample_roll_no()}: my attendance is recorded wrongly)"
            )

        roll_no = m.group(0).upper()
        r = _load_student_row(roll_no)
        if r is None:
            return f"I couldn't find roll number {roll_no}. Please check it and try again (for example {sample_roll_no()})."

        text = (message[:m.start()] + message[m.end():])
        text = re.sub(r"^\s*(complaint|complain|shikayat|shikayet)\s*[:\-]?\s*", "", text, flags=re.IGNORECASE)
        text = text.strip(" :-\n\t")

        if len(text) < 10:
            return "Your complaint message is too short. Please describe the problem in a sentence or two."

        student_name = str(r.get("student_name", "Student"))

        try:
            cid = complaint_store.add_complaint(roll_no, student_name, text)
            return (
                f"Thank you, {student_name}. Your complaint has been recorded (reference #{cid}) and "
                "will be reviewed by the college administration."
            )
        except Exception as e:
            print(f"Error storing complaint: {e}")
            return f"Your complaint was received but couldn't be stored. Please contact administration directly with roll number {roll_no}."

    except Exception as e:
        print(f"Error handling complaint: {e}")
        return "An error occurred while processing your complaint. Please try again or contact administration."


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def get_answer(user_message: str) -> str:
    try:
        if not user_message or not isinstance(user_message, str):
            return FALLBACK_ANSWER

        stripped = user_message.strip()
        if not stripped:
            return FALLBACK_ANSWER
        lowered = stripped.lower()

        # 1. Student self-service
        if lowered.startswith(COMPLAINT_PREFIXES):
            return _handle_complaint(stripped)
        roll = ROLL_RE.search(stripped)
        if roll:
            return _student_status(roll.group(0))
        if lowered in ("student help", "my status", "mera status", "help", "help me"):
            return _student_help()

        norm = _normalize(stripped)
        tokens = norm.split()

        # Greeting: only when the message is short AND contains a greeting word
        if len(tokens) <= 3 and GREETINGS.intersection(tokens):
            return GREETING_ANSWER

        # 2. Live data questions
        data = _data_answer(norm)
        if data:
            return data

        # 3. FAQ (whole-word matching; longer phrases score higher)
        best_entry, best_score = None, 0
        for entry in FAQ:
            score = 0
            for kw in entry["keywords"]:
                k = _normalize(kw)
                if k and _has(norm, k):
                    score += len(k.split())
            if score > best_score:
                best_entry, best_score = entry, score
        if best_entry:
            ans = best_entry["answer"]
            return ans() if callable(ans) else ans

        return FALLBACK_ANSWER

    except Exception as e:
        print(f"Error in get_answer: {e}")
        return (
            "I encountered an error while processing your question. "
            "Please try again or contact administration. "
            "You can also ask about the dashboard, models, or file a complaint."
        )
