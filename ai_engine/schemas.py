"""Centralized Pydantic schemas for EduPath AI Engine."""

from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


SkillVerificationStatus = Literal[
    "claimed",
    "partially_demonstrated",
    "demonstrated",
    "requires_further_review",
]
RiskLevel = Literal["low", "medium", "high"]
DifficultyLevel = Literal["beginner", "intermediate", "advanced"]
InterviewCategory = Literal["technical", "hr", "behavioral"]
ResponseStatus = Literal["success", "fallback", "error"]
ResponseSource = Literal["ml", "llm", "rule_based"]


class ErrorDetail(BaseModel):
    code: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    details: Optional[dict[str, Any]] = None


class StandardResponse(BaseModel):
    """Unified JSON response envelope returned by every AI function."""

    model_config = ConfigDict(extra="forbid")

    status: ResponseStatus
    source: ResponseSource
    version: str = Field(default="1.0", min_length=1)
    data: Optional[dict[str, Any]] = None
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)
    error: Optional[ErrorDetail] = None


class AcademicContext(BaseModel):
    """Academic and engagement metrics for a student."""

    model_config = ConfigDict(extra="ignore")

    attendance_percentage: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    internal_marks: dict[str, float] = Field(default_factory=dict)
    assignment_completion: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    study_hours_per_week: Optional[float] = Field(default=None, ge=0.0, le=168.0)
    previous_performance: Optional[float] = Field(default=None, ge=0.0, le=100.0)

    @field_validator("internal_marks")
    @classmethod
    def validate_internal_marks(cls, marks: dict[str, float]) -> dict[str, float]:
        for subject, score in marks.items():
            if not str(subject).strip():
                raise ValueError("Subject name in internal_marks cannot be empty.")
            if score < 0.0 or score > 100.0:
                raise ValueError(f"Internal mark for '{subject}' must be between 0 and 100.")
        return marks


class StudentContext(BaseModel):
    """Shared student intelligence profile used across all six AI modules."""

    model_config = ConfigDict(extra="ignore")

    student_id: str = Field(..., min_length=1, max_length=64)
    academic: AcademicContext = Field(default_factory=AcademicContext)
    skills: list[str] = Field(default_factory=list)
    verified_skills: list[str] = Field(default_factory=list)
    skill_verifications: dict[str, SkillVerificationStatus] = Field(default_factory=dict)
    weak_subjects: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    target_role: Optional[str] = None
    risk_level: Optional[RiskLevel] = None
    resume_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    interview_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    available_hours_per_week: float = Field(default=10.0, ge=0.0, le=168.0)

    @field_validator("student_id")
    @classmethod
    def validate_student_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("student_id cannot be blank.")
        return cleaned


class ProfileUpdate(BaseModel):
    """Non-destructive profile update suggestions for Laptop 2 to validate and persist."""

    claimed_skills_add: list[str] = Field(default_factory=list)
    verified_skills_add: list[str] = Field(default_factory=list)
    skill_verification_updates: dict[str, SkillVerificationStatus] = Field(default_factory=dict)
    weak_subjects_suggested: list[str] = Field(default_factory=list)
    target_role_suggested: Optional[str] = None
    risk_level_advisory: Optional[RiskLevel] = None
    resume_score_suggested: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    interview_score_suggested: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    learning_priorities: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Module 1: Performance Prediction
# ---------------------------------------------------------------------------


class RiskPredictionInput(BaseModel):
    model_config = ConfigDict(extra="ignore")
    student_context: StudentContext


class RiskReason(BaseModel):
    factor: str
    contribution: Literal["high", "medium", "low"]
    direction: Literal["increases_risk", "reduces_risk"] = "increases_risk"
    shap_value: Optional[float] = None
    explanation: str
    suggested_action: str


class RiskPredictionOutput(BaseModel):
    risk_score: float = Field(..., ge=0.0, le=100.0)
    risk_level: RiskLevel
    confidence: float = Field(..., ge=0.0, le=1.0)
    reasons: list[RiskReason] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    human_review_required: bool
    human_review_reasons: list[str] = Field(default_factory=list)
    model_version: str
    advisory_disclaimer: str
    profile_updates: ProfileUpdate = Field(default_factory=ProfileUpdate)


# ---------------------------------------------------------------------------
# Module 2: AI Resume Analyzer
# ---------------------------------------------------------------------------


class ResumeAnalysisInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    student_context: Optional[StudentContext] = None
    target_role: Optional[str] = None
    resume_text: Optional[str] = None
    file_path: Optional[str] = None
    file_bytes_b64: Optional[str] = None
    filename: Optional[str] = None

    @model_validator(mode="after")
    def ensure_resume_source(self) -> "ResumeAnalysisInput":
        if not any([self.resume_text is not None, self.file_path, self.file_bytes_b64]):
            raise ValueError("Provide one of resume_text, file_path, or file_bytes_b64.")
        return self


class ResumeSubScores(BaseModel):
    formatting: float = Field(..., ge=0.0, le=100.0)
    keyword_relevance: float = Field(..., ge=0.0, le=100.0)
    achievement_quantification: float = Field(..., ge=0.0, le=100.0)
    section_completeness: float = Field(..., ge=0.0, le=100.0)
    role_skill_coverage: float = Field(..., ge=0.0, le=100.0)


class ResumeAnalysisOutput(BaseModel):
    target_role: str
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    claimed_skills: list[str] = Field(default_factory=list)
    verified_skills: list[str] = Field(default_factory=list)
    skill_match_details: list[dict[str, Any]] = Field(default_factory=list)
    resume_score: float = Field(..., ge=0.0, le=100.0)
    ats_compatibility_score: float = Field(..., ge=0.0, le=100.0)
    sub_scores: ResumeSubScores
    target_role_suitability: str
    extracted_sections: dict[str, Any] = Field(default_factory=dict)
    recommendations: list[str] = Field(default_factory=list)
    prompt_injection_detected: bool = False
    disclaimer: str
    profile_updates: ProfileUpdate = Field(default_factory=ProfileUpdate)


# ---------------------------------------------------------------------------
# Module 3: Career Recommendation Engine
# ---------------------------------------------------------------------------


class CareerRecommendationInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    student_context: StudentContext
    top_k: int = Field(default=5, ge=1, le=20)
    weights: Optional[dict[str, float]] = None
    strict_role_filter: Optional[list[str]] = None


class RoleMatchItem(BaseModel):
    role_name: str
    match_percentage: float = Field(..., ge=0.0, le=100.0)
    skill_match_score: float = Field(..., ge=0.0, le=100.0)
    academic_fit_score: float = Field(..., ge=0.0, le=100.0)
    interest_fit_score: float = Field(..., ge=0.0, le=100.0)
    matched_skills: list[str] = Field(default_factory=list)
    skill_gaps: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    explanation: str
    suggested_next_step: str
    source_reference: str


class StretchRoleItem(BaseModel):
    role_name: str
    match_percentage: float = Field(..., ge=0.0, le=100.0)
    why_stretch: str
    missing_skills: list[str] = Field(default_factory=list)
    what_to_learn_next: list[str] = Field(default_factory=list)


class CareerRecommendationOutput(BaseModel):
    recommendations: list[RoleMatchItem] = Field(default_factory=list)
    stretch_role: Optional[StretchRoleItem] = None
    confidence: float = Field(..., ge=0.0, le=1.0)
    provisional: bool = False
    missing_information: list[str] = Field(default_factory=list)
    advisory_disclaimer: str
    profile_updates: ProfileUpdate = Field(default_factory=ProfileUpdate)


# ---------------------------------------------------------------------------
# Module 4: Personalized Learning Path Generator
# ---------------------------------------------------------------------------


class LearningPathInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    student_context: StudentContext
    target_role: Optional[str] = None
    deadline_weeks: int = Field(default=6, ge=1, le=52)
    available_hours_per_week: Optional[float] = Field(default=None, ge=1.0, le=80.0)
    completed_tasks: list[str] = Field(default_factory=list)


class LearningTask(BaseModel):
    task_id: str
    title: str
    skill: str
    description: str
    resource_title: str
    resource_url: str
    resource_source: str
    free_access: bool
    difficulty: DifficultyLevel
    estimated_hours: float = Field(..., gt=0.0)
    completion_criteria: str
    completed: bool = False


class WeeklyRoadmapItem(BaseModel):
    week: int = Field(..., ge=1)
    focus: str
    learning_objectives: list[str] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)
    estimated_hours: float = Field(..., ge=0.0)
    tasks: list[LearningTask] = Field(default_factory=list)
    checkpoint: str
    milestone: str


