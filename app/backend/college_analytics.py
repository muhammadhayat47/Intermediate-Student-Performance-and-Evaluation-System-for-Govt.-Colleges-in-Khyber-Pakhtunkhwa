"""
college_analytics.py
--------------------
College-wide and program-wise summaries used by the "College Overview",
"Dropout Watchlist" and "Find Student" pages.

Covers the supervisor's requirements:
  * percentage-wise result of the entire college
  * overall attendance percentage
  * chance of dropout - whole college and program-wise
  * justifiable causes (Absent / Disobedient / Fail in Mid-term /
    Absent in Mid-term) and the list of students behind each cause
"""

import pandas as pd

CAUSES = ["Absent", "Disobedient", "Fail in Mid-term", "Absent in Mid-term"]
OTHER_CAUSE = "Other factors"
# Used wherever causes are counted or filtered: every high-risk student falls
# into exactly ONE of these (see main_cause_for), so the counts add up.
CAUSE_GROUPS = CAUSES + [OTHER_CAUSE]

# (cause, column, threshold) - same thresholds as the flags in preprocess.py.
# A student is flagged for a cause when the value is BELOW the threshold.
CAUSE_RULES = [
    ("Absent", "class_attendance_percentage", 60),
    ("Disobedient", "discipline_score", 4),
    ("Fail in Mid-term", "midterm_marks", 50),
    ("Absent in Mid-term", "midterm_attendance_percentage", 60),
]
CATEGORIES = ["Poor", "Average", "Good", "Excellent"]
RISK_LEVELS = ["Low", "Medium", "High"]
PASS_MARK = 50  # same boundary the project uses for the "Poor" category

REQUIRED_COLUMNS = [
    "student_id", "student_name", "father_name", "roll_no", "program", "class_year",
    "attendance_percentage", "class_attendance_percentage", "midterm_attendance_percentage",
    "quiz_attendance_percentage", "discipline_score", "midterm_marks", "final_marks",
    "dropout_risk", "performance_category", "primary_cause",
]


def has_required_columns(df: pd.DataFrame) -> bool:
    """False when the processed CSV is from an older pipeline run (before the
    roll no / discipline / cause columns existed) and needs regenerating."""
    return all(c in df.columns for c in REQUIRED_COLUMNS)


