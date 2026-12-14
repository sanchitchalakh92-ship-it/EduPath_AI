# EduPath AI — Intelligence Engine (`ai_engine`)

Modular, explainable, privacy-conscious, and offline-capable AI/ML engine powering **EduPath AI** (Hackathon Problem Statement 01 — Laptop 3).

---

## Architecture Overview

```
Laptop 1 (Frontend) -> REST JSON -> Laptop 2 (Flask Backend + SQLite) -> Python API -> Laptop 3 (ai_engine)
```

- **Laptop 2** owns authentication, authorization, REST routing, and SQLite persistence.
- **Laptop 3 (`ai_engine`)** is stateless, validates every input/output via Pydantic v2, returns a unified `StandardResponse` envelope, and suggests non-destructive `profile_updates` for Laptop 2 to review and persist.

### Six Core Intelligence Modules

1. **Student Performance Prediction ([predict.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/predict.py))**: Calibrated ML ensemble (`RandomForest` selected over `LogisticRegression` and `XGBoost`), SHAP explanations, human-review flags, and `simulate_risk_change` what-if simulator.
2. **AI Resume Analyzer ([resume.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/resume.py))**: `pdfplumber` + `pypdf` extraction, centralized skill taxonomy & synonym normalization, TF-IDF semantic similarity (with optional `sentence-transformers`), prompt-injection sanitization, and claimed-vs-verified skill separation.
3. **Career Recommendation Engine ([recommend.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/recommend.py))**: Hybrid weighted scoring (50% skill, 25% academic, 25% interest) across 20 O*NET-referenced roles, stretch role suggestions, provisional low-confidence handling, and `calculate_career_readiness`.
4. **Personalized Learning Path Generator ([learning_path.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/learning_path.py))**: Topological prerequisite-ordered roadmaps built from curated free resources ([learning_resources.json](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/data/learning_resources.json)), hour/deadline packing, and task-preserving `replan_learning_path`.
5. **AI Interview Preparation Assistant ([interview.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/interview.py))**: Technical, HR, and behavioral question bank, adaptive difficulty, 0–5 rubric scoring (`clarity`, `structure`, `technical_accuracy`), conservative skill verification, and deterministic offline grading.
6. **AI Admission Assistant ([admission.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/admission.py))**: Hybrid keyword + TF-IDF RAG over verified institutional chunks ([admission_faq.json](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/data/admission_faq.json)) with strict citation validation, safe no-answer fallback, multilingual term normalization, and deterministic rule-based eligibility checking.

---

## Setup & Installation

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r ai_engine/requirements.txt
cp ai_engine/.env.example ai_engine/.env
```

---

## LLM Provider Configuration & Offline Mode

Configured via environment variables (see [ai_engine/.env.example](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/.env.example)):

```env
AI_OFFLINE_MODE=true
LLM_PROVIDER=ollama        # ollama | groq | gemini | openai_compatible
LLM_MODEL=llama3.2
LLM_API_KEY=
LLM_BASE_URL=http://localhost:11434
LLM_TIMEOUT=5
```

- When `AI_OFFLINE_MODE=true`, all six modules operate deterministically with zero external network calls or paid API keys.
- When `AI_OFFLINE_MODE=false`, [llm_client.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/llm_client.py) scrubs PII (`redact_pii`), enforces `LLM_TIMEOUT`, retries once on malformed JSON, caches valid outputs, and falls back deterministically on timeout or HTTP 429 rate limits.

---

## Model Training, Evaluation & Fairness Audit

```bash
# 1. Regenerate synthetic dataset (seed=42)
python -m ai_engine.data.synthetic_generator

# 2. Train, calibrate, and version models (LogisticRegression, RandomForest, XGBoost)
python -m ai_engine.evaluation.train_models

# 3. Evaluate saved artifact & latency
python -m ai_engine.evaluation.evaluate_models

# 4. Run fairness audit report
python -m ai_engine.evaluation.fairness_report
```

See [EVALUATION_REPORT.md](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/evaluation/EVALUATION_REPORT.md) and [dataset_sources.md](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/data/dataset_sources.md) for dataset provenance, feature mappings, and measured synthetic metrics.

---

## Running Tests

```bash
python -m pytest -v ai_engine/tests
```

All tests run completely offline with mock LLM responses and synthetic fixtures.

---

## Laptop 2 Integration Interfaces

Import directly from `ai_engine` (documented in [API_CONTRACT.md](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/API_CONTRACT.md) and [schemas.md](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/schemas.md)):

```python
from ai_engine import (
    predict_risk,
    simulate_risk_change,
    analyze_resume,
    recommend_career,
    calculate_career_readiness,
    generate_learning_path,
    replan_learning_path,
    start_interview,
    evaluate_interview,
    answer_admission_question,
    check_admission_eligibility,
    run_fairness_audit,
)
```

### Example Input (`predict_risk`)

```python
res = predict_risk({
    "student_id": "STU_001",
    "academic": {
        "attendance_percentage": 72,
        "internal_marks": {"mathematics": 58, "programming": 76, "database": 64},
        "assignment_completion": 70,
        "study_hours_per_week": 8
    },
    "skills": ["Python", "HTML", "JavaScript"],
    "verified_skills": ["Python"],
    "weak_subjects": ["Mathematics"],
    "interests": ["Artificial Intelligence", "Web Development"],
    "target_role": "Data Analyst",
    "available_hours_per_week": 10
})
```

Mock JSON examples for Laptop 1 frontend testing live in `ai_engine/mock/*.json`.

---

## Limitations, Fairness & Privacy Safeguards

- **Synthetic Training Data:** Performance prediction models are trained on synthetic data (`is_synthetic=True`) and must be recalibrated on authorized institutional data before production use.
- **Advisory Outputs:** Risk predictions trigger human review (`human_review_required`), never automatic academic penalties; career scores do not guarantee placement.
- **Protected Attributes Excluded:** Name, email, phone, gender, age, caste, religion, disability, socioeconomic status, photograph, college prestige, and location are excluded from predictive modeling and resume scoring.
- **Prompt Injection & Verification:** Resume and candidate answer texts are delimited as untrusted data; resume skills remain `claimed` until verified through interview or authorized assessment.
- **No PII to External LLMs:** Emails and phone numbers are scrubbed via `redact_pii`, and student IDs are anonymized (`ANON_<hash>`) before LLM prompt construction.
