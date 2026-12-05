"""
generate_dataset.py
--------------------
Generates a realistic, synthetic student-academic dataset for an
"Automatic Intermediate Students Performance Evaluation System" style
project (Govt. Post Graduate College, Landikotal, Khyber Pakhtunkhwa),
and derives two prediction targets:

    1. final_marks   -> continuous target for the PERFORMANCE model
    2. dropout_risk   -> 3-class target (Low / Medium / High) for the
                          DROPOUT model

Columns follow the project's own requirements notes: personal info
(roll no, name, father name, address, contact, DOB, class/program),
subject-level marks (assignment / quiz / mid-term), an attendance
breakdown (class / mid-term / quiz attendance), and a discipline/uniform
score, alongside the demographic/background features already used for
prediction.

NOTE FOR THE USER:
If you have a real, permitted dataset (e.g. an anonymized institutional
export), place it as data/raw/student_data.csv with a header row that
matches (or is mapped to) the columns produced below, and the rest of the
pipeline works unchanged. This script exists so the project is fully
runnable end to end without depending on external data availability.
"""

import numpy as np
import pandas as pd
from pathlib import Path

RANDOM_SEED = 42
N_STUDENTS = 1000
ABILITY_MEAN = 1.0  # average student strength of the generated cohort; 0 = neutral, higher = stronger college results
REFERENCE_YEAR = 2026  # fixed so generated DOBs are deterministic regardless of run date

OUTPUT_PATH = Path(__file__).resolve().parents[2] / "data" / "raw" / "student_data.csv"
TERMS_PATH = OUTPUT_PATH.parent / "student_terms.csv"

# --- Synthetic name / place pools (display-only; never used as model features) ---
MALE_FIRST_NAMES = [
    "Ahmad", "Bilal", "Farhan", "Hamza", "Imran", "Junaid", "Kamran", "Luqman",
    "Mohsin", "Nasir", "Omar", "Qasim", "Rashid", "Sami Ullah", "Tariq", "Usman",
    "Waqas", "Yasir", "Zain", "Adnan", "Asfandyar", "Daud", "Faizan", "Hassan",
    "Ibrahim", "Jawad", "Kashif", "Majid", "Noman", "Rafiq",
]
FEMALE_FIRST_NAMES = [
    "Ayesha", "Bushra", "Fatima", "Hina", "Iqra", "Javeria", "Kiran", "Lubna",
    "Maryam", "Nadia", "Parveen", "Qurat-ul-Ain", "Rabia", "Sana", "Tayyaba",
    "Uzma", "Wajiha", "Yasmin", "Zainab", "Amina", "Farah", "Hafsa", "Iram",
    "Khadija", "Laiba", "Mahnoor", "Naila", "Rida", "Sidra", "Zara",
]
FATHER_FIRST_NAMES = [
    "Abdul Rahman", "Fazal Rabi", "Gul Zaman", "Habib Ullah", "Iqbal Muhammad",
    "Jan Muhammad", "Khan Zaman", "Liaqat Ali", "Muhammad Ayaz", "Noor Muhammad",
    "Pir Muhammad", "Qadir Khan", "Rehmat Ullah", "Saeed Ahmad", "Taj Muhammad",
    "Umar Din", "Wali Muhammad", "Zar Wali", "Ajab Khan", "Bakht Zada",
    "Dilawar Khan", "Ehsan Ullah", "Faqir Muhammad", "Gul Nawaz", "Hidayat Ullah",
    "Israr Ullah", "Jamal Khan", "Karim Dad", "Lal Muhammad", "Mir Wali",
]
# Family names appended to the father's first name so that EVERY student gets a
# unique father name (30 first names x 40 family names = 1200 combinations).
FATHER_SURNAMES = [
    "Afridi", "Shinwari", "Mohmand", "Orakzai", "Mullagori", "Zakhakhel", "Kukikhel", "Kamarkhel",
    "Akakhel", "Kambarkhel", "Malikdinkhel", "Yousafzai", "Khattak", "Wazir", "Mehsud", "Dawar",
    "Bangash", "Turi", "Marwat", "Niazi", "Durrani", "Bettani", "Khalil", "Daudzai",
    "Mohammadzai", "Ghilzai", "Tarakai", "Utmankhel", "Safi", "Shilmani", "Salarzai", "Mamund",
    "Ahmadzai", "Ismailzai", "Kakar", "Tareen", "Sulemankhel", "Bazid", "Gigyani", "Barakzai",
]
LOCALITIES = [
    "Landikotal Bazaar", "Zakha Khel", "Bagh", "Shahi Bazaar", "Tor Kham Road",
    "Loe Shalman", "Haji Camp Area", "Sipah", "Garhi Wazir", "Malik Din Khel",
]