def split_causes(value) -> list:
    """'Absent; Fail in Mid-term' -> ['Absent', 'Fail in Mid-term'];
    'No concerns flagged' / missing -> []."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    value = str(value).strip()
    if not value or value == "No concerns flagged":
        return []
    return [c.strip() for c in value.split(";") if c.strip()]


def main_cause_for(row) -> str:
    """The ONE cause that best explains why a student is at risk: the flagged
    cause where the student falls furthest below its threshold (as a share of
    the threshold). Students with no flagged cause get 'Other factors'."""
    best, best_gap = OTHER_CAUSE, 0.0
    for name, col, threshold in CAUSE_RULES:
        gap = (threshold - float(row[col])) / threshold
        if gap > best_gap:
            best, best_gap = name, gap
    return best


def _pct(part, whole) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


def _group_summary(g: pd.DataFrame) -> dict:
    """Summary numbers for any group of students (whole college or one program)."""
    n = len(g)
    risk_counts = g["dropout_risk"].value_counts().reindex(RISK_LEVELS).fillna(0).astype(int)
    cat_counts = g["performance_category"].value_counts().reindex(CATEGORIES).fillna(0).astype(int)
    passed = int((g["final_marks"] >= PASS_MARK).sum())

    high = g[g["dropout_risk"] == "High"]
    # Each high-risk student is counted once, under their main cause.
    main = pd.Series([main_cause_for(r) for _, r in high.iterrows()], dtype=object)
    cause_counts = {c: int((main == c).sum()) for c in CAUSE_GROUPS}

    summary = {
        "total_students": n,
        "avg_marks": round(float(g["final_marks"].mean()), 1) if n else 0.0,
        "pass_count": passed,
        "pass_pct": _pct(passed, n),
        "fail_pct": _pct(n - passed, n),
        "avg_attendance": round(float(g["attendance_percentage"].mean()), 1) if n else 0.0,
        "avg_class_attendance": round(float(g["class_attendance_percentage"].mean()), 1) if n else 0.0,
        "avg_midterm_attendance": round(float(g["midterm_attendance_percentage"].mean()), 1) if n else 0.0,
        "avg_quiz_attendance": round(float(g["quiz_attendance_percentage"].mean()), 1) if n else 0.0,
        "avg_discipline": round(float(g["discipline_score"].mean()), 1) if n else 0.0,
        "below_75_attendance_pct": _pct(int((g["attendance_percentage"] < 75).sum()), n),
        "category_counts": cat_counts.to_dict(),
        "category_pct": {k: _pct(int(v), n) for k, v in cat_counts.items()},
        "risk_counts": risk_counts.to_dict(),
        "risk_pct": {k: _pct(int(v), n) for k, v in risk_counts.items()},
        "high_risk_count": int(risk_counts.get("High", 0)),
        "high_risk_pct": _pct(int(risk_counts.get("High", 0)), n),
        "cause_counts": cause_counts,
        "cause_pct_of_high_risk": {c: _pct(v, len(high)) for c, v in cause_counts.items()},
    }
    return summary


def _year_rows(g: pd.DataFrame) -> list:
    """1st Year and 2nd Year shown separately for one group (e.g. a program)."""
    rows = []
    for year, gy in g.groupby("class_year"):
        s = _group_summary(gy)
        rows.append(
            {
                "class_year": year,
                "students": s["total_students"],
                "avg_marks": s["avg_marks"],
                "avg_attendance": s["avg_attendance"],
                "pass_pct": s["pass_pct"],
                "high_risk_count": s["high_risk_count"],
                "high_risk_pct": s["high_risk_pct"],
            }
        )
    return rows


def college_summary(df: pd.DataFrame, model_preds: pd.DataFrame = None) -> dict:
    """Whole-college summary plus one summary per program.

    If `model_preds` (output of Predictor.predict_frame) is supplied, the
    model's own predicted dropout chance is added alongside the recorded
    risk labels, for the college and for each program."""
    overall = _group_summary(df)

    programs = []
    for prog, g in df.groupby("program"):
        s = _group_summary(g)
        s["program"] = prog
        s["years"] = _year_rows(g)
        if model_preds is not None:
            mp = model_preds.loc[g.index]
            s["predicted_avg_marks"] = round(float(mp["predicted_marks"].mean()), 1)
            s["predicted_dropout_chance_pct"] = round(float(mp["high_risk_prob"].mean()) * 100, 1)
        programs.append(s)
    programs.sort(key=lambda s: s["high_risk_pct"], reverse=True)

    if model_preds is not None:
        overall["predicted_avg_marks"] = round(float(model_preds["predicted_marks"].mean()), 1)
        overall["predicted_dropout_chance_pct"] = round(float(model_preds["high_risk_prob"].mean()) * 100, 1)
        overall["predicted_pass_pct"] = _pct(int((model_preds["predicted_marks"] >= PASS_MARK).sum()), len(model_preds))

    return {"overall": overall, "programs": programs}


def watchlist(df: pd.DataFrame, program: str = "", cause: str = "", limit: int = 300) -> dict:
    """High dropout-risk students, optionally filtered by program and/or
    justifiable cause. Sorted worst attendance first."""
    g = df[df["dropout_risk"] == "High"].copy()
    if program:
        g = g[g["program"] == program]
    g["cause_list"] = g["primary_cause"].map(split_causes)
    g["main_cause"] = [main_cause_for(r) for _, r in g.iterrows()]
    if cause:
        g = g[g["main_cause"] == cause]
    g = g.sort_values(["attendance_percentage", "final_marks"])

    total = len(g)
    rows = []
    for _, r in g.head(limit).iterrows():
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
                "midterm_marks": r["midterm_marks"],
                "discipline": r.get("discipline_score"),
                "final_marks": r["final_marks"],
                "causes": r["cause_list"],
                "main_cause": r["main_cause"],
                "other_causes": [c for c in r["cause_list"] if c != r["main_cause"]],
            }
        )
    return {"total": total, "shown": len(rows), "rows": rows}


# What the "Search by" dropdown on the search page offers.
SEARCH_FIELDS = {
    "roll_no": "Roll No",
    "father_name": "Father Name",
}


def search_students(df: pd.DataFrame, query: str, limit: int = 25, field: str = "roll_no") -> pd.DataFrame:
    """Find students by Roll No or Father Name (see SEARCH_FIELDS).

    Both are unique per student, so an exact match (ignoring capital letters
    and extra spaces) returns exactly one student. Only when there is no exact
    match does it fall back to "contains", so a half-typed roll number or
    father name still shows its closest matches."""
    q = " ".join((query or "").lower().split())
    if not q:
        return df.iloc[0:0]
    if field not in SEARCH_FIELDS or field not in df.columns:
        field = "roll_no"

    values = df[field].astype(str).str.lower().str.split().str.join(" ")
    exact = df[values == q]
    if len(exact):
        return exact.sort_values("student_id").head(limit)
    return df[values.str.contains(q, regex=False, na=False)].sort_values("student_id").head(limit)


# ---------------------------------------------------------------------------
# Performance evaluation (college / program / student)
# Criteria from the supervisor's notes: attendance, high marks, discipline/uniform
# ---------------------------------------------------------------------------

EVAL_WEIGHTS = {"attendance": 0.40, "marks": 0.40, "discipline": 0.20}
GRADE_CLASS = {
    "Needs Improvement": "poor",
    "Satisfactory": "average",
    "Good": "good",
    "Outstanding": "excellent",
}


def eval_score_value(attendance_pct, final_marks, discipline_score_out_of_10) -> float:
    """Composite 0-100 score: 40% attendance, 40% marks, 20% discipline/uniform."""
    return round(
        EVAL_WEIGHTS["attendance"] * float(attendance_pct)
        + EVAL_WEIGHTS["marks"] * float(final_marks)
        + EVAL_WEIGHTS["discipline"] * float(discipline_score_out_of_10) * 10,
        1,
    )


def eval_grade(score: float) -> str:
    if score >= 80:
        return "Outstanding"
    if score >= 65:
        return "Good"
    if score >= 50:
        return "Satisfactory"
    return "Needs Improvement"


def add_evaluation(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["eval_score"] = (
        EVAL_WEIGHTS["attendance"] * d["attendance_percentage"]
        + EVAL_WEIGHTS["marks"] * d["final_marks"]
        + EVAL_WEIGHTS["discipline"] * d["discipline_score"] * 10
    ).round(1)
    d["eval_grade"] = d["eval_score"].map(eval_grade)
    return d


def _eval_group(g: pd.DataFrame) -> dict:
    n = len(g)
    avg = round(float(g["eval_score"].mean()), 1) if n else 0.0
    grade = eval_grade(avg)
    counts = g["eval_grade"].value_counts().reindex(list(GRADE_CLASS)).fillna(0).astype(int)
    return {
        "students": n,
        "avg_score": avg,
        "grade": grade,
        "grade_class": GRADE_CLASS[grade],
        "avg_attendance": round(float(g["attendance_percentage"].mean()), 1) if n else 0.0,
        "avg_marks": round(float(g["final_marks"].mean()), 1) if n else 0.0,
        "avg_discipline_pct": round(float(g["discipline_score"].mean()) * 10, 1) if n else 0.0,
        "grade_counts": counts.to_dict(),
        "grade_pct": {k: _pct(int(v), n) for k, v in counts.items()},
    }


def _eval_rows(g: pd.DataFrame) -> list:
    return [
        {
            "student_id": int(r["student_id"]),
            "roll_no": r["roll_no"],
            "student_name": r["student_name"],
            "father_name": r["father_name"],
            "program": r["program"],
            "attendance": r["attendance_percentage"],
            "marks": r["final_marks"],
            "discipline": r["discipline_score"],
            "score": r["eval_score"],
            "grade": r["eval_grade"],
            "grade_class": GRADE_CLASS[r["eval_grade"]],
        }
        for _, r in g.iterrows()
    ]


def evaluation_summary(df: pd.DataFrame, n_extremes: int = 10) -> dict:
    d = add_evaluation(df)
    programs = []
    for prog, g in d.groupby("program"):
        s = _eval_group(g)
        s["program"] = prog
        programs.append(s)
    programs.sort(key=lambda s: s["avg_score"], reverse=True)
    return {
        "overall": _eval_group(d),
        "programs": programs,
        "top": _eval_rows(d.nlargest(n_extremes, "eval_score")),
        "bottom": _eval_rows(d.nsmallest(n_extremes, "eval_score")),
        "weights": EVAL_WEIGHTS,
    }


def program_overview(df: pd.DataFrame, program: str, preds: pd.DataFrame = None):
    """Everything about ONE program/department for its own page: headline
    numbers, evaluation score and rank, risk levels, causes (each student
    counted once, under their main cause), 1st vs 2nd year, the students who
    need attention first, and the top performers. Returns None if the program
    has no students."""
    g = df[df["program"] == program]
    if g.empty:
        return None

    d_all = add_evaluation(df)
    means = d_all.groupby("program")["eval_score"].mean().sort_values(ascending=False)
    rank = list(means.index).index(program) + 1
    d = d_all[d_all["program"] == program]

    years = []
    for year, gy in g.groupby("class_year"):
        s = _group_summary(gy)
        years.append(
            {
                "class_year": year,
                "students": s["total_students"],
                "avg_marks": s["avg_marks"],
                "avg_attendance": s["avg_attendance"],
                "pass_pct": s["pass_pct"],
                "high_risk_count": s["high_risk_count"],
                "high_risk_pct": s["high_risk_pct"],
            }
        )

    data = {
        "program": program,
        "summary": _group_summary(g),
        "eval": _eval_group(d),
        "rank": rank,
        "n_programs": len(means),
        "years": years,
        "watch": watchlist(df, program=program, limit=10),
        "top": _eval_rows(d.nlargest(5, "eval_score")),
    }
    if preds is not None:
        data["predicted_dropout_chance_pct"] = round(float(preds["high_risk_prob"].mean()) * 100, 1)
        data["predicted_avg_marks"] = round(float(preds["predicted_marks"].mean()), 1)
    return data
