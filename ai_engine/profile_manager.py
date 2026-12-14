"""Shared student intelligence profile validation and non-destructive update builder."""

from __future__ import annotations

from typing import Any, Optional

from ai_engine.common import strip_protected_attributes
from ai_engine.schemas import ProfileUpdate, SkillVerificationStatus, StudentContext


def parse_student_context(raw: Any) -> StudentContext:
    """Validate incoming student context (dict or StudentContext) while stripping protected PII."""
    if isinstance(raw, StudentContext):
        return raw
    if not isinstance(raw, dict):
        raise ValueError("student_context must be a JSON object.")
    cleaned = strip_protected_attributes(raw)
    if "student_context" in cleaned and isinstance(cleaned["student_context"], dict):
        cleaned = strip_protected_attributes(cleaned["student_context"])
    return StudentContext.model_validate(cleaned)


def build_profile_update(
    student: StudentContext,
    *,
    claimed_skills_add: Optional[list[str]] = None,
    verified_skills_add: Optional[list[str]] = None,
    skill_verification_updates: Optional[dict[str, SkillVerificationStatus]] = None,
    weak_subjects_suggested: Optional[list[str]] = None,
    target_role_suggested: Optional[str] = None,
    risk_level_advisory: Optional[str] = None,
    resume_score_suggested: Optional[float] = None,
    interview_score_suggested: Optional[float] = None,
    learning_priorities: Optional[list[str]] = None,
    notes: Optional[list[str]] = None,
) -> ProfileUpdate:
    """Create a non-destructive ProfileUpdate suggestion for Laptop 2 to persist."""
    existing_skills_lower = {s.lower() for s in student.skills}
    existing_verified_lower = {s.lower() for s in student.verified_skills}

    new_claimed = [
        s for s in (claimed_skills_add or []) if s.lower() not in existing_skills_lower
    ]
    new_verified = [
        s for s in (verified_skills_add or []) if s.lower() not in existing_verified_lower
    ]

    return ProfileUpdate(
        claimed_skills_add=list(dict.fromkeys(new_claimed)),
        verified_skills_add=list(dict.fromkeys(new_verified)),
        skill_verification_updates=skill_verification_updates or {},
        weak_subjects_suggested=list(dict.fromkeys(weak_subjects_suggested or [])),
        target_role_suggested=target_role_suggested,
        risk_level_advisory=risk_level_advisory,  # type: ignore[arg-type]
        resume_score_suggested=resume_score_suggested,
        interview_score_suggested=interview_score_suggested,
        learning_priorities=list(dict.fromkeys(learning_priorities or [])),
        notes=notes or [],
    )


def merge_profile_update_preview(
    student: StudentContext, update: ProfileUpdate
) -> StudentContext:
    """Return a NEW StudentContext with suggested updates applied (never mutates original)."""
    data = student.model_dump()
    skills = list(data["skills"])
    for skill in update.claimed_skills_add:
        if skill.lower() not in {s.lower() for s in skills}:
            skills.append(skill)

    verified = list(data["verified_skills"])
    for skill in update.verified_skills_add:
        if skill.lower() not in {s.lower() for s in verified}:
            verified.append(skill)

    verifications = dict(data["skill_verifications"])
    verifications.update(update.skill_verification_updates)

    weak_subjects = list(data["weak_subjects"])
    for subj in update.weak_subjects_suggested:
        if subj.lower() not in {w.lower() for w in weak_subjects}:
            weak_subjects.append(subj)

    data["skills"] = skills
    data["verified_skills"] = verified
    data["skill_verifications"] = verifications
    data["weak_subjects"] = weak_subjects
    if update.target_role_suggested and not data.get("target_role"):
        data["target_role"] = update.target_role_suggested
    if update.risk_level_advisory:
        data["risk_level"] = update.risk_level_advisory
    if update.resume_score_suggested is not None:
        data["resume_score"] = update.resume_score_suggested
    if update.interview_score_suggested is not None:
        data["interview_score"] = update.interview_score_suggested

    return StudentContext.model_validate(data)
