"""EduPath AI — Unified Intelligence Engine Public API for Laptop 2 (Flask Backend)."""

from ai_engine.admission import answer_admission_question, check_admission_eligibility
from ai_engine.fairness_audit import run_fairness_audit
from ai_engine.interview import evaluate_interview, start_interview
from ai_engine.learning_path import generate_learning_path, replan_learning_path
from ai_engine.predict import predict_risk, simulate_risk_change
from ai_engine.recommend import calculate_career_readiness, recommend_career
from ai_engine.resume import analyze_resume

__all__ = [
    "predict_risk",
    "simulate_risk_change",
    "analyze_resume",
    "recommend_career",
    "calculate_career_readiness",
    "generate_learning_path",
    "replan_learning_path",
    "start_interview",
    "evaluate_interview",
    "answer_admission_question",
    "check_admission_eligibility",
    "run_fairness_audit",
]

__version__ = "1.0"
