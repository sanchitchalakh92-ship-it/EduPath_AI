"""Tests for Module 6: AI Admission Assistant (RAG + Eligibility Checker)."""

from __future__ import annotations

import pytest

from ai_engine.admission import (
    NO_ANSWER_FALLBACK,
    answer_admission_question,
    check_admission_eligibility,
)
from ai_engine.llm_client import LLMClient, LLMCallResult


def test_admission_relevant_faq_returns_citations() -> None:
    res = answer_admission_question(
        {"question": "What are the tuition fees for B.Tech CSE and scholarships?"}
    )
    assert res["status"] == "success"
    data = res["data"]
    assert data["grounded"] is True
    assert len(data["citations"]) >= 1
    assert any(c["document_id"] in {"ADM_DOC_003", "ADM_DOC_005"} for c in data["citations"])


def test_admission_irrelevant_question_returns_safe_fallback() -> None:
    res = answer_admission_question(
        {"question": "What is the campus swimming pool temperature on Mars?"}
    )
    assert res["status"] == "success"
    assert res["data"]["grounded"] is False
    assert res["data"]["citations"] == []
    assert res["data"]["answer"] == NO_ANSWER_FALLBACK


def test_admission_multilingual_query_grounds_in_kb() -> None:
    res = answer_admission_question(
        {"question": "B.Tech CSE की फीस और छात्रवृत्ति क्या है?", "language": "hi"}
    )
    assert res["status"] == "success"
    assert res["data"]["grounded"] is True
    assert len(res["data"]["citations"]) >= 1


def test_admission_missing_citations_from_llm_triggers_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AI_OFFLINE_MODE", "false")

    def fake_gen(self, **kwargs):
        return LLMCallResult(
            success=True,
            data={"answer": "Invented doc", "cited_document_ids": ["FAKE_DOC_999"], "grounded": True},
            used_fallback=False,
            source="llm",
            warnings=[],
        )

    monkeypatch.setattr(LLMClient, "generate_structured", fake_gen)
    res = answer_admission_question({"question": "What is the application deadline?"})
    assert res["status"] == "fallback"
    assert res["source"] == "rule_based"
    assert all(c["document_id"] != "FAKE_DOC_999" for c in res["data"]["citations"])


def test_eligibility_checker_deterministic_states() -> None:
    eligible = check_admission_eligibility(
        {
            "program": "B.Tech CSE",
            "qualification": "10+2",
            "marks_percentage": 78,
            "subjects": ["Physics", "Chemistry", "Mathematics"],
            "entrance_score": 65,
        }
    )
    assert eligible["data"]["eligibility_status"] == "eligible"

    not_eligible = check_admission_eligibility(
        {
            "program": "B.Tech CSE",
            "qualification": "10+2",
            "marks_percentage": 52,
            "subjects": ["Physics", "Chemistry", "Biology"],
            "entrance_score": 60,
        }
    )
    assert not_eligible["data"]["eligibility_status"] == "not_eligible"

    missing = check_admission_eligibility({"program": "B.Tech CSE", "qualification": "10+2"})
    assert missing["data"]["eligibility_status"] == "missing_information"
    assert "marks_percentage" in missing["data"]["missing_fields"]

    unknown = check_admission_eligibility(
        {"program": "PhD Quantum Robotics", "qualification": "M.Tech", "marks_percentage": 80, "subjects": ["Physics"]}
    )
    assert unknown["data"]["eligibility_status"] == "needs_manual_review"
