# EduPath AI — API Contract (Single Source of Truth)

**Version:** `1.0`  
**Owners:** Laptop 1 (Frontend), Laptop 2 (Flask Backend), Laptop 3 (AI/ML Engine)

This document defines the shared JSON schemas, Python function interfaces between Laptop 2 and Laptop 3, REST endpoint mappings, standard response envelopes, and responsible-AI guarantees.

---

## 1. Architecture Boundaries

- **Laptop 1 (Frontend):** HTML, CSS, JavaScript, Chart.js. Consumes REST JSON from Laptop 2.
- **Laptop 2 (Backend):** Python Flask, SQLite, REST APIs, Auth/RBAC, persistence. Calls Laptop 3 Python functions in-process (`from ai_engine import ...`).
- **Laptop 3 (AI/ML Engine):** Stateless intelligence engine. Accepts validated student/task context, returns structured JSON envelopes plus suggested `profile_updates` for Laptop 2 to validate and persist. **Never overwrites historical records directly and never stores PII externally.**

---

## 2. Standard Response Envelope

Every `ai_engine` function returns a JSON-serializable dictionary matching `StandardResponse`:

```json
{
  "status": "success",
  "source": "ml",
  "version": "1.0",
  "data": {},
  "confidence": 0.92,
  "warnings": [],
  "error": null
}
```

### Allowed Values
- `status`: `"success"` | `"fallback"` | `"error"`
- `source`: `"ml"` | `"llm"` | `"rule_based"`
- `version`: string (e.g., `"1.0"` or `"1.0.0"`)
- `data`: module-specific dictionary on `"success"` / `"fallback"`, or `null` on `"error"`
- `confidence`: `float` in `[0.0, 1.0]` or `null`
- `warnings`: `list[str]`
- `error`: `null` or `{"code": "<ERROR_CODE>", "message": "<human-readable message>", "details": {}}`

---

## 3. Shared Student Intelligence Profile (`StudentContext`)

```json
{
  "student_id": "STU_001",
  "academic": {
    "attendance_percentage": 72.0,
    "internal_marks": {
      "mathematics": 58.0,
      "programming": 76.0,
      "database": 64.0
    },
    "assignment_completion": 70.0,
    "study_hours_per_week": 8.0,
    "previous_performance": 68.0
  },
  "skills": ["Python", "HTML", "JavaScript"],
  "verified_skills": ["Python"],
  "skill_verifications": {
    "Python": "demonstrated"
  },
  "weak_subjects": ["Mathematics"],
  "interests": ["Artificial Intelligence", "Web Development"],
  "target_role": "Data Analyst",
  "risk_level": "medium",
  "resume_score": 65.0,
  "interview_score": 70.0,
  "available_hours_per_week": 10.0
}
```

### `profile_updates` Convention
Modules that produce profile updates return `"profile_updates"` inside `data` as a `ProfileUpdate` object so Laptop 2 can review, validate, and persist changes without overwriting history:
- `claimed_skills_add`: `list[str]`
- `verified_skills_add`: `list[str]`
- `skill_verification_updates`: `dict[str, str]` (`"claimed" | "partially_demonstrated" | "demonstrated" | "requires_further_review"`)
- `weak_subjects_suggested`: `list[str]`
- `target_role_suggested`: `str | null`
- `risk_level_advisory`: `"low" | "medium" | "high" | null`
- `resume_score_suggested`: `float | null`
- `interview_score_suggested`: `float | null`
- `learning_priorities`: `list[str]`
- `notes`: `list[str]`

---

## 4. Python Function Interfaces (Laptop 2 -> Laptop 3)

