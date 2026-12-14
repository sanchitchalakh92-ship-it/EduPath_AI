"""End-to-end offline demo, fairness audit, mock alignment, and Laptop 2 contract tests."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

import ai_engine
from ai_engine.common import PROTECTED_ATTRIBUTES
from ai_engine.config import DATA_DIR, MOCK_DIR
from ai_engine.schemas import StandardResponse


def test_offline_end_to_end_pipeline(sample_student: dict, sample_pdf_file: Path) -> None:
    """Verify all 12 Laptop 2 interfaces run cleanly offline and return valid StandardResponse."""
    r1 = ai_engine.predict_risk(sample_student)
    r2 = ai_engine.simulate_risk_change(sample_student, {"attendance_percentage": 90})
    r3 = ai_engine.analyze_resume(
        {"student_context": sample_student, "target_role": "Data Analyst", "file_path": str(sample_pdf_file)}
    )
    r4 = ai_engine.recommend_career(sample_student)
    r5 = ai_engine.calculate_career_readiness(sample_student)
    r6 = ai_engine.generate_learning_path({"student_context": sample_student, "target_role": "Data Analyst"})
    r7 = ai_engine.replan_learning_path(sample_student, r6["data"], {"available_hours_per_week": 12})
    r8 = ai_engine.start_interview({"student_context": sample_student, "category": "technical"})
    r9 = ai_engine.evaluate_interview(
        {
            "student_context": sample_student,
            "session_id": r8["data"]["session_id"],
            "question_id": r8["data"]["question_id"],
            "question": r8["data"]["question"],
            "answer": "Lists are mutable while tuples are immutable and hashable.",
            "category": "technical",
            "difficulty": r8["data"]["difficulty"],
        }
    )
    r10 = ai_engine.answer_admission_question({"question": "What are the B.Tech CSE fees?"})
    r11 = ai_engine.check_admission_eligibility(
        {
            "program": "BCA",
            "qualification": "10+2",
            "marks_percentage": 68,
            "subjects": ["Mathematics", "English"],
        }
    )
    df = pd.read_csv(DATA_DIR / "student_performance.csv")
    r12 = ai_engine.run_fairness_audit(df, group_column=None)

    for resp in [r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12]:
        validated = StandardResponse.model_validate(resp)
        assert validated.status in {"success", "fallback"}
        assert validated.error is None


def test_fairness_audit_with_authorized_groups_and_privacy_exclusion() -> None:
    df = pd.read_csv(DATA_DIR / "student_performance.csv")
    unlabeled = ai_engine.run_fairness_audit(df, group_column=None)
    assert unlabeled["data"]["fairness_assessed"] is False
    assert unlabeled["data"]["protected_attributes_excluded_from_model"] is True

    # Ensure model features do not contain protected attributes
    for feat in unlabeled["data"]["model_feature_audit"]["model_features"]:
        assert feat.lower() not in PROTECTED_ATTRIBUTES

    # Audit with synthetic group column
    df["cohort"] = ["A" if i % 2 == 0 else "B" for i in range(len(df))]
    assessed = ai_engine.run_fairness_audit(df, group_column="cohort")
    assert assessed["data"]["fairness_assessed"] is True
    assert set(assessed["data"]["group_metrics"].keys()) == {"A", "B"}
    assert "recall_gap" in assessed["data"]["disparities"]


def test_mock_json_files_match_standard_response_contract() -> None:
    mock_files = [
        "risk_prediction.json",
        "resume_analysis.json",
        "career_recommendation.json",
        "learning_path.json",
        "interview.json",
        "admission_answer.json",
    ]
    for fname in mock_files:
        payload = json.loads((MOCK_DIR / fname).read_text(encoding="utf-8"))
        for key, val in payload.items():
            if key.startswith("_"):
                continue
            StandardResponse.model_validate(val)
