"""Module 3: Hybrid Career Recommendation Engine & Career Readiness Scorer."""

from __future__ import annotations

from typing import Any, Optional

import numpy as np
from pydantic import BaseModel, Field, ValidationError

from ai_engine.common import (
    anonymize_student_context,
    build_error_response,
    build_response,
    format_validation_error,
    load_json_file,
)
from ai_engine.config import DATA_DIR, get_config
from ai_engine.llm_client import get_llm_client, load_prompt_template
from ai_engine.profile_manager import build_profile_update, parse_student_context
from ai_engine.resume import normalize_skill_name
from ai_engine.schemas import (
    CareerRecommendationInput,
    CareerRecommendationOutput,
    RoleMatchItem,
    StretchRoleItem,
    StudentContext,
)

CAREER_DISCLAIMER = (
    "Career recommendations and readiness scores are advisory decision-support estimates based on "
    "current skills, academic metrics, and stated interests; they do not guarantee employment or placement."
)

DEFAULT_WEIGHTS = {"skill": 0.50, "academic": 0.25, "interest": 0.25}

_ROLES_CACHE: Optional[list[dict[str, Any]]] = None


def _get_roles() -> list[dict[str, Any]]:
    global _ROLES_CACHE
    if _ROLES_CACHE is None:
        _ROLES_CACHE = load_json_file(DATA_DIR / "role_skills.json")
    return _ROLES_CACHE


def _validate_weights(weights: Optional[dict[str, float]]) -> dict[str, float]:
    if not weights:
        return dict(DEFAULT_WEIGHTS)
    merged = {
        "skill": float(weights.get("skill", DEFAULT_WEIGHTS["skill"])),
        "academic": float(weights.get("academic", DEFAULT_WEIGHTS["academic"])),
        "interest": float(weights.get("interest", DEFAULT_WEIGHTS["interest"])),
    }
    if any(v < 0 for v in merged.values()):
        raise ValueError("Recommendation weights cannot be negative.")
    total = sum(merged.values())
    if total <= 0:
        raise ValueError("Sum of recommendation weights must be greater than zero.")
    return {k: v / total for k, v in merged.items()}


def _score_role_for_student(
    student: StudentContext,
    role: dict[str, Any],
    weights: dict[str, float],
) -> tuple[float, float, float, float, list[str], list[str], list[str]]:
    claimed_norm = {normalize_skill_name(s).lower() for s in student.skills}
    verified_norm = {normalize_skill_name(s).lower() for s in student.verified_skills}
    all_student_skills = claimed_norm | verified_norm

    required = list(role.get("required_skills", []))
    nice = list(role.get("nice_to_have_skills", []))
    skill_weights = role.get("skill_weights", {})

    matched: list[str] = []
    gaps: list[str] = []
    req_earned = 0.0
    req_total = 0.0
    for skill in required:
        w = float(skill_weights.get(skill, 1.0))
        req_total += w
        s_low = skill.lower()
        if s_low in verified_norm:
            req_earned += w * 1.0
            matched.append(skill)
        elif s_low in all_student_skills:
            # Verified skills earn full weight; claimed-only earn 0.85
            req_earned += w * 0.85
            matched.append(skill)
        else:
            gaps.append(skill)

    nice_earned = 0.0
    nice_total = float(len(nice)) if nice else 1.0
    for skill in nice:
        if skill.lower() in all_student_skills:
            nice_earned += 1.0
            if skill not in matched:
                matched.append(skill)

    req_ratio = req_earned / max(1e-6, req_total)
    nice_ratio = (nice_earned / nice_total) if nice else req_ratio
    skill_score = min(100.0, (0.80 * req_ratio + 0.20 * nice_ratio) * 100.0)

    # Academic fit
    marks_map = {k.lower(): float(v) for k, v in student.academic.internal_marks.items()}
    acad_rel = role.get("academic_relevance", {})
    if marks_map and acad_rel:
        weighted_sum = 0.0
        rel_total = 0.0
        fallback_avg = float(np.mean(list(marks_map.values())))
        for subj, rel_w in acad_rel.items():
            subj_score = marks_map.get(subj.lower(), fallback_avg)
            weighted_sum += subj_score * float(rel_w)
            rel_total += float(rel_w)
        academic_score = weighted_sum / max(1e-6, rel_total)
    elif marks_map:
        academic_score = float(np.mean(list(marks_map.values())))
    elif student.academic.previous_performance is not None:
        academic_score = float(student.academic.previous_performance)
    else:
        academic_score = 50.0  # neutral prior when academic marks are missing

    # Interest fit
    student_interests = [i.strip().lower() for i in student.interests if i.strip()]
    role_tags = [t.lower() for t in role.get("interest_tags", [])]
    role_desc = role.get("role_description", "").lower()
    role_name_low = role["role_name"].lower()
    if student_interests:
        hits = 0.0
        for interest in student_interests:
            tokens = [tok for tok in interest.split() if len(tok) > 2]
            if (
                any(interest in tag or tag in interest for tag in role_tags)
                or interest in role_name_low
                or any(tok in role_desc or any(tok in tag for tag in role_tags) for tok in tokens)
            ):
                hits += 1.0
        interest_score = min(100.0, (hits / len(student_interests)) * 100.0)
    else:
        interest_score = 50.0

    # Mild bonus alignment from resume/interview quality (does not override skill match)
    overall = (
        weights["skill"] * skill_score
        + weights["academic"] * academic_score
        + weights["interest"] * interest_score
    )

    strengths: list[str] = []
    if matched:
        strengths.append(f"Matches {len(matched)} relevant skill(s): {', '.join(matched[:4])}")
    if academic_score >= 70.0 and marks_map:
        strengths.append(f"Strong academic fit ({academic_score:.0f}/100)")
    if interest_score >= 65.0 and student_interests:
        strengths.append("Aligns closely with stated interests")

    return (
        round(overall, 1),
        round(skill_score, 1),
        round(academic_score, 1),
        round(interest_score, 1),
        matched,
        gaps,
        strengths,
    )


