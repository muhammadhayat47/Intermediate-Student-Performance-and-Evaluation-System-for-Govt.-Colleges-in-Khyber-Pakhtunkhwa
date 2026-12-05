# Intermediate Students Performance Evaluation System for Govt. Post Graduate College, Landi Kotal

**AI-Based Student Performance and Dropout Prediction Using Machine Learning**

| | |
|---|---|
| **Submitted by** | Haseen Ullah (Roll No. 222793) |
| **Degree** | BS Computer Science (Session 2022–2026), Final Year Project |
| **Institution** | Government Post Graduate College, Landikotal, Khyber |
| **Affiliation** | University of Peshawar |
| **Supervisor** | *[add supervisor's name]* |
| **Project name in the application** | Student Insight |
| **Document updated** | 15 November 2026 |

> This file is a summary of the whole project: what it is, how it was built, what it can do, how well the models perform, and what it cannot do. The figures in Sections 4 and 5 are read from the project's own result files (`models/*.json` and `data/raw/student_data.csv`).

---

## Table of contents

1. [Abstract](#1-abstract)
2. [Introduction](#2-introduction)
3. [Methodology](#3-methodology)
4. [Dataset and preprocessing](#4-dataset-and-preprocessing)
5. [Model development and results](#5-model-development-and-results)
6. [Explainability](#6-explainability)
7. [System design and implementation](#7-system-design-and-implementation)
8. [Features of the application](#8-features-of-the-application)
9. [Security and privacy](#9-security-and-privacy)
10. [Verification and current status](#10-verification-and-current-status)
11. [Limitations](#11-limitations)
12. [Future work](#12-future-work)
13. [Conclusion](#13-conclusion)
- [Appendix A: How to run the project](#appendix-a-how-to-run-the-project)
- [Appendix B: Project folder structure](#appendix-b-project-folder-structure)
- [Appendix C: Configuration files](#appendix-c-configuration-files)
- [Appendix D: Screenshots](#appendix-d-screenshots)

---

## 1. Abstract

Intermediate students at government colleges often drop out or fail, and teachers usually notice the problem only after the final results. This project builds an **early-warning and decision-support system** that predicts, from attendance, marks, discipline and background information, (a) a student's likely **final marks** and (b) the student's **dropout-risk level** (Low, Medium or High).

Two machine-learning models are trained and compared: a regression model for final marks and a classification model for dropout risk. On the project's dataset of 1,010 student records, the best marks model (Linear Regression) reaches an R² of 0.863 with a mean absolute error of 4.1 marks, and the best dropout model (Random Forest) reaches 81.0% accuracy, a macro F1 of 0.774 and 76.9% recall on the High-risk class.

The models are delivered through a Flask web application used by teachers and administrators. It shows college-wide and program-wise results, a dropout watchlist with plain-language causes, individual student records and PDF reports, live prediction while a form is filled in, automatic reports, parent alert messages, good-news SMS for high performers, a complaints chat for students, and a secured sign-in system with administrator approval.

The system supports human judgment and never replaces it: its output is a **risk indicator, not a verdict** about any student. The dataset is **synthetic**, so the reported accuracy describes how well the models fit that data and is not a claim about real-world accuracy.

## 2. Introduction

### 2.1 Background

The college serves students in four Intermediate programs: FA, Computer Science, Pre-Medical and Pre-Engineering, each with a 1st-year and 2nd-year class. Records such as attendance, test marks and discipline already exist, but they are not combined to show who needs help early.

### 2.2 Problem statement

There is no simple way for teachers and administrators to see, before the final examination, which students are likely to score poorly or leave the college, and why.

### 2.3 Objectives

1. Predict a student's final marks and dropout-risk level from academic and background data.
2. Explain each prediction in plain language so that teachers can act on it.
3. Give administrators college-wide and program-wise views of results, attendance and dropout risk.
4. Report automatically to administration, teaching staff, students and parents.
5. Let students check their status and file complaints through a chat assistant.
6. Keep the data behind a sign-in system with approved accounts.

### 2.4 Scope

The system is a decision-support tool. It does **not** make final decisions about students, guarantee that any student will drop out or succeed, replace teachers or counselors, or give medical or psychological diagnoses.

### 2.5 Related work

The proposal builds on published research on predicting student performance from academic and background data (Cortez & Silva, 2008) and on educational data mining (Romero & Ventura, 2010).

## 3. Methodology

The project follows a nine-stage pipeline: data collection, preprocessing, exploratory data analysis, feature selection, model development, training and testing, evaluation, system development, and prediction with visualization. All stages before the web application run from one command, `python scripts/run_pipeline.py`, which regenerates the data, the charts and the saved models.

## 4. Dataset and preprocessing

### 4.1 Dataset

| Item | Value |
|---|---|
| Records | 1,010 students (1,000 after removing 10 duplicate rows) |
| Columns | 33 |
| Missing cells | 64 (filled during preprocessing) |
| Programs | FA 312, Pre-Medical 259, Computer Science 245, Pre-Engineering 194 |
| Class year | 1st Year 556, 2nd Year 454 |
| Gender | Male 552, Female 458 |
| Dropout risk | Low 609, Medium 270, High 131 |
| Average attendance | 88.9% (range 56.3–100) |
| Average final marks | 75.7% (range 30.6–100) |
| Average discipline score | 7.7 out of 10 |

A second file, `student_terms.csv`, holds month-by-month attendance and test marks and feeds the trend chart on each student's page. It is for display only and is not a model feature.

**The data is synthetic.** A public or institutional dataset was not available in the development environment, so `src/data/generate_dataset.py` generates realistic records in which attendance, study habits, marks, failed subjects, family income, parental education, internet access and part-time work are correlated the way real academic data tends to be, with noise, missing values and a few duplicates. Names and phone numbers are made up. A real dataset (for example an anonymized export from the college) can be used by placing a CSV with the same columns at `data/raw/student_data.csv`; no code change is needed.

### 4.2 Features

| Group | Features |
|---|---|
| Identity and contact | student ID, roll number, name, father's name, date of birth, address, student contact, father's mobile number, program, class year, gender, age |
| Attendance and engagement | overall, class, mid-term and quiz attendance (%), weekly study hours, class participation score |
| Academic record | previous academic record (%), assignment average, quiz average, mid-term marks, failed subjects count |
| Discipline | discipline / uniform score (out of 10) |
| Background | parental education, family income level, internet access, part-time job, extra-curricular activity, distance from the college (km) |

**Targets:** `final_marks` (0–100, regression) and `dropout_risk` (Low / Medium / High, classification).

### 4.3 Preprocessing (`src/data/preprocess.py`)

- duplicate removal;
- median imputation of missing numeric values;
- IQR-based clipping of outliers in continuous fields;
- range checks (percentages kept within 0–100, and similar);
- derived fields: average assessment score, attendance band, performance category;
- an 80/20 train/test split stratified on dropout risk (800 training and 200 test records).

Encoding and scaling are part of each model's own scikit-learn `Pipeline`, so a saved model accepts raw, human-readable input directly and the web form needs no separate encoder files.

### 4.4 Exploratory data analysis

`src/visualization/eda.py` produces six figures (shown on the Analytics page): final-marks distribution, dropout-risk class balance, correlation heatmap, attendance against final marks colored by risk, failed subjects against dropout risk, and the performance-category breakdown. Attendance, previous academic record and assignment/mid-term marks correlate strongly with final marks, and failed subjects correlates negatively with marks and positively with dropout risk.

## 5. Model development and results

Five algorithms plus XGBoost (installed in this environment) were trained and compared for each task. The pipeline always retrains and compares all of them, so the best model is chosen by the results and not fixed in advance.

### 5.1 Performance model (predicts final marks)

| Model | MAE | RMSE | R² | 5-fold CV R² |
|---|---|---|---|---|
| **Linear Regression (selected)** | **4.12** | **5.28** | **0.863** | **0.874** |
| Gradient Boosting | 4.42 | 5.60 | 0.846 | 0.856 |
| XGBoost | 4.45 | 5.69 | 0.841 | 0.851 |
| Random Forest | 4.46 | 5.70 | 0.841 | 0.848 |
| Support Vector Regressor | 4.62 | 5.79 | 0.836 | 0.857 |
| Decision Tree | 5.36 | 6.82 | 0.772 | 0.721 |

On average the selected model's prediction differs from the real final marks by about 4 marks. Linear Regression wins because the relationships in this data are close to linear. On real data with stronger non-linear patterns a tree-based model may win, which is why all candidates are retrained each time.

### 5.2 Dropout-risk model (predicts Low / Medium / High)

| Model | Accuracy | Macro precision | Macro recall | Macro F1 | Recall (High risk) | ROC-AUC |
|---|---|---|---|---|---|---|
| **Random Forest (selected)** | **0.810** | **0.778** | **0.770** | **0.774** | **0.769** | **0.916** |
| Logistic Regression | 0.785 | 0.720 | 0.762 | 0.737 | 0.808 | 0.914 |
| XGBoost | 0.790 | 0.745 | 0.718 | 0.729 | 0.692 | 0.916 |
| Gradient Boosting | 0.785 | 0.734 | 0.719 | 0.726 | 0.692 | 0.917 |
| SVM (RBF) | 0.745 | 0.663 | 0.673 | 0.667 | 0.615 | 0.911 |
| Decision Tree | 0.685 | 0.590 | 0.616 | 0.600 | 0.577 | 0.752 |

Model selection is driven mainly by **macro F1**, with **recall on the High-risk class** as a priority, because missing a student who really is at risk is worse than a false alarm. Class weights are balanced to counter the fact that most students are Low risk.

**Confusion matrix of the selected model on the 200 test students** (rows: actual risk, columns: predicted risk):

| Actual / Predicted | Low | Medium | High |
|---|---|---|---|
| **Low** | 107 | 13 | 0 |
| **Medium** | 14 | 35 | 5 |
| **High** | 0 | 6 | 20 |

Of the 26 truly High-risk test students, 20 were caught as High and 6 as Medium; none was labelled Low. No Low-risk student was labelled High.

> These scores describe how well the models fit the **synthetic** dataset. They are not a claim about accuracy on real students. Retraining on real, permitted college data is the necessary next step before relying on any prediction.

## 6. Explainability

Two layers explain the models (`app/backend/predictor.py`):

1. **Global:** the feature importances or coefficients learned by the winning model, shown as charts on the Analytics page.
2. **Per student:** a transparent comparison of the student's values with the dataset's 25th percentile, median and 75th percentile, written as plain sentences such as "Attendance (52%) is well below the typical range." Each point is marked as a risk or a strength.

This is a deliberately simple and honestly labelled alternative to SHAP or LIME, and the interface does not claim more precision than the method provides.

## 7. System design and implementation

### 7.1 Architecture

One Flask application serves both the pages (frontend) and the logic (backend), so there is a single address: **http://127.0.0.1:5000**.

```
Browser  ──►  Flask app (app/backend/app.py)
                 ├─ Account system   user_auth.py, auth.py, models.py   → data/users.db (SQLite)
                 ├─ Predictor        predictor.py                        → models/*.pkl
                 ├─ Analytics        college_analytics.py                → data/processed/*.csv
                 ├─ Reports + PDF    report_service.py                   → reports/outbox/, e-mail (SMTP)
                 ├─ Alerts + SMS     notifications.py, sms_service.py    → WhatsApp / e-mail / SMS gateway
                 ├─ Chat assistant   chatbot.py, complaints.py           → data/complaints.csv
                 └─ Pages            app/frontend/templates + static (HTML, CSS, JS, Chart.js)
```

### 7.2 Technology

Python · Pandas · NumPy · scikit-learn · XGBoost · Matplotlib / Seaborn · Flask · Flask-Login · Flask-WTF (CSRF) · Flask-Limiter · Flask-SQLAlchemy (SQLite) · ReportLab (PDF) · Chart.js · HTML / CSS / JavaScript.

### 7.3 Backend modules

| Module | Responsibility |
|---|---|
| `app.py` | Routes, access control (sign-in required), dashboard data, JSON endpoints |
| `predictor.py` | Loads the saved models, predicts marks and dropout risk, builds per-student reasons |
| `college_analytics.py` | Evaluation score and grade, college and program statistics, dropout causes |
| `report_service.py` | Builds reports for four audiences, PDF export, automatic scheduled submission, SMTP e-mail |
| `notifications.py` | Alert messages for at-risk students; good-news messages for high performers |
| `sms_service.py` | Sends SMS directly through a gateway, keeps a log, optional schedule |
| `user_auth.py`, `auth.py`, `models.py` | Accounts, sign-in, approval, password reset, lockout |
| `chatbot.py`, `complaints.py` | Offline FAQ assistant, roll-number status lookup, complaint filing |

### 7.4 Pages of the dashboard

| Page | Purpose |
|---|---|
| Dashboard | Overview, risk distribution, model scores, a "needs attention" list and status cards for the automatic features |
| College Overview | Whole-college result %, attendance and dropout chance, with program-wise detail and cause breakdown |
| Dropout Watchlist | High-risk students with their main cause (Absent, Disobedient, Fail in Mid-term, Absent in Mid-term, or Other); filters; click for detail |
| Performance Evaluation | College, program and student evaluation by attendance, marks and discipline |
| Program pages | Per-program results, attendance, risk levels, causes, 1st/2nd-year split and top performers |
| Find Student | Search by roll number, name, father's name or father's mobile number |
| Student Records / class lists | Students with actual and predicted outcomes; a PDF button for each student |
| Student detail | Full record, prediction with reasons, month-by-month trend chart, Download PDF |
| Compare Students | Two students side by side |
| New Prediction | Enter one student's details and get a prediction that updates live |
| Notifications | Alert messages for flagged students, and an optional tab for extra and bonus performance SMS |
| Automatic Reports | Reports for administration, teaching staff, students and parents; saved, e-mailed and downloadable as PDF |
| Complaints | Complaints filed by students through the chat assistant |
| Analytics | Model comparison, feature importance, EDA figures |
| About This Project | Methodology, scope and limits |
| Account: Users, Profile | Administrator approves or removes accounts and resets passwords; each person manages their own profile |
| Sign in / Create account / Forgot password | Public access pages |
| Student & Parent help | Public page where a student types a roll number to see their status and file a complaint |

## 8. Features of the application

### 8.1 College-wide and program-wise prediction
Percentage-wise result, overall attendance and chance of dropout for the whole college and for each program, using the trained models for every student.

### 8.2 Dropout watchlist with justified causes
Each high-risk student is counted once, under the main cause: **Absent, Disobedient, Fail in Mid-term, or Absent in Mid-term**. Students with none of these flagged appear as *Other factors*, so totals add up. Clicking a student opens the detailed causes.

### 8.3 Performance evaluation
Evaluation score = **40% attendance + 40% marks + 20% discipline**, graded Outstanding, Good, Satisfactory or Needs Improvement, at college, program and student level.

### 8.4 Live (automatic) prediction
On the New Prediction page a panel shows predicted marks, performance level, dropout risk and the main reasons, and it **updates automatically about 0.35 seconds after the person changes any value**, without pressing a button. It only calculates; nothing is saved or sent. The "Run Prediction" button still records the full result.

### 8.5 Automatic reports
Reports are generated for administration, teaching staff, students and parents. Each is saved in `reports/outbox/`; administration and staff reports are e-mailed when SMTP is configured; the schedule runs weekly by default (`AUTO_REPORTS_HOURS`) while the app is running; reports can be downloaded as PDF. Student and parent reports are saved with the phone number for the college office to forward.

### 8.6 Per-student PDF
Every student has an individual PDF report, available from the student's page (Download PDF) and from the Student Records table.

### 8.7 Parent and student alerts
Automatically written alert messages for flagged students can be sent by WhatsApp, e-mail or copied. The person reviews each message before sending.

### 8.8 Extra and bonus performance SMS (optional)
A second tab on the Notifications page drafts short good-news SMS for parents:

- **Bonus:** evaluation score of 80 or above (outstanding overall).
- **Extra:** a standout in at least one area (attendance 95% or more, discipline 9 or more out of 10, or marks 85% or more), passing, and not High dropout risk.

Messages are recognition only and promise no marks, fees or prizes. Messages can be opened in the phone's SMS app, sent through WhatsApp, copied, or **sent directly from the server** once an SMS gateway is configured (Twilio, or any gateway with a simple URL interface). Safeguards: a test mode that sends nothing, one message per student per kind, a limit per batch (default 50), masked numbers in the log, an optional schedule, and server-side rebuilding of every message. Without gateway settings nothing is sent.

### 8.9 Chat assistant for students
An offline assistant (button on every page) answers questions about the dashboard and the models, shows a student's attendance, marks and discipline status from a roll number, and files complaints (`complaint: ROLL-NO: message`), which appear on the Complaints page.

### 8.10 Accounts and sign-in
- Create an account with name, **email** and password.
- The **first account becomes the administrator**; every later account is a teacher account and **waits for the administrator's approval** before it can sign in.
- Sign in with the email address; "keep me signed in" is optional.
- **Forgot password:** an e-mailed link valid for one hour that works only once (when SMTP is configured). Otherwise the page explains how an administrator can help.
- The administrator can reset a teacher's password from the Users page (a random temporary password is shown once).
- Password rules: at least 8 characters, one uppercase letter, one number and one special character.

### 8.11 Dashboard status cards
The dashboard shows live status for automatic reports (on or off, last and next run, whether e-mail is ready), for the parent SMS (mode, bonus and extra counts, waiting, sent) and a shortcut to live prediction.

### 8.12 Demonstration data
`scripts/seed_demo.py` adds believable demo accounts, sign-in history and complaints so every page has content when presenting to the supervisor, and `--clear` removes only what it added. It sends no SMS or e-mail and does not touch the student data or models.

## 9. Security and privacy

| Measure | Detail |
|---|---|
| Passwords | Stored only as salted PBKDF2-SHA256 hashes |
| Access control | Every page except the sign-in pages, static files and the student help page requires a signed-in, approved account; `/api/` calls without sign-in return 401 |
| Roles | Administrator and teacher; only administrators can approve, remove or reset accounts |
| Lockout | After 5 failed sign-ins for the same account from the same computer, that account is locked for 15 minutes; mistakes on one account do not lock another |
| CSRF | All forms and JSON calls carry a CSRF token |
| Rate limiting | Request limits per client (for example 30 requests per minute on the account pages) |
| Redirect safety | After sign-in, only relative addresses are accepted |
| Reset links | Signed, expire after one hour, and stop working once the password changes |
| Secrets | `smtp.json`, `sms.json`, `.env`, the secret key and the user database are excluded from version control |
| Privacy of the log | SMS log keeps only the last four digits of a phone number |

**Privacy note.** Real deployment involves personal data of minors and their guardians. Written permission from the college, role-based access, anonymized exports for development, and parents' consent for messages should be in place before any real data is used.

## 10. Verification and current status

- The data pipeline, models, dashboard, reports, alerts, accounts and PDF export are implemented.
- Parts of the code and the account database were reviewed by reading them; the whole application was not covered by an automated end-to-end test.
- **No automated test suite was found in the project folder.** Adding tests for the predictor, the sign-in flow and report generation is listed in future work.
- **Direct SMS sending and e-mailed reset links need external accounts** (an SMS gateway; a Gmail app password in `data/smtp.json`) and have not been proven with real messages. Test mode is provided for rehearsal.
- The public Student & Parent page shows status by roll number without a sign-in. This is acceptable for a demonstration but should be protected with a student PIN before real use.

## 11. Limitations

- The data is synthetic; the reported scores say how well the models fit it, not how they would perform on real students.
- Predictions are probabilities that support early help; they are not final judgments.
- The dataset (1,010 records) is small; per-program models and finer trends need more data.
- The explanations are rule-based comparisons, not SHAP or LIME.
- Sending SMS or WhatsApp automatically requires a paid provider; e-mail needs an SMTP account.
- Failed-sign-in counts are kept in memory, so they reset when the server restarts, and the app is designed for one server on one computer.
- The system does not replace teachers, counselors or advisors and gives no medical or psychological diagnoses.

## 12. Future work

1. Retrain and evaluate on a real, anonymized institutional dataset and report honest accuracy.
2. Add automated tests and a deployment guide (HTTPS, production server, backups).
3. Add a student PIN to the public status page, and separate roles with finer permissions.
4. Batch prediction from a CSV upload.
5. Provider-backed SMS and WhatsApp for student and parent reports once the college approves a gateway.
6. SHAP-based explanations if real data shows more complex patterns.
7. Semester-wise trends from real term records.
8. Move failed-sign-in tracking and report scheduling to a database or task queue for multi-user deployment.

## 13. Conclusion

The project delivers a complete early-warning system for Intermediate students: two compared and explained machine-learning models (final marks with R² 0.863, dropout risk with 81% accuracy and 77% recall on High-risk students), wrapped in a secured web application with college-wide analysis, a justified-cause watchlist, live prediction, automatic reports, individual PDFs, parent messages and a student-facing assistant. Its main limitation is honest and clear: it has been built and measured on synthetic data, so the next step is to validate it on real college records, with the college's permission and with teachers' judgment always having the last word.

---

## Appendix A: How to run the project

**One-time setup** (from the project folder):

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python scripts\run_pipeline.py
```

**Every time you want to use it:**

```
cd "C:\Users\LAPTOPS HUB\Desktop\Haseen ullah project"
venv\Scripts\python.exe app\backend\app.py
```

Then open **http://127.0.0.1:5000** and keep the terminal window open. Or double-click `start.bat`.

| Task | Command |
|---|---|
| Rebuild data, charts and models | `venv\Scripts\python.exe scripts\run_pipeline.py --force` |
| Forgot the administrator password | double-click `reset_password.bat` |
| Load demo records for the presentation | `venv\Scripts\python.exe scripts\seed_demo.py` |
| Remove only the demo records | `venv\Scripts\python.exe scripts\seed_demo.py --clear` |
| Send the scheduled reports now | `venv\Scripts\python.exe scripts\send_reports.py` |

## Appendix B: Project folder structure

```
Haseen ullah project/
├── app/
│   ├── backend/        app.py, predictor.py, college_analytics.py, report_service.py,
│   │                   notifications.py, sms_service.py, user_auth.py, auth.py, models.py,
│   │                   chatbot.py, complaints.py, student_pdf.py
│   └── frontend/       templates/ (HTML pages) and static/ (CSS, JS, images)
├── data/               raw/ (student_data.csv, student_terms.csv), processed/, users.db,
│                       example settings: smtp.example.json, sms.example.json, recipients.example.json
├── models/             performance_model.pkl, dropout_model.pkl, and their metrics (.json)
├── reports/            figures/ (charts) and outbox/ (saved reports)
├── scripts/            run_pipeline.py, send_reports.py, seed_demo.py, approve_accounts.py
├── src/                data/ (generate, preprocess), visualization/ (EDA), models/ (training)
├── docs/               PROJECT_DOCUMENTATION.md
├── thesis/             thesis.md  (this file)
├── start.bat, reset_password.bat/.py, requirements.txt, README.md
```

## Appendix C: Configuration files

| File (in `data/`) | Purpose | Created from |
|---|---|---|
| `smtp.json` | Gmail account used to e-mail reports and password-reset links (needs a 16-letter app password) | `smtp.example.json` |
| `recipients.json` | E-mail addresses of administration and teaching staff for the automatic reports | `recipients.example.json` |
| `sms.json` | SMS gateway details (provider, number format, test mode, schedule) | `sms.example.json` |
| `users.db` | Accounts and sign-in history (created automatically) | n/a |
| `sms_log.json`, `complaints.csv` | Message log and student complaints (created automatically) | n/a |

None of these files with real passwords should ever be shared or committed.

## Appendix D: Screenshots

The pictures below are taken from the running application with `take_screenshots.bat` (they are saved in `thesis/screenshots/`). The student names, roll numbers and phone numbers shown are synthetic.

### D.1 Access

![Sign in page](screenshots/00a_sign_in.png)

*Figure D.1: Sign in. Accounts are created from the Sign up tab.*

![Sign up page](screenshots/00b_sign_up.png)

*Figure D.2: Sign up with name, email and password.*

### D.2 Overview and analysis

![Dashboard](screenshots/01_dashboard.png)

*Figure D.3: Dashboard with risk distribution, model scores, students needing attention, and the automatic-feature status cards.*

![College overview](screenshots/02_college_overview.png)

*Figure D.4: College overview: result, attendance and dropout chance for the whole college and each program.*

![Dropout watchlist](screenshots/03_dropout_watchlist.png)

*Figure D.5: Dropout watchlist with the main cause for each high-risk student.*

![Performance evaluation](screenshots/04_performance_evaluation.png)

*Figure D.6: Performance evaluation by attendance, marks and discipline.*

![Program breakdown](screenshots/05_program_breakdown.png)

*Figure D.7: Program breakdown.*

![Program detail](screenshots/06_program_detail.png)

*Figure D.8: Detail page of one program.*

### D.3 Students

![Student records](screenshots/07_student_records.png)

*Figure D.9: Student records with actual and predicted outcomes and a PDF button for each student.*

![Student detail](screenshots/08_student_detail.png)

*Figure D.10: One student's record, prediction with reasons, trend, and Download PDF.*

![Find student](screenshots/09_find_student.png)

*Figure D.11: Find a student by roll number, name, father's name or mobile number.*

![Compare students](screenshots/10_compare_students.png)

*Figure D.12: Two students side by side.*

### D.4 Prediction, messages and reports

![New prediction with live panel](screenshots/11_new_prediction_live.png)

*Figure D.13: New prediction. The panel at the top updates automatically as values are changed.*

![Notifications](screenshots/12_notifications_alerts.png)

*Figure D.14: Alert messages for flagged students.*

![Extra and bonus performance SMS](screenshots/13_extra_bonus_sms.png)

*Figure D.15: Optional good-news SMS for parents of high performers.*

![Automatic reports](screenshots/14_automatic_reports.png)

*Figure D.16: Automatic reports for administration, teaching staff, students and parents.*

![Complaints](screenshots/15_complaints.png)

*Figure D.17: Complaints filed by students through the chat assistant.*

### D.5 Model information and public page

![Analytics](screenshots/16_analytics.png)

*Figure D.18: Model comparison, feature importance and exploratory figures.*

![About this project](screenshots/17_about_project.png)

*Figure D.19: About this project: methodology, scope and limits.*

![Student and parent help page](screenshots/18_student_parent_help.png)

*Figure D.20: Public page where a student checks status by roll number and files a complaint.*
