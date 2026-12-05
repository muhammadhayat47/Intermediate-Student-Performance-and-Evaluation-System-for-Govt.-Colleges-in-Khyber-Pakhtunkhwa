# Project Documentation

**Intermediate Student Performance and Evaluation System for Govt. Colleges in Khyber Pakhtunkhwa**

*(AI-Based Student Performance and Dropout Prediction Using Machine Learning)*

Submitted by: Haseen Ullah (222793)
Government Post Graduate College, Landikotal, Khyber
Affiliated with University of Peshawar — BS Computer Science (Session 2022–2026)

---

## 1. Overview

This project implements the system described in the project proposal: an
AI-based decision-support tool that predicts (a) a student's likely final
academic marks and (b) their dropout-risk category, from academic and
background data, and presents both through a web dashboard for teachers
and administrators.

The system follows the nine-stage methodology from the proposal: data
collection, preprocessing, exploratory data analysis, feature selection,
model development, training & testing, evaluation, system development, and
prediction & visualization.

## 2. Dataset

A live, internet-fetched dataset (e.g. the UCI "Student Performance"
dataset referenced in the proposal) was not accessible from the
development environment used to build this project, so
`src/data/generate_dataset.py` produces a **realistic synthetic dataset**
of 2,500 students instead. Feature relationships (attendance, study
habits, marks, failed subjects, family income, parental education,
internet access, part-time work) are deliberately correlated the way real
academic data behaves, with realistic noise, some missing values, and a
few duplicate rows — so the preprocessing and modeling stages have
genuine work to do.

**This is a placeholder, not a limitation of the system itself.** Swapping
in a real dataset (an anonymized institutional export, or a downloaded
public dataset) requires no code changes — see the README's "Using your
own dataset" section. All the pipeline, model-comparison, and dashboard
code operates on the column schema, not on the synthetic generator.

### Features used

| Category | Features |
|---|---|
| Attendance & engagement | attendance percentage, weekly study hours, class participation score |
| Academic history | previous academic record, assignment marks, midterm marks, failed subjects count |
| Background | age, gender, parental education, family income level, internet access, part-time job, extra-curricular activity, distance from institution |

### Targets

- `final_marks` (0–100) — regression target for the **performance model**
- `dropout_risk` (Low / Medium / High) — classification target for the **dropout model**

## 3. Preprocessing

`src/data/preprocess.py` performs:
- duplicate removal
- median imputation of missing numeric values
- IQR-based outlier clipping for continuous fields
- range sanity checks (percentages bounded to 0–100, etc.)
- derived features: average assessment score, attendance band, performance category
- an 80/20 train/test split, stratified on dropout risk

Categorical encoding and feature scaling are **not** done at this stage —
they are embedded inside each model's own scikit-learn `Pipeline`
(`src/models/utils.py::build_preprocessor`), so a saved model accepts raw,
human-readable input directly. This is why the Flask app can pass a
teacher's form input straight to `model.predict()` with no separate
encoder files to keep in sync.

## 4. Exploratory Data Analysis

`src/visualization/eda.py` generates six figures (saved to
`reports/figures/`): the final-marks distribution, dropout-risk class
balance, a correlation heatmap of numeric features, attendance vs. final
marks (colored by risk), failed subjects vs. dropout risk, and the
performance-category breakdown. These are also displayed on the
dashboard's **Analytics** page.

Attendance, previous academic record, and assignment/midterm marks all
correlate strongly with final marks (r ≈ 0.8–0.9 in the generated data);
failed subjects correlates negatively with both final marks and dropout
risk, consistent with the literature cited in the proposal (Cortez &
Silva, 2008; Romero & Ventura, 2010).

## 5. Model Development & Comparison

Both models are full scikit-learn `Pipeline` objects (preprocessing +
estimator), so they can be saved with `joblib` and used directly for
inference. Five algorithms were trained and compared for each task; a
sixth (XGBoost) is used automatically if the `xgboost` package is
available in your environment; otherwise Gradient Boosting serves as its
closest substitute, per the proposal's own tools list.

### 5.1 Performance model (regression) — results from an earlier run on generated data

> These two tables were recorded before the dataset gained the roll number,
> program, discipline and cause columns. Re-run `python scripts/run_pipeline.py --force`
> and copy the current figures from the dashboard's **Analytics** page before
> submitting; the pipeline always regenerates them.

| Model | MAE | RMSE | R² | 5-fold CV R² |
|---|---|---|---|---|
| **Linear Regression (best)** | 4.10 | 5.09 | **0.894** | 0.904 |
| Gradient Boosting | 4.20 | 5.23 | 0.888 | 0.897 |
| Support Vector Regressor | 4.30 | 5.41 | 0.881 | 0.890 |
| Random Forest | 4.36 | 5.45 | 0.879 | 0.891 |
| Decision Tree | 5.34 | 6.68 | 0.818 | 0.815 |

Linear Regression won because the underlying relationships in the data are
close to linear by construction; on a real dataset with more complex,
non-linear interactions, a tree-based ensemble may outperform it — this is
exactly why the pipeline always retrains and re-compares all five (or six)
candidates rather than hard-coding a winner.

### 5.2 Dropout-risk model (classification) — results on this project's generated data

| Model | Accuracy | Precision | Recall | F1 (macro) | Recall (High risk) | ROC-AUC |
|---|---|---|---|---|---|---|
| **Logistic Regression (best)** | 0.794 | 0.742 | 0.767 | **0.751** | 0.739 | 0.920 |
| Gradient Boosting | 0.780 | 0.715 | 0.688 | 0.700 | 0.569 | 0.917 |
| Random Forest | 0.778 | 0.728 | 0.690 | 0.705 | 0.554 | 0.910 |
| SVM (RBF) | 0.774 | 0.713 | 0.713 | 0.711 | 0.615 | 0.908 |
| Decision Tree | 0.712 | — | — | 0.650 | 0.538 | 0.791 |