class _CareerLLMNotes(BaseModel):
    role_explanations: dict[str, str] = Field(default_factory=dict)
    stretch_explanation: str = ""


def recommend_career(career_context: Any) -> dict[str, Any]:
    """Recommend ranked career roles plus one constructive stretch role."""
    try:
        if isinstance(career_context, CareerRecommendationInput):
            req = career_context
        elif isinstance(career_context, StudentContext):
            req = CareerRecommendationInput(student_context=career_context)
        elif isinstance(career_context, dict) and "student_context" in career_context:
            req = CareerRecommendationInput.model_validate(career_context)
        else:
            student = parse_student_context(career_context)
            req = CareerRecommendationInput(student_context=student)
        weights = _validate_weights(req.weights)
    except (ValidationError, ValueError) as exc:
        msg = format_validation_error(exc) if isinstance(exc, ValidationError) else str(exc)
        return build_error_response("INVALID_INPUT", msg, source="rule_based")

    student = req.student_context
    all_roles = _get_roles()

    if req.strict_role_filter:
        filter_lower = {r.strip().lower() for r in req.strict_role_filter}
        roles = [r for r in all_roles if r["role_name"].lower() in filter_lower]
        if not roles:
            return build_error_response(
                "UNKNOWN_ROLE",
                f"None of the requested roles exist in the role catalog: {req.strict_role_filter}",
                source="rule_based",
            )
    else:
        roles = all_roles

    missing_info: list[str] = []
    if not student.skills and not student.verified_skills:
        missing_info.append("skills")
    if not student.academic.internal_marks and student.academic.previous_performance is None:
        missing_info.append("academic_marks")
    if not student.interests:
        missing_info.append("interests")
    if student.resume_score is None:
        missing_info.append("resume_score")

    provisional = len(missing_info) >= 2
    confidence = round(max(0.38, 0.90 - 0.13 * len(missing_info)), 4)

    scored_roles: list[tuple[dict[str, Any], tuple[Any, ...]]] = []
    for role in roles:
        metrics = _score_role_for_student(student, role, weights)
        scored_roles.append((role, metrics))

    scored_roles.sort(key=lambda item: item[1][0], reverse=True)

    recommendations: list[RoleMatchItem] = []
    for role, metrics in scored_roles[: req.top_k]:
        overall, sk, ac, it, matched, gaps, strengths = metrics
        next_step = (
            f"Prioritize learning {gaps[0]} and complete a verified project or mock interview."
            if gaps
            else f"Verify your {role['role_name']} skills through an intermediate mock interview."
        )
        explanation = (
            f"Matched {len(matched)} role skill(s) ({sk:.0f}% skill match), "
            f"{ac:.0f}% academic alignment, and {it:.0f}% interest fit."
        )
        recommendations.append(
            RoleMatchItem(
                role_name=role["role_name"],
                match_percentage=overall,
                skill_match_score=sk,
                academic_fit_score=ac,
                interest_fit_score=it,
                matched_skills=matched,
                skill_gaps=gaps,
                strengths=strengths,
                explanation=explanation,
                suggested_next_step=next_step,
                source_reference=role.get("source_reference", "O*NET Reference"),
            )
        )

    # Stretch role: slightly beyond current skill set (2-5 missing required skills, outside top-1)
    top_names = {r.role_name for r in recommendations[:1]}
    stretch_candidate = None
    for role, metrics in scored_roles:
        if role["role_name"] in top_names:
            continue
        overall, sk, _, _, _, gaps, _ = metrics
        if 2 <= len(gaps) <= 5 and overall >= 30.0:
            stretch_candidate = (role, metrics)
            break
    if stretch_candidate is None and len(scored_roles) > 1:
        stretch_candidate = scored_roles[1]

    stretch_item: Optional[StretchRoleItem] = None
    if stretch_candidate is not None:
        s_role, s_metrics = stretch_candidate
        s_overall, _, _, _, _, s_gaps, _ = s_metrics
        stretch_item = StretchRoleItem(
            role_name=s_role["role_name"],
            match_percentage=s_overall,
            why_stretch=(
                f"{s_role['role_name']} builds naturally on your existing foundation while expanding "
                f"into {len(s_gaps)} additional core competency area(s)."
            ),
            missing_skills=s_gaps,
            what_to_learn_next=s_gaps[:3] if s_gaps else s_role.get("nice_to_have_skills", [])[:3],
        )

    warnings: list[str] = []
    if provisional:
        warnings.append(
            f"Profile is incomplete ({', '.join(missing_info)}); returning provisional career recommendations with lower confidence."
        )

    source = "rule_based"
    status = "success"
    cfg = get_config()
    if not cfg.offline_mode:
        template = load_prompt_template("career_prompt.txt")
        anon = anonymize_student_context(student.model_dump())
        user_prompt = (
            f"{template}\n\n"
            f"anonymized_student_profile={anon}\n"
            f"ranked_roles={[r.model_dump() for r in recommendations]}\n"
            f"stretch_role={stretch_item.model_dump() if stretch_item else None}\n"
            f"missing_information={missing_info}"
        )
        llm_res = get_llm_client().generate_structured(
            system_prompt="Provide concise grounded career explanations as valid JSON.",
            user_prompt=user_prompt,
            schema_model=_CareerLLMNotes,
            fallback_fn=lambda: {
                "role_explanations": {r.role_name: r.explanation for r in recommendations},
                "stretch_explanation": stretch_item.why_stretch if stretch_item else "",
            },
        )
        warnings.extend(llm_res.warnings)
        if llm_res.data and not llm_res.used_fallback:
            source = "llm"
            notes_map = llm_res.data.get("role_explanations", {})
            for rec in recommendations:
                if rec.role_name in notes_map and notes_map[rec.role_name]:
                    rec.explanation = notes_map[rec.role_name]
            if stretch_item and llm_res.data.get("stretch_explanation"):
                stretch_item.why_stretch = llm_res.data["stretch_explanation"]
        else:
            status = "fallback"

    top_role_name = recommendations[0].role_name if recommendations else None
    top_gaps = recommendations[0].skill_gaps if recommendations else []

    output = CareerRecommendationOutput(
        recommendations=recommendations,
        stretch_role=stretch_item,
        confidence=confidence,
        provisional=provisional,
        missing_information=missing_info,
        advisory_disclaimer=CAREER_DISCLAIMER,
        profile_updates=build_profile_update(
            student,
            target_role_suggested=top_role_name if not student.target_role else None,
            learning_priorities=top_gaps[:4],
            notes=[f"Top career match computed: {top_role_name} ({recommendations[0].match_percentage}%)" if top_role_name else "No matching role found."],
        ),
    )

    return build_response(
        status=status,  # type: ignore[arg-type]
        source=source,  # type: ignore[arg-type]
        data=output.model_dump(),
        confidence=confidence,
        warnings=warnings,
    )


