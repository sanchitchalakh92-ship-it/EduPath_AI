# EduPath AI — AI-Powered Education & Career Intelligence Platform

**EduPath AI** is an end-to-end, explainable, privacy-conscious education and career intelligence platform built for **Hackathon Problem Statement 01**.

---

## Main Goal of the Project

Students, faculty advisors, and prospective applicants often rely on disconnected tools for grades, resume feedback, career planning, mock interviews, and admissions questions. **EduPath AI unifies these into one closed-loop intelligence system** where every module reads from and updates a shared student intelligence profile:

1. **Detect academic risk early & explainably** — flag struggling students with SHAP-based reasons and a *What-If* habit simulator so mentors can intervene supportively (never punitively).
2. **Bridge skills from classroom to career** — parse resumes (`.pdf`, `.docx`, `.txt`) honestly as *claimed* skills, match against 20 O*NET-referenced roles, and verify skills through adaptive mock interviews.
3. **Close skill gaps automatically** — generate prerequisite-ordered weekly learning roadmaps from verified free resources and dynamically replan as progress changes.
4. **Deliver trustworthy institutional guidance** — answer admissions questions strictly from verified documents with citations (never inventing fees, cutoffs, or deadlines) and audit model fairness for administrators.

---

## System Architecture

```text
Frontend (fronted/frontend/)     HTML5, CSS3, Vanilla ES Modules, Chart.js  [:8000]
        │
        │  REST JSON (fetch + JWT Bearer auth)
        ▼
Backend (backend/backend/)       Python Flask, SQLite (edupath.db), RBAC     [:5000]
        │
        │  In-process Python calls (blueprints/frontend_bridge.py)
        ▼
AI Engine (ai_engine/)           scikit-learn, XGBoost, SHAP, TF-IDF RAG,
                                 Pydantic v2, Ollama/Groq/Gemini + Offline Fallbacks
```

- **Frontend (`fronted/frontend/`)**: Multi-role UI for Students, Faculty, and Admins with light/dark themes, Chart.js visualizations, and live Flask API integration ([config.js](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/fronted/frontend/js/config.js)).
- **Backend (`backend/backend/`)**: Authentication, role-based access control, SQLite persistence (`users`, `student_profiles`, `courses`, `grades`, `attendance`, `skills`, `resumes`, `risk_predictions`, `recommendations`, `learning_plans`, `interview_sessions`, `admission_logs`), and API gateway ([app.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/backend/backend/app.py), [frontend_bridge.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/backend/backend/blueprints/frontend_bridge.py)).
- **AI/ML Engine (`ai_engine/`)**: Stateless, schema-validated intelligence modules returning a unified `StandardResponse` envelope and non-destructive `profile_updates` ([API_CONTRACT.md](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/API_CONTRACT.md), [ai_engine/README.md](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/README.md)).

---

## Core Modules

| Module | Purpose | Implementation |
|---|---|---|
| **Performance Prediction & What-If Simulator** | Calibrated ML risk scoring (Random Forest selected over Logistic Regression & XGBoost on synthetic data), SHAP feature explanations, human-review flags, and interactive habit simulation | [predict.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/predict.py) |
| **AI Resume Analyzer** | Extracts text from PDF/DOCX/TXT resumes, normalizes skill synonyms, computes transparent ATS/clarity sub-scores, defends against prompt injection, and marks extracted skills as `claimed` until verified | [resume.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/resume.py) |
| **Career Recommendation Engine** | Hybrid weighted matching (50% skill, 25% academic, 25% interest) across 20 O*NET-referenced roles, stretch-role guidance, and 4-pillar career readiness scoring | [recommend.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/recommend.py) |
| **Personalized Learning Path** | Topologically ordered prerequisite roadmaps using curated free resources with deadline/hour packing and task-preserving replanning | [learning_path.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/learning_path.py) |
| **AI Interview Prep** | Technical, HR, and behavioral mock interviews with adaptive difficulty, 0–5 rubric evaluation, follow-up questions, and conservative skill verification | [interview.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/interview.py) |
| **AI Admissions Assistant** | Hybrid keyword + TF-IDF RAG over verified institutional documents with mandatory citations, safe no-answer fallback, and deterministic eligibility checking | [admission.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/admission.py) |
| **Fairness & Responsible AI Audit** | Verifies exclusion of protected attributes from ML features and computes subgroup parity/disparity metrics for the admin dashboard | [fairness_audit.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/fairness_audit.py) |