class LearningPathOutput(BaseModel):
    target_role: str
    total_weeks: int = Field(..., ge=1)
    hours_per_week: float = Field(..., gt=0.0)
    prioritized_skills: list[str] = Field(default_factory=list)
    skill_dependencies: dict[str, list[str]] = Field(default_factory=dict)
    weekly_roadmap: list[WeeklyRoadmapItem] = Field(default_factory=list)
    milestones: list[str] = Field(default_factory=list)
    replan_summary: Optional[str] = None
    profile_updates: ProfileUpdate = Field(default_factory=ProfileUpdate)


# ---------------------------------------------------------------------------
# Module 5: AI Interview Preparation Assistant
# ---------------------------------------------------------------------------


class InterviewHistoryItem(BaseModel):
    question_id: Optional[str] = None
    category: Optional[InterviewCategory] = None
    difficulty: Optional[DifficultyLevel] = None
    focus_skill: Optional[str] = None
    question: Optional[str] = None
    answer: Optional[str] = None
    overall_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)


class InterviewStartInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    student_context: StudentContext
    target_role: Optional[str] = None
    category: InterviewCategory = "technical"
    difficulty: DifficultyLevel = "beginner"
    session_id: Optional[str] = None
    focus_skill: Optional[str] = None
    history: list[InterviewHistoryItem] = Field(default_factory=list)


class InterviewResponseInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    student_context: StudentContext
    session_id: str = Field(..., min_length=1)
    question_id: str = Field(..., min_length=1)
    question: str = Field(..., min_length=1)
    answer: str
    category: InterviewCategory = "technical"
    difficulty: DifficultyLevel = "beginner"
    focus_skill: Optional[str] = None
    target_role: Optional[str] = None
    history: list[InterviewHistoryItem] = Field(default_factory=list)


class InterviewRubricScores(BaseModel):
    clarity: float = Field(..., ge=0.0, le=5.0)
    structure: float = Field(..., ge=0.0, le=5.0)
    technical_accuracy: float = Field(..., ge=0.0, le=5.0)


class InterviewEvaluationOutput(BaseModel):
    session_id: str
    question_id: str
    category: InterviewCategory
    difficulty: DifficultyLevel
    focus_skill: Optional[str] = None
    criterion_scores: InterviewRubricScores
    overall_score: float = Field(..., ge=0.0, le=100.0)
    explanation: str
    strengths: list[str] = Field(default_factory=list)
    improvement_suggestions: list[str] = Field(default_factory=list)
    model_answer_outline: list[str] = Field(default_factory=list)
    follow_up_question: str
    next_difficulty: DifficultyLevel
    skill_verification_status: SkillVerificationStatus
    improvement_trend: dict[str, Any] = Field(default_factory=dict)
    subjective_grading_disclaimer: str
    profile_updates: ProfileUpdate = Field(default_factory=ProfileUpdate)


# ---------------------------------------------------------------------------
# Module 6: AI Admission Assistant
# ---------------------------------------------------------------------------


class AdmissionQuestionInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    question: str = Field(..., min_length=1)
    language: str = Field(default="en", min_length=2, max_length=10)
    program_filter: Optional[str] = None
    top_k: int = Field(default=3, ge=1, le=10)


class AdmissionCitation(BaseModel):
    document_id: str
    title: str
    source_ref: str
    section: str
    excerpt: str
    version: str
    verification_status: str
    relevance_score: float = Field(..., ge=0.0, le=1.0)


class AdmissionAnswerOutput(BaseModel):
    answer: str
    citations: list[AdmissionCitation] = Field(default_factory=list)
    grounded: bool
    confidence: float = Field(..., ge=0.0, le=1.0)
    language: str = "en"
    advisory_disclaimer: str


class EligibilityCheckInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    program: str = Field(..., min_length=1)
    qualification: Optional[str] = None
    marks_percentage: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    subjects: list[str] = Field(default_factory=list)
    entrance_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    category_relaxation_applicable: bool = False


class EligibilityCheckOutput(BaseModel):
    program: str
    eligibility_status: Literal[
        "eligible",
        "not_eligible",
        "needs_manual_review",
        "missing_information",
    ]
    missing_fields: list[str] = Field(default_factory=list)
    rule_checks: list[dict[str, Any]] = Field(default_factory=list)
    rule_explanation: str
    source_document_id: Optional[str] = None
    advisory_disclaimer: str