def calculate_career_readiness(
    student_context: Any,
    *,
    historical_records: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Calculate composite career readiness across academics, skills, resume, and interviews."""
    try:
        if isinstance(student_context, dict) and "historical_records" in student_context and historical_records is None:
            historical_records = student_context.get("historical_records")
        student = parse_student_context(student_context)
    except (ValidationError, ValueError) as exc:
        msg = format_validation_error(exc) if isinstance(exc, ValidationError) else str(exc)
        return build_error_response("INVALID_INPUT", msg, source="rule_based")

    # Component weights (documented)
    base_weights = {"academic": 0.30, "skills": 0.30, "resume": 0.20, "interview": 0.20}
    components: dict[str, Optional[float]] = {}
    missing_notes: list[str] = []

    # Academic score
    ac = student.academic
    acad_signals: list[float] = []
    if ac.internal_marks:
        acad_signals.append(float(np.mean(list(ac.internal_marks.values()))))
    if ac.attendance_percentage is not None:
        acad_signals.append(float(ac.attendance_percentage))
    if ac.assignment_completion is not None:
        acad_signals.append(float(ac.assignment_completion))
    if ac.previous_performance is not None:
        acad_signals.append(float(ac.previous_performance))
    components["academic"] = round(float(np.mean(acad_signals)), 1) if acad_signals else None
    if components["academic"] is None:
        missing_notes.append("Academic performance metrics are missing; excluded from weighted average.")

    # Skill coverage vs target role (or general skill breadth if target role unset)
    roles = _get_roles()
    target = next(
        (r for r in roles if student.target_role and r["role_name"].lower() == student.target_role.lower()),
        None,
    )
    claimed_norm = {normalize_skill_name(s).lower() for s in student.skills}
    verified_norm = {normalize_skill_name(s).lower() for s in student.verified_skills}
    if target is not None:
        req_skills = target.get("required_skills", [])
        if req_skills:
            earned = sum(
                1.0 if s.lower() in verified_norm else (0.75 if s.lower() in claimed_norm else 0.0)
                for s in req_skills
            )
            components["skills"] = round((earned / len(req_skills)) * 100.0, 1)
        else:
            components["skills"] = 0.0
    elif claimed_norm or verified_norm:
        total_skills = len(claimed_norm | verified_norm)
        ver_bonus = len(verified_norm) * 5.0
        components["skills"] = round(min(100.0, total_skills * 12.0 + ver_bonus), 1)
    else:
        components["skills"] = None
        missing_notes.append("No skills recorded; skill readiness excluded from weighted average.")

    components["resume"] = round(float(student.resume_score), 1) if student.resume_score is not None else None
    if components["resume"] is None:
        missing_notes.append("Resume analysis has not been completed yet.")

    components["interview"] = round(float(student.interview_score), 1) if student.interview_score is not None else None
    if components["interview"] is None:
        missing_notes.append("Mock interview score is not yet available.")

    active = {k: v for k, v in components.items() if v is not None}
    if not active:
        overall = 0.0
        confidence = 0.30
    else:
        total_w = sum(base_weights[k] for k in active)
        overall = round(sum(active[k] * base_weights[k] for k in active) / total_w, 1)
        confidence = round(0.45 + 0.125 * len(active), 4)

    strengths = [
        f"Strong {k} readiness ({v:.0f}/100)" for k, v in active.items() if v >= 70.0
    ]
    improvement_areas = [
        f"Strengthen {k} score ({v:.0f}/100)" for k, v in active.items() if v < 65.0
    ] + [note for note in missing_notes]

    trend_info: dict[str, Any] = {"available": False, "direction": "unknown", "history": []}
    if historical_records:
        scores = [
            float(rec["overall_readiness_score"])
            for rec in historical_records
            if isinstance(rec, dict) and "overall_readiness_score" in rec
        ]
        if scores:
            delta = round(overall - scores[-1], 1)
            direction = "improving" if delta > 2.0 else ("declining" if delta < -2.0 else "stable")
            trend_info = {
                "available": True,
                "direction": direction,
                "delta_from_last": delta,
                "history": scores + [overall],
            }

    data = {
        "overall_readiness_score": overall,
        "component_scores": components,
        "weights_policy": base_weights,
        "strengths": strengths,
        "improvement_areas": improvement_areas,
        "readiness_trend": trend_info,
        "missing_data_notes": missing_notes,
        "advisory_disclaimer": CAREER_DISCLAIMER,
    }
    warnings = ["Readiness computed with partial profile data." ] if missing_notes else []
    return build_response(
        status="success",
        source="rule_based",
        data=data,
        confidence=confidence,
        warnings=warnings,
    )
