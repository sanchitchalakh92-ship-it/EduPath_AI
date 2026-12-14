# EduPath AI — Pydantic Schemas & JSON Reference

All schemas are defined in [schemas.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/schemas.py) using Pydantic v2 strict validation.

## 1. Common Response Envelope (`StandardResponse`)

```json
{
  "status": "success | fallback | error",
  "source": "ml | llm | rule_based",
  "version": "1.0",
  "data": {},
  "confidence": 0.92,
  "warnings": [],
  "error": null
}
```

## 2. Shared Student Intelligence Profile (`StudentContext`)

| Field | Type | Constraints | Description |
|---|---|---|---|
| `student_id` | `string` | Required, non-blank | Anonymized student identifier (e.g. `STU_001`) |
| `academic` | `AcademicContext` | Optional (defaults empty) | Academic & engagement metrics |
| `academic.attendance_percentage` | `float \| null` | `0.0 <= x <= 100.0` | Attendance percentage |
| `academic.internal_marks` | `dict[str, float]` | Each value `0.0 <= x <= 100.0` | Subject-to-score map |
| `academic.assignment_completion` | `float \| null` | `0.0 <= x <= 100.0` | Assignment completion % |
| `academic.study_hours_per_week` | `float \| null` | `0.0 <= x <= 168.0` | Weekly self-study hours |
| `academic.previous_performance` | `float \| null` | `0.0 <= x <= 100.0` | Prior semester/exam score |
| `skills` | `list[string]` | Default `[]` | Claimed or known skills |
| `verified_skills` | `list[string]` | Default `[]` | Independently verified skills |
| `skill_verifications` | `dict[string, enum]` | `claimed \| partially_demonstrated \| demonstrated \| requires_further_review` | Granular skill verification statuses |
| `weak_subjects` | `list[string]` | Default `[]` | Subjects needing improvement |
| `interests` | `list[string]` | Default `[]` | Career/domain interests |
| `target_role` | `string \| null` | Optional | Student's target career role |
| `risk_level` | `enum \| null` | `low \| medium \| high` | Current advisory risk level |
| `resume_score` | `float \| null` | `0.0 <= x <= 100.0` | Latest resume clarity/ATS score |
| `interview_score` | `float \| null` | `0.0 <= x <= 100.0` | Latest interview score |
| `available_hours_per_week` | `float` | `0.0 <= x <= 168.0`, default `10.0` | Weekly hours available for roadmap |

## 3. Non-Destructive Profile Updates (`ProfileUpdate`)

Returned inside `data.profile_updates` so Laptop 2 can validate and persist updates without overwriting historical records:
- `claimed_skills_add`: newly detected skills from resume analysis (never auto-verified).
- `verified_skills_add`: skills promoted through interview or authorized assessment.
- `skill_verification_updates`: updated verification status per skill.
- `weak_subjects_suggested`: subjects flagged below threshold.
- `target_role_suggested`: top recommended role when not already set.
- `risk_level_advisory`: advisory academic risk tier.
- `resume_score_suggested`: computed resume score.
- `interview_score_suggested`: computed interview score.
- `learning_priorities`: prioritized skill/subject focus list.
- `notes`: audit notes explaining suggested updates.

## 4. Module Input / Output Schemas

1. **Performance Prediction (`RiskPredictionInput` / `RiskPredictionOutput`)**
   - Input: `StudentContext` (or `{"student_context": StudentContext}`).
   - Output: `risk_score`, `risk_level`, `confidence`, `reasons`, `strengths`, `human_review_required`, `human_review_reasons`, `model_version`, `advisory_disclaimer`, `profile_updates`.
2. **Resume Analysis (`ResumeAnalysisInput` / `ResumeAnalysisOutput`)**
   - Input: `student_context` (optional), `target_role` (optional), and one of `resume_text`, `file_path`, or `file_bytes_b64` + `filename`.
   - Output: `matched_skills`, `missing_skills`, `claimed_skills`, `verified_skills`, `resume_score`, `ats_compatibility_score`, `sub_scores`, `target_role_suitability`, `extracted_sections`, `recommendations`, `prompt_injection_detected`, `profile_updates`.
3. **Career Recommendation (`CareerRecommendationInput` / `CareerRecommendationOutput`)**
   - Input: `student_context`, `top_k` (`1..20`), optional `weights`, optional `strict_role_filter`.
   - Output: `recommendations`, `stretch_role`, `confidence`, `provisional`, `missing_information`, `advisory_disclaimer`, `profile_updates`.
4. **Learning Path (`LearningPathInput` / `LearningPathOutput`)**
   - Input: `student_context`, `target_role`, `deadline_weeks` (`1..52`), `available_hours_per_week`, `completed_tasks`.
   - Output: `target_role`, `total_weeks`, `hours_per_week`, `prioritized_skills`, `skill_dependencies`, `weekly_roadmap`, `milestones`, `replan_summary`, `profile_updates`.
5. **Interview Preparation (`InterviewStartInput` / `InterviewResponseInput` / `InterviewEvaluationOutput`)**
   - Start input: `student_context`, `target_role`, `category` (`technical|hr|behavioral`), `difficulty` (`beginner|intermediate|advanced`), optional `session_id`, `focus_skill`, `history`.
   - Evaluate input: adds `session_id`, `question_id`, `question`, `answer`.
   - Output: `criterion_scores` (`clarity`, `structure`, `technical_accuracy` 0–5), `overall_score` (0–100), `explanation`, `strengths`, `improvement_suggestions`, `model_answer_outline`, `follow_up_question`, `next_difficulty`, `skill_verification_status`, `improvement_trend`, `profile_updates`.
6. **Admission Assistant (`AdmissionQuestionInput` / `AdmissionAnswerOutput` / `EligibilityCheckInput` / `EligibilityCheckOutput`)**
   - Question input: `question`, `language`, optional `program_filter`, `top_k`.
   - Answer output: `answer`, `citations`, `grounded`, `confidence`, `language`, `advisory_disclaimer`.
   - Eligibility input: `program`, `qualification`, `marks_percentage`, `subjects`, `entrance_score`, `category_relaxation_applicable`.
   - Eligibility output: `eligibility_status`, `missing_fields`, `rule_checks`, `rule_explanation`, `source_document_id`, `advisory_disclaimer`.
