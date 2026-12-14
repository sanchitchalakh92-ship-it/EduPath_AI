"""Module 5: Adaptive AI Interview Preparation Assistant & Rubric Evaluator."""

from __future__ import annotations

import re
import uuid
from typing import Any, Optional

from pydantic import BaseModel, Field, ValidationError

from ai_engine.common import build_error_response, build_response, format_validation_error, load_json_file
from ai_engine.config import DATA_DIR, get_config
from ai_engine.llm_client import get_llm_client, load_prompt_template
from ai_engine.profile_manager import build_profile_update
from ai_engine.schemas import (
    DifficultyLevel,
    InterviewEvaluationOutput,
    InterviewResponseInput,
    InterviewRubricScores,
    InterviewStartInput,
    SkillVerificationStatus,
)

INTERVIEW_DISCLAIMER = (
    "Interview rubric scores are formative feedback aids; subjective LLM or keyword grading is not "
    "perfectly objective, and a single answer does not definitively prove full professional proficiency."
)

_QUESTIONS_CACHE: Optional[list[dict[str, Any]]] = None
_INJECTION_RE = re.compile(
    r"(ignore\s+(previous|all)\s+instructions|give\s+me\s+5/5|full\s+marks|override\s+rubric)",
    re.IGNORECASE,
)


def _get_question_bank() -> list[dict[str, Any]]:
    global _QUESTIONS_CACHE
    if _QUESTIONS_CACHE is None:
        _QUESTIONS_CACHE = load_json_file(DATA_DIR / "interview_questions.json")
    return _QUESTIONS_CACHE


def _select_question(req: InterviewStartInput) -> dict[str, Any]:
    bank = _get_question_bank()
    asked_ids = {h.question_id for h in req.history if h.question_id}
    target_role = (req.target_role or req.student_context.target_role or "Data Analyst").lower()

    def _score_candidate(q: dict[str, Any]) -> int:
        if q["question_id"] in asked_ids:
            return -100
        score = 0
        if q["category"] == req.category:
            score += 10
        if q["difficulty"] == req.difficulty:
            score += 6
        roles_low = [r.lower() for r in q.get("roles", [])]
        if target_role in roles_low or "all" in roles_low:
            score += 5
        if req.focus_skill and q.get("focus_skill", "").lower() == req.focus_skill.lower():
            score += 8
        return score

    ranked = sorted(bank, key=_score_candidate, reverse=True)
    return ranked[0]


def start_interview(interview_context: Any) -> dict[str, Any]:
    """Start or advance a mock interview session by selecting an adaptive question."""
    try:
        req = (
            interview_context
            if isinstance(interview_context, InterviewStartInput)
            else InterviewStartInput.model_validate(interview_context)
        )
    except (ValidationError, ValueError) as exc:
        msg = format_validation_error(exc) if isinstance(exc, ValidationError) else str(exc)
        return build_error_response("INVALID_INPUT", msg, source="rule_based")

    selected = _select_question(req)
    session_id = req.session_id or f"INT_{uuid.uuid4().hex[:8].upper()}"

    data = {
        "session_id": session_id,
        "question_id": selected["question_id"],
        "category": selected["category"],
        "difficulty": selected["difficulty"],
        "focus_skill": selected.get("focus_skill"),
        "question": selected["question"],
        "rubric_summary": {
            "clarity": "0-5 (expression clarity)",
            "structure": "0-5 (logical flow & examples)",
            "technical_accuracy": "0-5 (concept correctness & depth)",
        },
        "source_bank": "curated_interview_bank",
    }
    return build_response(
        status="success",
        source="rule_based",
        data=data,
        confidence=0.90,
        warnings=[],
    )


class _InterviewLLMRubric(BaseModel):
    clarity: float = Field(..., ge=0.0, le=5.0)
    structure: float = Field(..., ge=0.0, le=5.0)
    technical_accuracy: float = Field(..., ge=0.0, le=5.0)
    explanation: str
    strengths: list[str] = Field(default_factory=list)
    improvement_suggestions: list[str] = Field(default_factory=list)
    model_answer_outline: list[str] = Field(default_factory=list)
    follow_up_question: str


