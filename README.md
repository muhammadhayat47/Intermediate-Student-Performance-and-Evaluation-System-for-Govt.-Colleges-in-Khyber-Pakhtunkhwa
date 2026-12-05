# Intermediate Student Performance and Evaluation System for Govt. Colleges in Khyber Pakhtunkhwa

*(AI-Based Student Performance and Dropout Prediction Using Machine Learning)*

A machine-learning system that predicts a student's expected academic
performance and dropout risk from attendance, marks, and background
information — built as a BS Computer Science final year project
(Government Post Graduate College, Landikotal, Khyber — affiliated with
the University of Peshawar).

The system is an **early-warning / decision-support tool** for teachers
and academic administrators. It does not replace their judgment, and its
predictions are risk indicators rather than final verdicts on any student.

## What's in this project

```
├── data/
│   ├── raw/                    Raw dataset (generated or your own CSV)
│   └── processed/              Cleaned data + train/test split
├── src/
│   ├── data/                   Dataset generation & preprocessing
│   ├── visualization/          Exploratory data analysis (EDA)
│   └── models/                 Model training, comparison & utilities
├── models/                     Saved trained models (.pkl) + metrics (.json)
├── reports/
│   └── figures/                All generated charts (EDA + model evaluation)
├── app/
│   ├── backend/                Flask application (app.py, predictor.py)
│   └── frontend/                Templates (HTML) + static assets (CSS/JS)
├── scripts/
│   └── run_pipeline.py         Runs the entire pipeline end-to-end
├── docs/
│   └── PROJECT_DOCUMENTATION.md  Full write-up: methodology, results, limitations
└── requirements.txt
```

## Quick start

**1. Install Python 3.10+ and create a virtual environment (recommended):**

```bash
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS/Linux
```

**2. Install dependencies:**

```bash
pip install -r requirements.txt
```

`xgboost` is optional — if it fails to install on your machine, everything
still works; both models automatically fall back to scikit-learn's
Gradient Boosting, which was the model actually used to build this project's
included, pre-trained models.

**3. Run the full pipeline** (generates the dataset, cleans it, runs EDA,
trains and compares both models):

```bash
python scripts/run_pipeline.py
```

This takes under a minute and populates `models/` and `reports/`.
Re-run it any time you change the data or modeling code. Pass `--force`
to regenerate the synthetic dataset from scratch.

**4. Launch the dashboard:**

```bash
python app/backend/app.py
```

Then open **http://127.0.0.1:5000** in your browser.

### Easiest way to launch after the first-time setup above

Once steps 1–2 have been done once, just **double-click `start.bat`** in the
project folder any time you want to use the dashboard. It activates the
virtual environment, starts the server in its own window, and opens the
dashboard in your browser automatically — no commands to type. Keep the
"Student Insight Server" window open while using the app; closing it stops
the server.

## Using your own dataset

The pipeline ships with a realistic *synthetic* dataset
(`src/data/generate_dataset.py`) so the project runs end-to-end without
depending on external data availability. To use a real dataset instead
(e.g. an anonymized institutional export, or the UCI "Student Performance"
dataset), place a CSV with matching columns at:

```
data/raw/student_data.csv
```

and skip step 1 of the pipeline (or just re-run `python
src/data/preprocess.py` onward). See `src/models/utils.py` for the exact
feature/column names the models expect.

## Pages in the dashboard

| Page | Purpose |
|---|---|
| **Dashboard** | Cohort-level overview: averages, risk distribution, model scores |
| **College Overview** | Whole-college result %, overall attendance, dropout chance (college + program-wise), cause breakdown |
| **Dropout Watchlist** | High-risk students with justifiable causes (Absent / Disobedient / Fail in Mid-term / Absent in Mid-term); filter + click for detail |
| **Performance Evaluation** | College / program / student evaluation by attendance, marks and discipline |
| **Find Student** | Search by roll no / name / father name and see that student's prediction |
| **Automatic Reports** | Reports for administration, teaching staff, students and parents; saved to `reports/outbox/` and e-mailed when SMTP is configured (`scripts/send_reports.py` for scheduling) |
| **Complaints** | Complaints filed by students through the chat assistant |
| **New Prediction** | Enter one student's details, get a live prediction + explanation |
| **Student Records** | Students in ID order, actual vs. predicted outcomes; click a row for full detail |
| **Compare Students** | Search two students by name and compare their predictions side by side |
| **Notifications** | Auto-drafted parent/student alert messages for flagged students (WhatsApp/Email/Copy) |
| **Analytics** | Model comparison tables/charts, feature importance, EDA figures |
| **About This Project** | Methodology, scope, and limitations |

An offline FAQ chat assistant (bottom-right button on every page) can also
answer questions about the dashboard, the models, and common terms like R²
or F1-score — see `app/backend/chatbot.py`.

## Tech stack

Python · Pandas / NumPy · Scikit-learn · XGBoost (optional) · Matplotlib /
Seaborn · Flask · Chart.js

## Limitations (by design)

This system will not, and is not intended to:
- Automatically make final decisions about students
- Guarantee that any student will drop out or succeed
- Replace teachers, counselors, or academic advisors
- Provide medical or psychological diagnoses

See `docs/PROJECT_DOCUMENTATION.md` for the full methodology and discussion.
