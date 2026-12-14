"""Tests for Module 1: Student Performance Prediction & What-If Simulator."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ai_engine.config import DATA_DIR
from ai_engine.predict import predict_risk, reset_model_cache, simulate_risk_change


def test_predict_risk_valid_student(sample_student: dict) -> None:
    res = predict_risk(sample_student)
    assert res["status"] == "success"
    assert res["source"] == "ml"
    data = res["data"]
    assert 0.0 <= data["risk_score"] <= 100.0
    assert data["risk_level"] in {"low", "medium", "high"}
    assert len(data["reasons"]) >= 1
    assert "advisory_disclaimer" in data


def test_predict_risk_high_risk_flags_human_review(at_risk_student: dict) -> None:
    res = predict_risk(at_risk_student)
    assert res["status"] == "success"
    assert res["data"]["risk_level"] in {"medium", "high"}
    if res["data"]["risk_level"] == "high":
        assert res["data"]["human_review_required"] is True


def test_predict_risk_missing_features_and_low_confidence() -> None:
    sparse_student = {
        "student_id": "STU_SPARSE",
        "academic": {"attendance_percentage": 68.0},
    }
    res = predict_risk(sparse_student)
    assert res["status"] == "success"
    assert res["data"]["human_review_required"] is True
    assert len(res["warnings"]) >= 1


def test_predict_risk_all_missing_uses_fallback() -> None:
    empty_acad = {"student_id": "STU_EMPTY", "academic": {}}
    res = predict_risk(empty_acad)
    assert res["status"] == "fallback"
    assert res["source"] == "rule_based"
    assert res["data"]["human_review_required"] is True


def test_predict_risk_missing_model_artifact_fallback(sample_student: dict, tmp_path: Path) -> None:
    reset_model_cache()
    res = predict_risk(sample_student, model_path=tmp_path / "nonexistent.joblib")
    assert res["status"] == "fallback"
    assert res["source"] == "rule_based"
    assert "not found" in res["warnings"][0].lower()
    reset_model_cache()


def test_predict_risk_out_of_range_rejected(sample_student: dict) -> None:
    bad = {**sample_student, "academic": {**sample_student["academic"], "attendance_percentage": 140}}
    res = predict_risk(bad)
    assert res["status"] == "error"
    assert res["error"]["code"] == "INVALID_INPUT"


def test_synthetic_dataset_has_class_imbalance_and_missingness() -> None:
    df = pd.read_csv(DATA_DIR / "student_performance.csv")
    prev = df["at_risk"].mean()
    assert 0.10 <= prev <= 0.40
    assert df["is_synthetic"].all()
    assert df.isna().sum().sum() > 0


def test_what_if_simulation_reduces_risk_when_improving_metrics(at_risk_student: dict) -> None:
    sim = simulate_risk_change(
        at_risk_student,
        {
            "attendance_percentage": 92,
            "study_hours_per_week": 16,
            "assignment_completion": 95,
        },
    )
    assert sim["status"] == "success"
    assert sim["data"]["is_hypothetical_simulation"] is True
    assert sim["data"]["simulated_risk_score"] < sim["data"]["original_risk_score"]
    assert sim["data"]["risk_difference"] < 0