PROGRAMS = ["FA", "Computer Science", "Pre-Medical", "Pre-Engineering"]  # Intermediate groups
CLASS_YEARS = ["1st Year", "2nd Year"]
PROGRAM_CODE = {"FA": "FA", "Computer Science": "CS", "Pre-Medical": "PM", "Pre-Engineering": "PE"}


def _make_roll_no(program: str, class_year: str, student_id: int) -> str:
    year_code = "1" if class_year == "1st Year" else "2"
    return f"{PROGRAM_CODE[program]}-{year_code}-{student_id:04d}"


def _make_dob(age: int, rng) -> str:
    birth_year = REFERENCE_YEAR - int(age)
    month = int(rng.integers(1, 13))
    day = int(rng.integers(1, 29))  # 28 keeps every month valid, no calendar edge cases
    return f"{birth_year:04d}-{month:02d}-{day:02d}"


def _make_contact(rng) -> str:
    prefix = rng.choice(["300", "301", "302", "303", "305", "312", "333", "345"])
    number = rng.integers(1000000, 9999999)
    return f"0{prefix}-{number}"  # e.g. 0300-1234567


def _make_unique_father_names(n: int, seed: int) -> np.ndarray:
    """One UNIQUE father name per student (first name + family name), so a
    search by father name finds exactly one student. Uses its own random
    stream so no other generated value changes. If more students are asked
    for than there are combinations, a number is added to keep names unique."""
    r = np.random.default_rng(seed + 3)
    combos = [f"{first} {family}" for first in FATHER_FIRST_NAMES for family in FATHER_SURNAMES]
    names = []
    round_no = 0
    while len(names) < n:
        suffix = "" if round_no == 0 else f" {round_no + 1}"
        names.extend(f"{combos[i]}{suffix}" for i in r.permutation(len(combos)))
        round_no += 1
    return np.array(names[:n])


def _make_father_mobiles(n: int, seed: int) -> np.ndarray:
    """Father's mobile numbers. Uses its own random stream so adding this
    column does not change any other generated value."""
    frng = np.random.default_rng(seed + 2)
    return np.array([_make_contact(frng) for _ in range(n)])


