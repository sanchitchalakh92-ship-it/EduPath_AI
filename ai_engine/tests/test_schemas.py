"""Tests for Pydantic schemas, strict validation, and non-destructive profile updates."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from ai_engine.common import build_response, redact_pii
from ai_engine.profile_manager import (
    build_profile_update,
    merge_profile_update_preview,
    parse_student_context,
)
from ai_engine.schemas import StandardResponse, StudentContext


def test_student_context_valid(sample_student: dict) -> None:
    ctx = StudentContext.model_validate(sample_student)
    assert ctx.student_id == "STU_001"
    assert ctx.academic.attendance_percentage == 72


@pytest.mark.parametrize(
    "bad_patch",
    [
        {"student_id": "   "},
        {"academic": {"attendance_percentage": 120}},
        {"academic": {"attendance_percentage": -5}},
        {"academic": {"study_hours_per_week": -2}},
        {"academic": {"internal_marks": {"math": 105}}},
        {"resume_score": 101},
        {"interview_score": -1},
    ],
)
def test_student_context_rejects_invalid_values(sample_student: dict, bad_patch: dict) -> None:
    payload = dict(sample_student)
    payload.update(bad_patch)
    with pytest.raises(ValidationError):
        StudentContext.model_validate(payload)


def test_standard_response_envelope_forbids_extra_fields() -> None:
    env = build_response(status="success", source="ml", data={"ok": True}, confidence=0.88)
    validated = StandardResponse.model_validate(env)
    assert validated.status == "success"
    assert validated.source == "ml"
    assert validated.confidence == 0.88

    with pytest.raises(ValidationError):
        StandardResponse.model_validate({**env, "unexpected_field": 123})


def test_profile_manager_strips_protected_attrs_and_preserves_history(sample_student: dict) -> None:
    noisy = {
        **sample_student,
        "gender": "female",
        "email": "student@example.com",
        "college_prestige": "Tier 1",
    }
    parsed = parse_student_context(noisy)
    update = build_profile_update(
        parsed,
        claimed_skills_add=["SQL", "Python"],  # Python already in skills
        verified_skills_add=["SQL"],
    )
    assert update.claimed_skills_add == ["SQL"]
    assert update.verified_skills_add == ["SQL"]

    merged = merge_profile_update_preview(parsed, update)
    assert "SQL" in merged.skills
    assert "SQL" not in parsed.skills  # original not mutated


def test_redact_pii() -> None:
    raw = "Contact jane.doe@college.edu or +91 9876543210 for details."
    scrubbed = redact_pii(raw)
    assert "jane.doe@college.edu" not in scrubbed
    assert "9876543210" not in scrubbed
