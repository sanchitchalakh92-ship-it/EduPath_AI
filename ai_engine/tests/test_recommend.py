"""Tests for Module 3: Career Recommendation Engine & Career Readiness."""

from __future__ import annotations

from ai_engine.recommend import calculate_career_readiness, recommend_career


def test_recommend_career_complete_profile(sample_student: dict) -> None:
    res = recommend_career({"student_context": sample_student, "top_k": 5})
    assert res["status"] == "success"
    data = res["data"]
    assert len(data["recommendations"]) == 5
    assert data["provisional"] is False
    assert data["confidence"] >= 0.85
    assert data["stretch_role"] is not None
    assert len(data["stretch_role"]["missing_skills"]) >= 1


def test_recommend_career_incomplete_profile_is_provisional() -> None:
    minimal = {"student_id": "STU_MIN", "academic": {}}
    res = recommend_career(minimal)
    assert res["status"] == "success"
    assert res["data"]["provisional"] is True
    assert res["confidence"] < 0.60
    assert len(res["data"]["missing_information"]) >= 3


def test_recommend_career_unknown_role_filter_error(sample_student: dict) -> None:
    res = recommend_career(
        {"student_context": sample_student, "strict_role_filter": ["Astronaut"]}
    )
    assert res["status"] == "error"
    assert res["error"]["code"] == "UNKNOWN_ROLE"


def test_calculate_career_readiness_with_history(sample_student: dict) -> None:
    res = calculate_career_readiness(
        sample_student,
        historical_records=[{"overall_readiness_score": 52.0}],
    )
    assert res["status"] == "success"
    data = res["data"]
    assert 0.0 <= data["overall_readiness_score"] <= 100.0
    assert data["readiness_trend"]["available"] is True
    assert data["readiness_trend"]["direction"] in {"improving", "stable", "declining"}