def generate(n_students: int = N_STUDENTS, seed: int = RANDOM_SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)

    student_id = np.arange(1, n_students + 1)
    gender = rng.choice(["Male", "Female"], size=n_students, p=[0.55, 0.45])
    age = rng.integers(16, 21, size=n_students)  # Intermediate students are typically 16-20

    # --- Names + personal info (display-only; never used as a model feature) ---
    student_name = np.array(
        [
            rng.choice(MALE_FIRST_NAMES) if g == "Male" else rng.choice(FEMALE_FIRST_NAMES)
            for g in gender
        ]
    )
    father_name = rng.choice(FATHER_FIRST_NAMES, size=n_students)  # kept only so the random stream stays unchanged
    father_name = _make_unique_father_names(n_students, seed)
    date_of_birth = np.array([_make_dob(a, rng) for a in age])
    contact_number = np.array([_make_contact(rng) for _ in range(n_students)])
    father_mobile = _make_father_mobiles(n_students, seed)
    house_no = rng.integers(1, 400, size=n_students)
    locality = rng.choice(LOCALITIES, size=n_students)
    address = np.array([f"House {h}, {loc}, Landikotal, Khyber" for h, loc in zip(house_no, locality)])

    program = rng.choice(PROGRAMS, size=n_students, p=[0.30, 0.25, 0.25, 0.20])
    class_year = rng.choice(CLASS_YEARS, size=n_students, p=[0.55, 0.45])
    roll_no = np.array(
        [_make_roll_no(p, cy, sid) for p, cy, sid in zip(program, class_year, student_id)]
    )

    parental_education = rng.choice(
        ["No_Formal_Education", "Primary", "Secondary", "Graduate", "Postgraduate"],
        size=n_students,
        p=[0.10, 0.20, 0.35, 0.25, 0.10],
    )
    family_income_level = rng.choice(["Low", "Medium", "High"], size=n_students, p=[0.35, 0.45, 0.20])
    internet_access = rng.choice(["Yes", "No"], size=n_students, p=[0.78, 0.22])
    part_time_job = rng.choice(["Yes", "No"], size=n_students, p=[0.30, 0.70])
    extra_curricular = rng.choice(["Yes", "No"], size=n_students, p=[0.40, 0.60])
    distance_from_institution_km = np.round(rng.gamma(shape=2.0, scale=4.0, size=n_students), 1)

    # --- Latent "student ability / diligence" factor drives correlated features ---
    ability = rng.normal(ABILITY_MEAN, 1, size=n_students)

    income_bonus = np.select(
        [family_income_level == "Low", family_income_level == "Medium", family_income_level == "High"],
        [-0.25, 0.0, 0.25],
    )
    parent_bonus = np.select(
        [
            parental_education == "No_Formal_Education",
            parental_education == "Primary",
            parental_education == "Secondary",
            parental_education == "Graduate",
            parental_education == "Postgraduate",
        ],
        [-0.35, -0.15, 0.0, 0.25, 0.4],
    )
    job_penalty = np.where(part_time_job == "Yes", -0.2, 0.0)
    internet_bonus = np.where(internet_access == "Yes", 0.15, -0.2)

    latent = ability + income_bonus + parent_bonus + job_penalty + internet_bonus
    latent += rng.normal(0, 0.4, size=n_students)  # extra noise

    # --- Attendance breakdown (per the proposal's "Class / Mid-term / Quiz" split) ---
    class_attendance_percentage = np.clip(78 + 12 * latent + rng.normal(0, 6, n_students), 35, 100)
    midterm_attendance_percentage = np.clip(
        88 + 8 * latent + rng.normal(0, 5, n_students), 40, 100
    )  # attendance is typically higher on exam days
    quiz_attendance_percentage = np.clip(
        70 + 13 * latent + rng.normal(0, 8, n_students), 25, 100
    )  # quizzes are the most commonly skipped
    attendance_percentage = np.round(
        0.5 * class_attendance_percentage + 0.3 * midterm_attendance_percentage + 0.2 * quiz_attendance_percentage,
        1,
    )

    study_hours_per_week = np.clip(12 + 5 * latent + rng.normal(0, 3.5, n_students), 0, 35)
    class_participation_score = np.clip(6 + 2 * latent + rng.normal(0, 1.3, n_students), 0, 10)

    # --- Discipline / uniform compliance (a distinct behavioral signal, not pure ability) ---
    discipline_score = np.clip(
        6.5 + 1.3 * latent + rng.normal(0, 1.6, n_students), 0, 10
    )

    previous_gpa_pct = np.clip(72 + 13 * latent + rng.normal(0, 7, n_students), 20, 100)
    assignment_marks_avg = np.clip(
        0.55 * previous_gpa_pct + 0.30 * class_attendance_percentage + rng.normal(0, 6, n_students), 0, 100
    )
    quiz_marks_avg = np.clip(
        0.45 * previous_gpa_pct + 0.30 * quiz_attendance_percentage + rng.normal(0, 7, n_students), 0, 100
    )
    midterm_marks = np.clip(
        0.60 * previous_gpa_pct + 0.20 * midterm_attendance_percentage + rng.normal(0, 7, n_students), 0, 100
    )

    failed_subjects_count = np.clip(
        np.round(3.2 - 0.55 * latent + rng.normal(0, 1.1, n_students)), 0, 6
    ).astype(int)

    # --- Final marks (regression target) ---
    final_marks = (
        6.0
        + 0.28 * previous_gpa_pct
        + 0.19 * midterm_marks
        + 0.13 * assignment_marks_avg
        + 0.10 * quiz_marks_avg
        + 0.14 * attendance_percentage
        + 0.9 * class_participation_score
        + 0.6 * discipline_score
        - 2.5 * failed_subjects_count
        + rng.normal(0, 5, n_students)
    )
    final_marks = np.clip(final_marks, 0, 100).round(1)

    # --- Dropout risk score (latent, then discretized into 3 classes) ---
    dropout_score = (
        -0.030 * attendance_percentage
        - 0.017 * final_marks
        + 0.28 * failed_subjects_count
        - 0.10 * discipline_score
        + np.where(family_income_level == "Low", 0.6, np.where(family_income_level == "Medium", 0.2, 0.0))
        + np.where(part_time_job == "Yes", 0.35, 0.0)
        + np.where(internet_access == "No", 0.25, 0.0)
        - 0.05 * class_participation_score
        + rng.normal(0, 0.5, n_students)
    )
    low_cut, high_cut = np.quantile(dropout_score, [0.60, 0.87])
    dropout_risk = np.select(
        [dropout_score <= low_cut, dropout_score <= high_cut],
        ["Low", "Medium"],
        default="High",
    )
    dropout_flag = np.where(dropout_risk == "High", "Yes", "No")

    df = pd.DataFrame(
        {
            "student_id": student_id,
            "roll_no": roll_no,
            "student_name": student_name,
            "father_name": father_name,
            "date_of_birth": date_of_birth,
            "contact_number": contact_number,
            "father_mobile": father_mobile,
            "address": address,
            "program": program,
            "class_year": class_year,
            "gender": gender,
            "age": age,
            "parental_education": parental_education,
            "family_income_level": family_income_level,
            "internet_access": internet_access,
            "part_time_job": part_time_job,
            "extra_curricular_activity": extra_curricular,
            "distance_from_institution_km": distance_from_institution_km,
            "attendance_percentage": attendance_percentage,
            "class_attendance_percentage": class_attendance_percentage.round(1),
            "midterm_attendance_percentage": midterm_attendance_percentage.round(1),
            "quiz_attendance_percentage": quiz_attendance_percentage.round(1),
            "study_hours_per_week": study_hours_per_week.round(1),
            "class_participation_score": class_participation_score.round(1),
            "discipline_score": discipline_score.round(1),
            "previous_gpa_pct": previous_gpa_pct.round(1),
            "assignment_marks_avg": assignment_marks_avg.round(1),
            "quiz_marks_avg": quiz_marks_avg.round(1),
            "midterm_marks": midterm_marks.round(1),
            "failed_subjects_count": failed_subjects_count,
            "final_marks": final_marks,
            "dropout_risk": dropout_risk,
            "dropout_flag": dropout_flag,
        }
    )

    # Inject a small amount of realistic missingness + a few duplicate rows,
    # so the preprocessing step has genuine cleaning work to do.
    for col in ["study_hours_per_week", "class_participation_score", "distance_from_institution_km"]:
        mask = rng.random(n_students) < 0.02
        df.loc[mask, col] = np.nan

    dup_rows = df.sample(frac=0.01, random_state=seed)
    df = pd.concat([df, dup_rows], ignore_index=True)

    return df