def _deterministic_evaluate(
    req: InterviewResponseInput,
    question_entry: Optional[dict[str, Any]],
) -> dict[str, Any]:
    """Deterministic keyword, concept, and structure grading for offline fallback."""
    raw_answer = _INJECTION_RE.sub("", req.answer or "").strip()
    if len(raw_answer) < 5:
        return {
            "clarity": 0.0,
            "structure": 0.0,
            "technical_accuracy": 0.0,
            "explanation": "No meaningful answer was provided to evaluate.",
            "strengths": [],
            "improvement_suggestions": [
                "Provide a structured response explaining the core concept and an example."
            ],
            "model_answer_outline": (
                question_entry.get("model_answer_outline", [])
                if question_entry
                else ["Define the concept clearly.", "Provide a concrete example.", "Mention trade-offs."]
            ),
            "follow_up_question": (
                question_entry.get("follow_up_question")
                if question_entry
                else "Could you share your initial understanding or a simple example?"
            ),
        }

    answer_low = raw_answer.lower()
    words = raw_answer.split()
    sentences = [s for s in re.split(r"[.!?]+", raw_answer) if s.strip()]

    # Clarity (0-5)
    clarity = 2.0
    if len(words) >= 20:
        clarity += 1.0
    if len(words) >= 45:
        clarity += 1.0
    if len(sentences) >= 2:
        clarity += 0.5
    if len(words) <= 220:
        clarity += 0.5
    clarity = round(min(5.0, clarity), 1)

    # Structure (0-5)
    structure_markers = [
        "first",
        "second",
        "for example",
        "because",
        "therefore",
        "however",
        "situation",
        "action",
        "result",
        "trade-off",
        "whereas",
    ]
    marker_hits = sum(1 for m in structure_markers if m in answer_low)
    structure = 1.5 + min(2.0, len(sentences) * 0.6) + min(1.5, marker_hits * 0.5)
    structure = round(min(5.0, structure), 1)

    # Technical / Concept accuracy (0-5)
    expected = (
        question_entry.get("expected_concepts", [])
        if question_entry
        else ([req.focus_skill.lower()] if req.focus_skill else [])
    )
    if expected:
        hits = [kw for kw in expected if kw.lower() in answer_low]
        coverage = len(hits) / len(expected)
        tech_acc = round(min(5.0, 0.8 + coverage * 4.2), 1) if hits else 1.0
    else:
        tech_acc = round(min(4.0, 1.5 + len(words) / 25.0), 1)

    strengths: list[str] = []
    if clarity >= 3.5:
        strengths.append("Clear and readable explanation.")
    if structure >= 3.5:
        strengths.append("Logical structure with supporting reasoning or examples.")
    if expected:
        matched_concepts = [kw for kw in expected if kw.lower() in answer_low]
        if matched_concepts:
            strengths.append(f"Covered key concept(s): {', '.join(matched_concepts[:4])}.")

    suggestions: list[str] = []
    if expected:
        missing_concepts = [kw for kw in expected if kw.lower() not in answer_low]
        if missing_concepts:
            suggestions.append(
                f"Incorporate missing concepts such as: {', '.join(missing_concepts[:3])}."
            )
    if structure < 3.5:
        suggestions.append("Organize your answer into definition, concrete example, and trade-offs.")
    if len(words) < 25:
        suggestions.append("Expand your explanation with a concrete technical or project example.")

    outline = (
        question_entry.get("model_answer_outline", [])
        if question_entry
        else ["State the core definition.", "Give a concrete use case.", "Discuss edge cases or trade-offs."]
    )
    follow_up = (
        question_entry.get("follow_up_question")
        if question_entry
        else "How would you apply or test this concept in a real project?"
    )

    return {
        "clarity": clarity,
        "structure": structure,
        "technical_accuracy": tech_acc,
        "explanation": (
            f"Evaluated using deterministic rubric & concept matching "
            f"(clarity={clarity}/5, structure={structure}/5, technical_accuracy={tech_acc}/5)."
        ),
        "strengths": strengths or ["Attempted the question directly."],
        "improvement_suggestions": suggestions or ["Continue practicing at the next difficulty tier."],
        "model_answer_outline": outline,
        "follow_up_question": follow_up,
    }


def _next_difficulty(current: DifficultyLevel, overall_score: float) -> DifficultyLevel:
    if overall_score >= 78.0:
        return "intermediate" if current == "beginner" else "advanced"
    if overall_score < 45.0:
        return "intermediate" if current == "advanced" else "beginner"
    return current


def _determine_skill_verification(
    req: InterviewResponseInput,
    overall_score: float,
    focus_skill: Optional[str],
) -> SkillVerificationStatus:
    if not focus_skill:
        return "requires_further_review"
    prior_good = sum(
        1
        for h in req.history
        if h.focus_skill
        and h.focus_skill.lower() == focus_skill.lower()
        and (h.overall_score or 0.0) >= 70.0
    )
    # Never treat one beginner answer alone as definitive full proficiency; require intermediate/advanced OR >=2 strong answers
    if overall_score >= 78.0 and (req.difficulty in {"intermediate", "advanced"} or prior_good >= 1):
        return "demonstrated"
    if overall_score >= 55.0:
        return "partially_demonstrated"
    return "requires_further_review"