| Function | Primary Input | `data` Output Highlights |
|---|---|---|
| `predict_risk(student_context)` | `StudentContext` or `RiskPredictionInput` | `risk_score` (0–100), `risk_level`, `confidence`, `reasons`, `strengths`, `human_review_required`, `advisory_disclaimer`, `profile_updates` |
| `simulate_risk_change(student_context, modified_features)` | `StudentContext`, `dict` (`attendance_percentage`, `study_hours_per_week`, `assignment_completion`, `internal_marks_avg`) | `original_risk_score`, `simulated_risk_score`, `risk_difference`, `original_risk_level`, `simulated_risk_level`, `changed_features`, `confidence`, `is_hypothetical_simulation`, `advisory_disclaimer` |
| `analyze_resume(resume_context)` | `ResumeAnalysisInput` (`student_context`, `target_role`, `resume_text` or `file_path` or `file_bytes_b64`, `filename`) | `matched_skills`, `missing_skills`, `claimed_skills`, `verified_skills`, `resume_score`, `ats_compatibility_score`, `sub_scores`, `recommendations`, `target_role_suitability`, `extracted_sections`, `profile_updates` |
| `recommend_career(career_context)` | `CareerRecommendationInput` (`student_context`, `top_k`, `weights`) | `recommendations` (ranked roles with `match_percentage`, `skill_gaps`, `strengths`, `explanation`, `suggested_next_step`), `stretch_role`, `confidence`, `missing_information`, `advisory_disclaimer`, `profile_updates` |
| `calculate_career_readiness(student_context)` | `StudentContext` (plus optional `historical_records`) | `overall_readiness_score`, `component_scores`, `strengths`, `improvement_areas`, `readiness_trend`, `missing_data_notes`, `advisory_disclaimer` |
| `generate_learning_path(learning_context)` | `LearningPathInput` (`student_context`, `target_role`, `deadline_weeks`, `available_hours_per_week`, `completed_tasks`) | `target_role`, `total_weeks`, `weekly_roadmap`, `milestones`, `skill_dependencies`, `profile_updates` |
| `replan_learning_path(student_context, previous_plan, new_results)` | `StudentContext`, previous `weekly_roadmap`/plan dict, `new_results` dict | Updated `LearningPathOutput` preserving completed tasks and recording `replan_summary` |
| `start_interview(interview_context)` | `InterviewStartInput` (`student_context`, `target_role`, `category`, `difficulty`, `session_id`, `history`) | `session_id`, `question_id`, `category`, `difficulty`, `question`, `focus_skill`, `rubric_summary` |
| `evaluate_interview(interview_context)` | `InterviewResponseInput` (`student_context`, `session_id`, `question_id`, `question`, `answer`, `category`, `difficulty`, `focus_skill`, `history`) | `criterion_scores` (`clarity`, `structure`, `technical_accuracy` 0–5), `overall_score` (0–100), `explanation`, `strengths`, `improvement_suggestions`, `model_answer_outline`, `follow_up_question`, `next_difficulty`, `skill_verification_status`, `improvement_trend`, `profile_updates` |
| `answer_admission_question(admission_context)` | `AdmissionQuestionInput` (`question`, `language`, `program_filter`) | `answer`, `citations` (`document_id`, `title`, `source_ref`, `excerpt`, `section`), `grounded`, `confidence`, `language`, `advisory_disclaimer` |
| `check_admission_eligibility(eligibility_context)` | `EligibilityCheckInput` (`program`, `qualification`, `marks_percentage`, `subjects`, `entrance_score`, `additional_info`) | `eligibility_status` (`eligible` \| `not_eligible` \| `needs_manual_review` \| `missing_information`), `missing_fields`, `rule_checks`, `rule_explanation`, `advisory_disclaimer` |
| `run_fairness_audit(dataset, group_column)` | `list[dict]` or `DataFrame` + `group_column` (or `None`) | `fairness_assessed`, `protected_attributes_excluded_from_model`, `group_metrics`, `disparities`, `proxy_risks`, `limitations`, `recommendations` |

---

## 5. Recommended Flask Endpoint Mapping (Laptop 2)

- `POST /api/ai/predict-risk` -> `predict_risk`
- `POST /api/ai/simulate-risk` -> `simulate_risk_change`
- `POST /api/ai/analyze-resume` -> `analyze_resume`
- `POST /api/ai/recommend-career` -> `recommend_career`
- `POST /api/ai/career-readiness` -> `calculate_career_readiness`
- `POST /api/ai/learning-path` -> `generate_learning_path`
- `POST /api/ai/learning-path/replan` -> `replan_learning_path`
- `POST /api/ai/interview/start` -> `start_interview`
- `POST /api/ai/interview/evaluate` -> `evaluate_interview`
- `POST /api/ai/admission/ask` -> `answer_admission_question`
- `POST /api/ai/admission/eligibility` -> `check_admission_eligibility`
- `POST /api/ai/fairness-audit` -> `run_fairness_audit`

---

## 6. Responsible AI & Privacy Guarantees

1. Academic risk predictions are **advisory**; high-risk or low-confidence predictions set `human_review_required = true`.
2. Protected attributes (`gender`, `caste`, `religion`, `disability`, `socioeconomic_background`, `name`, `email`, `phone`, `age`, `photo`, `college_prestige`, `location`) are excluded from predictive features and resume scoring.
3. Resume content is treated as **untrusted data** with prompt-injection delimiting and validation.
4. Claimed resume skills are never auto-marked `verified`; verification requires interview or authorized evidence.
5. Admission RAG only answers from verified knowledge-base chunks with citations, returning the safe no-answer message when ungrounded.
6. All modules operate in offline mode (`AI_OFFLINE_MODE=true`) using deterministic fallbacks.
