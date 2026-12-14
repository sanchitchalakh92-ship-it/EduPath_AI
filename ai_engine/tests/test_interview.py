"""Tests for Module 5: AI Interview Preparation Assistant."""

from __future__ import annotations

import pytest

from ai_engine.interview import evaluate_interview, start_interview


@pytest.mark.parametrize("category", ["technical", "hr", "behavioral"])
def test_start_interview_categories(sample_student: dict, category: str) -> None:
    res = start_interview(
        {
            "student_context": sample_student,
            "target_role": "Data Analyst",
            "category": category,
            "difficulty": "beginner",
        }
    )
    assert res["status"] == "success"
    assert res["data"]["category"] == category
    assert res["data"]["question"]


def test_evaluate_interview_empty_answer(sample_student: dict) -> None:
    res = evaluate_interview(
        {
            "student_context": sample_student,
            "session_id": "INT_001",
            "question_id": "TECH_SQL_BEG_01",
            "question": "Difference between INNER JOIN and LEFT JOIN?",
            "answer": "   ",
            "category": "technical",
            "difficulty": "beginner",
            "focus_skill": "SQL",
        }
    )
    assert res["status"] == "fallback"
    assert res["data"]["overall_score"] == 0.0
    assert res["data"]["skill_verification_status"] == "requires_further_review"


def test_evaluate_interview_strong_beginner_answer_does_not_auto_verify(
    sample_student: dict,
) -> None:
    strong_answer = (
        "First, an INNER JOIN returns only matching rows between both tables, whereas a LEFT JOIN "
        "returns all rows from the left table and fills unmatched right table columns with NULL. "
        "For example, joining students with enrollments via LEFT JOIN shows students with zero courses."
    )
    res = evaluate_interview(
        {
            "student_context": sample_student,
            "session_id": "INT_001",
            "question_id": "TECH_SQL_BEG_01",
            "question": "Difference between INNER JOIN and LEFT JOIN?",
            "answer": strong_answer,
            "category": "technical",
            "difficulty": "beginner",
            "focus_skill": "SQL",
        }
    )
    assert res["status"] == "fallback"
    assert res["source"] == "rule_based"
    assert res["data"]["overall_score"] >= 70.0
    # Single beginner answer should be partially_demonstrated, never full demonstrated proof
    assert res["data"]["skill_verification_status"] == "partially_demonstrated"
    assert res["data"]["follow_up_question"]


def test_evaluate_interview_intermediate_promotes_and_tracks_trend(
    sample_student: dict,
) -> None:
    ans = (
        "First, predicting at-risk students involves class imbalance, so accuracy is misleading because a "
        "majority-class baseline can look accurate while missing the minority class. "
        "Therefore, we must inspect precision, recall for the minority class, F1-score, and ROC-AUC. "
        "For example, reducing false negative errors is critical for early student support."
    )
    res = evaluate_interview(
        {
            "student_context": sample_student,
            "session_id": "INT_002",
            "question_id": "TECH_ML_INT_01",
            "question": "Why is accuracy misleading on imbalanced datasets?",
            "answer": ans,
            "category": "technical",
            "difficulty": "intermediate",
            "focus_skill": "Machine Learning",
            "history": [{"overall_score": 55.0}],
        }
    )
    assert res["data"]["skill_verification_status"] == "demonstrated"
    assert "Machine Learning" in res["data"]["profile_updates"]["verified_skills_add"]
    assert res["data"]["improvement_trend"]["direction"] == "improving"


def test_evaluate_interview_invalid_input(sample_student: dict) -> None:
    res = evaluate_interview({"student_context": sample_student, "session_id": ""})
    assert res["status"] == "error"
    assert res["error"]["code"] == "INVALID_INPUT"