Model selection is driven primarily by **macro F1**, with **recall on the
High-risk class** as a tie-breaking priority — per the proposal's Step 7,
missing a genuinely at-risk student is more costly than a false alarm.
All models use `class_weight="balanced"` (or equivalent) to counter the
natural class imbalance (most students are not high-risk).

Both comparison tables, plus a confusion matrix and feature-importance
chart for the winning model, are regenerated automatically every time
`scripts/run_pipeline.py` runs, and are shown live on the dashboard's
**Analytics** page — they are not hard-coded into the dashboard.

## 6. Explainability

Two complementary layers are used (see `app/backend/predictor.py`):

1. **Global** — the actual `feature_importances_` / coefficients learned
   by the winning model, shown as bar charts on the Analytics page.
2. **Per-student** — a transparent, rule-based comparison of the
   submitted student's values against real dataset benchmarks (25th /
   median / 75th percentile), surfaced as plain-language "contributing
   factors" on the New Prediction page (e.g. *"Attendance (52%) is well
   below the typical range."*).

This is a deliberately lightweight, honestly-labeled alternative to full
SHAP/LIME explanations, appropriate to the scope of this project — the UI
does not claim more precision than this method provides.

## 7. Web Dashboard

Built with Flask + Jinja2 templates + Chart.js, with a custom "academic
ledger" visual design (serif headings, muted institutional color palette,
hairline rules instead of default card/shadow styling) rather than a
generic dashboard template. Pages: Dashboard, College Overview, Dropout
Watchlist, Performance Evaluation, program pages, Find Student, New
Prediction, Student Records, Compare, Notifications, Automatic Reports,
Complaints, Analytics, About, and a public Student & Parent help page.

### 7.1 Features added from the supervisor's notes

| Requirement in the notes | Where it is implemented |
|---|---|
| Student personal info (roll no, name, father's name, address, contact, DOB, class, program) plus **father's mobile number** | Student detail page, Student Records, Find Student |
| Marks (assignment, quiz, mid-term) and attendance (class, mid-term, quiz), discipline/uniform | Student detail page; dataset columns |
| Overall college prediction: percentage-wise result, overall attendance, chance of dropout (whole college and program-wise) | **College Overview** and the Dashboard |
| Justifiable dropout causes: Absent, Disobedient, Fail in Mid-term, Absent in Mid-term | Each high-risk student is counted once, under their *main cause* (the problem where they fall furthest below its limit); students with none of the four flagged are shown as *Other factors* so the counts add up |
| List of those students; click a name to see detailed causes | **Dropout Watchlist** (filter by program and cause) and the student detail page |
| Program-wise prediction | Clickable program pages with results, attendance, risk levels, causes, 1st/2nd year split and top performers |
| Particular-student prediction by roll no / name / father's name | **Find Student** (also by father's mobile number) |
| Performance evaluation (college, program, student) by attendance, high marks, discipline/uniform | **Performance Evaluation** page: score = 40% attendance + 40% marks + 20% discipline, graded Outstanding / Good / Satisfactory / Needs Improvement |
| Report automatically submitted to administration, students, teaching staff and parents | **Automatic Reports**: generated for all four audiences, saved to `reports/outbox/`, e-mailed to administration/staff when SMTP is configured, submitted on a schedule (weekly by default, `AUTO_REPORTS_HOURS`) while the app runs, and downloadable as PDF |
| Chatbot for student compliance | Chat assistant: type a roll number to see attendance/marks/discipline status, or `complaint: ROLL-NO: message` to file a complaint (see **Complaints**); also a public Student & Parent page |
| Automatic performance prediction | Models predict marks and dropout risk for every student; the pages above use them (predicted dropout chance per program) |
| Month-by-month trend of a student | Trend chart on the student detail page (display only, not a model feature) |
| Admin login | Optional: set `ADMIN_PASSWORD` to protect all pages except the student help page |

The program groups follow the Intermediate system: FA, Computer Science,
Pre-Medical and Pre-Engineering, each with 1st and 2nd year.

## 8. Limitations

Consistent with the proposal's own scope section, this system:
- does **not** automatically make final decisions about any student;
- does **not** guarantee that a student will drop out or succeed —
  predictions are probabilistic risk indicators;
- does **not** replace teachers, counselors, or academic advisors;
- does **not** provide medical or psychological diagnoses;
- was trained and evaluated on **synthetic data** standing in for a real
  institutional dataset (see Section 2) — reported metrics describe how
  well the models fit that synthetic data's known relationships, not
  real-world predictive accuracy. Retraining on real, permitted student
  data is a required next step before any deployment decision;
- stores only **synthetic** phone numbers; sending real SMS/WhatsApp
  automatically needs a paid provider, so student/parent reports are saved
  with the number for the college office to forward, and only administration
  and staff reports can be e-mailed automatically (SMTP);
- shows student status by roll number on the public Student & Parent page
  without a login, which is acceptable for a demo but must be protected
  (e.g. with a student PIN) before real deployment.

## 9. Possible Extensions

- Batch prediction via CSV upload on the Student Records page
- Per-student login (PIN) for the public Student & Parent page, and separate teacher accounts
- SMS/WhatsApp delivery through a paid provider for student and parent reports
- SHAP-based per-student explanations if a real institutional dataset (with more complex non-linear patterns) is substituted in
- Semester-wise trends from real term records (the current trend chart uses generated month-by-month data)