def generate_terms(df: pd.DataFrame, seed: int = RANDOM_SEED) -> pd.DataFrame:
    """Month-by-month attendance and test-marks history for each student,
    ending at (roughly) their current attendance / midterm level. Gives each
    student a believable improving / steady / declining trend for the
    detail-page trend chart. Display-only; not used as a model feature."""
    rng = np.random.default_rng(seed + 1)
    base = df.drop_duplicates(subset="student_id")
    n = len(base)
    att_slope = rng.normal(0, 3.0, n)   # % change per month
    mark_slope = rng.normal(0, 3.5, n)
    rows = []
    periods = ["Month 1", "Month 2", "Month 3", "Month 4"]
    for k, label in enumerate(periods, start=1):
        steps_back = 4 - k
        att = np.clip(base["attendance_percentage"].to_numpy() - steps_back * att_slope + rng.normal(0, 2.5, n), 0, 100)
        marks = np.clip(base["midterm_marks"].to_numpy() - steps_back * mark_slope + rng.normal(0, 3.0, n), 0, 100)
        rows.append(
            pd.DataFrame(
                {
                    "student_id": base["student_id"].to_numpy(),
                    "period": label,
                    "attendance_pct": att.round(1),
                    "test_marks_pct": marks.round(1),
                }
            )
        )
    return pd.concat(rows, ignore_index=True).sort_values(["student_id", "period"]).reset_index(drop=True)


def main():
    df = generate()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUTPUT_PATH, index=False)
    print(f"Generated {len(df)} rows -> {OUTPUT_PATH}")
    terms = generate_terms(df)
    terms.to_csv(TERMS_PATH, index=False)
    print(f"Generated {len(terms)} month-by-month rows -> {TERMS_PATH}")


if __name__ == "__main__":
    main()