---

## Repository Structure

```text
EduPath_AI/
├── ai_engine/              # Modular AI/ML intelligence package, models, datasets & tests
│   ├── data/               # Synthetic generator, taxonomy, 20 roles, curated resources, FAQs
│   ├── evaluation/         # Training, evaluation, fairness scripts & EVALUATION_REPORT.md
│   ├── mock/               # Standard-envelope mock JSON examples
│   ├── prompts/            # Prompt templates with untrusted-input delimiting
│   └── tests/              # 52 offline pytest unit & integration tests
├── backend/backend/        # Flask REST API, SQLite schema, seed script & tests
│   ├── blueprints/         # auth, students, academics, faculty, ai, frontend_bridge
│   └── services/           # student profile aggregation, privacy redaction, fallbacks
├── fronted/frontend/       # Multi-role web UI (HTML/CSS/JS/Chart.js)
├── API_CONTRACT.md         # Shared JSON envelope & Python/REST interface contract
├── pyproject.toml          # Pytest configuration
└── README.md               # Project overview & quick start (this file)
```

---

## Quick Start (Windows PowerShell)

### 1. Install Dependencies
```powershell
pip install -r ai_engine\requirements.txt
pip install -r backend\backend\requirements.txt
```

### 2. Start the Flask Backend + SQLite + AI Engine (Terminal 1, Port `5000`)
```powershell
cd backend\backend
python seed.py              # Optional: rebuild/seed demo SQLite data (use --reset to wipe & reseed)
$env:PYTHONPATH = (Resolve-Path ..\..).Path
$env:CORS_ORIGINS = "http://localhost:8000,http://127.0.0.1:8000"
$env:AI_OFFLINE_MODE = "true"
python app.py
```
Verify backend health at `http://127.0.0.1:5000/api/health`.

### 3. Start the Frontend Server (Terminal 2, Port `8000`)
```powershell
cd fronted\frontend
python -m http.server 8000
```
Open **`http://127.0.0.1:8000`** in your browser.

---

## Seeded Demo Accounts (Synthetic Data)

All seeded accounts use password **`Demo@12345`** (see [backend/backend/README.md](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/backend/backend/README.md)):
- **At-Risk Student:** `atrisk@demo.edu`
- **Placement-Ready Student:** `ready@demo.edu`
- **Prospective Applicant:** `applicant@demo.edu`
- **Faculty Advisor:** `faculty@demo.edu`
- **Administrator:** `admin@demo.edu`

You can also create new student accounts directly on the **Register** page (`pages/register.html`) — accounts persist in SQLite (`edupath.db`).

---

## Running Tests & Model Evaluation

```powershell
# AI Engine unit & integration tests (52 tests, offline)
python -m pytest -v ai_engine/tests

# Backend Flask & SQLite tests (14 tests)
cd backend\backend
python -m pytest -v tests/test_api.py
```

To re-train or inspect synthetic model metrics and fairness reports:
```powershell
python -m ai_engine.evaluation.train_models
python -m ai_engine.evaluation.evaluate_models
python -m ai_engine.evaluation.fairness_report
```
See [EVALUATION_REPORT.md](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/evaluation/EVALUATION_REPORT.md) for full measured results on the held-out synthetic split (`n = 240`).

---

## Responsible AI, Privacy & Offline Guarantees

- **Advisory Only:** Academic risk predictions trigger human review (`human_review_required`), never automatic penalties; career scores do not guarantee employment.
- **No Protected Attributes:** Gender, caste, religion, disability, socioeconomic status, age, photo, college prestige, and location are excluded from predictive features and resume scoring.
- **PII Scrubbing & Injection Defense:** Emails and phone numbers are redacted before any external LLM call, and uploaded resumes/answers are delimited as untrusted data.
- **Fully Offline-Capable:** With `AI_OFFLINE_MODE=true`, every module runs deterministically with zero paid API keys or internet access. Set `AI_OFFLINE_MODE=false` with `LLM_PROVIDER` (`ollama`, `groq`, `gemini`, or `openai_compatible`) in [ai_engine/.env.example](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/.env.example) to enable live LLM generation.