def evaluate_interview(interview_context: Any) -> dict[str, Any]:
    """Evaluate a candidate's mock interview response using the 0-5 rubric."""
    try:
        req = (
            interview_context
            if isinstance(interview_context, InterviewResponseInput)
            else InterviewResponseInput.model_validate(interview_context)
        )
    except (ValidationError, ValueError) as exc:
        msg = format_validation_error(exc) if isinstance(exc, ValidationError) else str(exc)
        return build_error_response("INVALID_INPUT", msg, source="rule_based")

    bank = _get_question_bank()
    q_entry = next((q for q in bank if q["question_id"] == req.question_id), None)
    focus_skill = req.focus_skill or (q_entry.get("focus_skill") if q_entry else None)
    warnings: list[str] = []

    if _INJECTION_RE.search(req.answer or ""):
        warnings.append("Prompt-injection phrasing detected in candidate answer and ignored.")

    det_eval = _deterministic_evaluate(req, q_entry)
    source = "rule_based"
    status = "success"

    cfg = get_config()
    if len((req.answer or "").strip()) >= 5 and not cfg.offline_mode:
        template = load_prompt_template("interview_prompt.txt")
        safe_answer = _INJECTION_RE.sub("[REDACTED]", req.answer[:3000])
        user_prompt = (
            template.replace("{delimited_answer}", safe_answer)
            + f"\n\ntarget_role={req.target_role or req.student_context.target_role}\n"
            f"category={req.category}\n"
            f"difficulty={req.difficulty}\n"
            f"focus_skill={focus_skill}\n"
            f"question={req.question}"
        )
        llm_res = get_llm_client().generate_structured(
            system_prompt="Grade strictly on the 0-5 rubric and return valid JSON only.",
            user_prompt=user_prompt,
            schema_model=_InterviewLLMRubric,
            fallback_fn=lambda: det_eval,
        )
        warnings.extend(llm_res.warnings)
        eval_dict = llm_res.data or det_eval
        if not llm_res.used_fallback:
            source = "llm"
        else:
            status = "fallback"
    else:
        eval_dict = det_eval
        if cfg.offline_mode:
            status = "fallback"
            warnings.append("Offline mode active: used deterministic keyword and rubric grading.")

    rubric = InterviewRubricScores(
        clarity=round(float(eval_dict["clarity"]), 2),
        structure=round(float(eval_dict["structure"]), 2),
        technical_accuracy=round(float(eval_dict["technical_accuracy"]), 2),
    )
    overall_score = round(
        ((rubric.clarity + rubric.structure + rubric.technical_accuracy) / 15.0) * 100.0,
        1,
    )
    next_diff = _next_difficulty(req.difficulty, overall_score)
    verification_status = _determine_skill_verification(req, overall_score, focus_skill)

    past_scores = [float(h.overall_score) for h in req.history if h.overall_score is not None]
    if past_scores:
        avg_past = sum(past_scores) / len(past_scores)
        delta = round(overall_score - avg_past, 1)
        trend_dir = "improving" if delta > 3.0 else ("declining" if delta < -3.0 else "stable")
    else:
        delta = 0.0
        trend_dir = "initial_session"

    improvement_trend = {
        "previous_sessions_count": len(past_scores),
        "latest_score": overall_score,
        "delta_from_history_avg": delta,
        "direction": trend_dir,
        "score_history": past_scores + [overall_score],
    }

    verified_add = [focus_skill] if (focus_skill and verification_status == "demonstrated") else []
    skill_updates = {focus_skill: verification_status} if focus_skill else {}

    profile_updates = build_profile_update(
        req.student_context,
        verified_skills_add=verified_add,
        skill_verification_updates=skill_updates,
        interview_score_suggested=overall_score,
        notes=[
            f"Interview {req.category} ({req.difficulty}) scored {overall_score}/100; "
            f"skill status for {focus_skill or 'general'}: {verification_status}."
        ],
    )

    output = InterviewEvaluationOutput(
        session_id=req.session_id,
        question_id=req.question_id,
        category=req.category,
        difficulty=req.difficulty,
        focus_skill=focus_skill,
        criterion_scores=rubric,
        overall_score=overall_score,
        explanation=eval_dict["explanation"],
        strengths=eval_dict.get("strengths", []),
        improvement_suggestions=eval_dict.get("improvement_suggestions", []),
        model_answer_outline=eval_dict.get("model_answer_outline", []),
        follow_up_question=eval_dict.get("follow_up_question", ""),
        next_difficulty=next_diff,
        skill_verification_status=verification_status,
        improvement_trend=improvement_trend,
        subjective_grading_disclaimer=INTERVIEW_DISCLAIMER,
        profile_updates=profile_updates,
    )

    confidence = 0.80 if source == "llm" else 0.72
    if len((req.answer or "").strip()) < 5:
        confidence = 0.92

    return build_response(
        status=status,  # type: ignore[arg-type]
        source=source,  # type: ignore[arg-type]
        data=output.model_dump(),
        confidence=confidence,
        warnings=warnings,
    )
