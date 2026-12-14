"""Module 1: Explainable Student Performance Prediction & What-If Simulator."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import joblib
import numpy as np
import pandas as pd
import shap
from pydantic import ValidationError

from ai_engine.common import build_error_response, build_response, format_validation_error
from ai_engine.config import MODELS_DIR
from ai_engine.data.synthetic_generator import FEATURE_COLUMNS
from ai_engine.profile_manager import build_profile_update, parse_student_context
from ai_engine.schemas import RiskPredictionOutput, RiskReason, StudentContext

ADVISORY_DISCLAIMER = (
    "Advisory prediction trained on synthetic data. High-risk flags are intended for supportive "
    "human review and academic mentoring, never automatic penalty or exclusion."
)

SIMULATION_DISCLAIMER = (
    "Hypothetical simulation based on the trained predictive model; this estimates correlation-based "
    "risk change and is not a guaranteed future academic outcome."
)

_FACTOR_META = {
    "attendance_percentage": {
        "label": "attendance",
        "risk_msg": "Attendance is below the recommended academic target.",
        "protect_msg": "Consistent class attendance",
        "action": "Discuss an attendance improvement plan and identify scheduling barriers.",
    },
    "internal_marks_avg": {
        "label": "internal_marks",
        "risk_msg": "Recent internal assessment marks indicate conceptual gaps.",
        "protect_msg": "Solid internal assessment performance",
        "action": "Schedule targeted revision and faculty office hours for low-scoring topics.",
    },
    "assignment_completion": {
        "label": "assignment_completion",
        "risk_msg": "Assignment completion rate is lower than expected.",
        "protect_msg": "Strong assignment completion consistency",
        "action": "Break upcoming coursework into smaller weekly submission milestones.",
    },
    "study_hours_per_week": {
        "label": "study_hours",
        "risk_msg": "Weekly self-study hours are relatively limited.",
        "protect_msg": "Dedicated weekly self-study routine",
        "action": "Create a structured, manageable weekly study timetable.",
    },
    "previous_performance": {
        "label": "previous_performance",
        "risk_msg": "Prior academic performance suggests foundational reinforcement would help.",
        "protect_msg": "Strong prior academic foundation",
        "action": "Review prerequisite concepts before advancing to heavier modules.",
    },
}

_MODEL_CACHE: dict[str, Any] = {}


def reset_model_cache() -> None:
    """Clear cached model bundle (useful in tests)."""
    _MODEL_CACHE.clear()


def _load_model_bundle(model_path: Optional[Path] = None) -> Optional[dict[str, Any]]:
    path = model_path or (MODELS_DIR / "risk_model_latest.joblib")
    cache_key = str(path)
    if cache_key in _MODEL_CACHE:
        return _MODEL_CACHE[cache_key]
    if not path.exists():
        return None
    try:
        bundle = joblib.load(path)
        _MODEL_CACHE[cache_key] = bundle
        return bundle
    except Exception:
        return None


def _extract_feature_row(student: StudentContext) -> tuple[pd.DataFrame, dict[str, Optional[float]], int]:
    ac = student.academic
    marks = list(ac.internal_marks.values())
    marks_avg = float(np.mean(marks)) if marks else None

    values: dict[str, Optional[float]] = {
        "attendance_percentage": ac.attendance_percentage,
        "internal_marks_avg": marks_avg,
        "assignment_completion": ac.assignment_completion,
        "study_hours_per_week": ac.study_hours_per_week,
        "previous_performance": ac.previous_performance,
    }
    missing_count = sum(1 for v in values.values() if v is None)
    row = pd.DataFrame([{k: (np.nan if v is None else float(v)) for k, v in values.items()}])[
        FEATURE_COLUMNS
    ]
    return row, values, missing_count


def _compute_shap_contributions(
    bundle: dict[str, Any], row: pd.DataFrame
) -> dict[str, float]:
    """Compute per-feature SHAP contributions (positive = increases at-risk log-odds/prob)."""
    base_pipe = bundle["base_pipeline"]
    imputer = base_pipe.named_steps["imputer"]
    clf = base_pipe.named_steps["clf"]
    x_imp = imputer.transform(row)

    try:
        model_name = bundle.get("model_name", "")
        if model_name in {"xgboost", "random_forest"}:
            explainer = shap.TreeExplainer(clf)
            raw_shap = explainer.shap_values(x_imp)
            if isinstance(raw_shap, list):
                arr = np.asarray(raw_shap[-1])[0]
            else:
                arr = np.asarray(raw_shap)
                if arr.ndim == 3:
                    arr = arr[0, :, 1]
                elif arr.ndim == 2:
                    arr = arr[0]
            return {col: float(arr[idx]) for idx, col in enumerate(FEATURE_COLUMNS)}

        if model_name == "logistic_regression" and "scaler" in base_pipe.named_steps:
            scaler = base_pipe.named_steps["scaler"]
            x_scaled = scaler.transform(x_imp)
            # Exact linear SHAP contribution relative to standardized mean (0)
            coefs = clf.coef_[0]
            contribs = x_scaled[0] * coefs
            return {col: float(contribs[idx]) for idx, col in enumerate(FEATURE_COLUMNS)}
    except Exception:
        pass

    # Deterministic fallback sensitivity using training statistics if explainer fails
    stats = bundle.get("feature_stats", {})
    fallback_contribs: dict[str, float] = {}
    for idx, col in enumerate(FEATURE_COLUMNS):
        mean = stats.get(col, {}).get("mean", 50.0)
        std = stats.get(col, {}).get("std", 10.0)
        z = (float(x_imp[0, idx]) - mean) / max(std, 1e-6)
        # Lower academic metrics increase risk
        fallback_contribs[col] = round(-0.25 * z, 4)
    return fallback_contribs


def _risk_level_from_score(score: float) -> str:
    if score >= 60.0:
        return "high"
    if score >= 35.0:
        return "medium"
    return "low"


def _build_explanations(
    student: StudentContext,
    raw_values: dict[str, Optional[float]],
    contributions: dict[str, float],
) -> tuple[list[RiskReason], list[str]]:
    sorted_factors = sorted(
        contributions.items(), key=lambda kv: abs(kv[1]), reverse=True
    )
    reasons: list[RiskReason] = []
    strengths: list[str] = []

    for col, shap_val in sorted_factors:
        meta = _FACTOR_META[col]
        abs_val = abs(shap_val)
        tier = "high" if abs_val >= 0.35 else ("medium" if abs_val >= 0.12 else "low")
        val = raw_values.get(col)

        if shap_val > 0.03 or (val is not None and (
            (col == "attendance_percentage" and val < 75)
            or (col == "internal_marks_avg" and val < 60)
            or (col == "assignment_completion" and val < 70)
            or (col == "study_hours_per_week" and val < 8)
            or (col == "previous_performance" and val < 60)
        )):
            if shap_val > 0.0:
                reasons.append(
                    RiskReason(
                        factor=meta["label"],
                        contribution=tier,  # type: ignore[arg-type]
                        direction="increases_risk",
                        shap_value=round(shap_val, 4),
                        explanation=meta["risk_msg"],
                        suggested_action=meta["action"],
                    )
                )
        elif shap_val < -0.04:
            strengths.append(meta["protect_msg"])

    # Add subject-specific strengths from internal_marks
    for subj, mark in student.academic.internal_marks.items():
        if mark >= 75.0:
            strengths.append(f"Strong {subj} marks ({mark:.0f}/100)")

    if not reasons:
        # Provide top factor transparently even for low-risk students
        top_col, top_val = sorted_factors[0]
        meta = _FACTOR_META[top_col]
        reasons.append(
            RiskReason(
                factor=meta["label"],
                contribution="low",
                direction="reduces_risk" if top_val <= 0 else "increases_risk",
                shap_value=round(top_val, 4),
                explanation=(
                    "Academic engagement indicators are currently within healthy ranges."
                    if top_val <= 0
                    else meta["risk_msg"]
                ),
                suggested_action="Maintain current study and attendance consistency.",
            )
        )

    return reasons[:4], list(dict.fromkeys(strengths))[:5]


def _rule_based_fallback(
    student: StudentContext,
    raw_values: dict[str, Optional[float]],
    missing_count: int,
    warning_msg: str,
) -> dict[str, Any]:
    """Deterministic heuristic risk assessment when ML artifact is unavailable or data is missing."""
    penalties: list[tuple[str, float]] = []
    strengths: list[str] = []

    att = raw_values.get("attendance_percentage")
    if att is not None:
        if att < 75:
            penalties.append(("attendance_percentage", (75 - att) * 0.8))
        else:
            strengths.append("Consistent class attendance")

    marks = raw_values.get("internal_marks_avg")
    if marks is not None:
        if marks < 65:
            penalties.append(("internal_marks_avg", (65 - marks) * 0.9))
        else:
            strengths.append("Solid internal assessment performance")

    assign = raw_values.get("assignment_completion")
    if assign is not None:
        if assign < 75:
            penalties.append(("assignment_completion", (75 - assign) * 0.6))
        else:
            strengths.append("Strong assignment completion consistency")

    hours = raw_values.get("study_hours_per_week")
    if hours is not None:
        if hours < 10:
            penalties.append(("study_hours_per_week", (10 - hours) * 3.0))
        else:
            strengths.append("Dedicated weekly self-study routine")

    raw_score = 20.0 + sum(p for _, p in penalties)
    risk_score = round(max(5.0, min(95.0, raw_score)), 1)
    risk_level = _risk_level_from_score(risk_score)
    confidence = round(max(0.35, 0.68 - 0.08 * missing_count), 4)

    reasons = [
        RiskReason(
            factor=_FACTOR_META[col]["label"],
            contribution="high" if p >= 15 else ("medium" if p >= 7 else "low"),
            direction="increases_risk",
            shap_value=None,
            explanation=_FACTOR_META[col]["risk_msg"],
            suggested_action=_FACTOR_META[col]["action"],
        )
        for col, p in sorted(penalties, key=lambda x: x[1], reverse=True)[:3]
    ]

    weak_subjects = [
        subj.title() for subj, m in student.academic.internal_marks.items() if m < 60.0
    ]
    human_review_reasons = ["Fallback rule-based assessment used."]
    if missing_count >= 2:
        human_review_reasons.append("Incomplete academic features supplied.")
    if risk_level == "high":
        human_review_reasons.append("High advisory risk flagged for supportive review.")

    out = RiskPredictionOutput(
        risk_score=risk_score,
        risk_level=risk_level,  # type: ignore[arg-type]
        confidence=confidence,
        reasons=reasons,
        strengths=strengths,
        human_review_required=True,
        human_review_reasons=human_review_reasons,
        model_version="rule_based_fallback_1.0",
        advisory_disclaimer=ADVISORY_DISCLAIMER,
        profile_updates=build_profile_update(
            student,
            weak_subjects_suggested=weak_subjects,
            risk_level_advisory=risk_level,
            notes=["Advisory risk estimated using deterministic fallback rules."],
        ),
    )
    return build_response(
        status="fallback",
        source="rule_based",
        data=out.model_dump(),
        confidence=confidence,
        warnings=[warning_msg],
    )


def predict_risk(
    student_context: Any,
    *,
    model_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Predict academic risk for a student using the trained calibrated ML model + SHAP."""
    try:
        student = parse_student_context(student_context)
    except (ValidationError, ValueError) as exc:
        msg = format_validation_error(exc) if isinstance(exc, ValidationError) else str(exc)
        return build_error_response("INVALID_INPUT", msg, source="ml")

    row, raw_values, missing_count = _extract_feature_row(student)
    if missing_count == len(FEATURE_COLUMNS):
        return _rule_based_fallback(
            student,
            raw_values,
            missing_count,
            "All academic features are missing. Returned low-confidence fallback requiring human review.",
        )

    bundle = _load_model_bundle(model_path)
    if bundle is None:
        return _rule_based_fallback(
            student,
            raw_values,
            missing_count,
            "Trained ML model artifact not found. Deterministic fallback was used.",
        )

    warnings: list[str] = []
    if missing_count > 0:
        warnings.append(
            f"{missing_count} academic feature(s) missing; median imputation applied from training distribution."
        )

    calibrated_model = bundle["calibrated_model"]
    prob_at_risk = float(calibrated_model.predict_proba(row)[0, 1])
    risk_score = round(max(0.0, min(100.0, prob_at_risk * 100.0)), 1)
    risk_level = _risk_level_from_score(risk_score)

    # Confidence reflects margin from 0.5 boundary, discounted for missing features
    raw_conf = 0.50 + abs(prob_at_risk - 0.50) * 0.94
    confidence = round(max(0.40, min(0.98, raw_conf - 0.06 * missing_count)), 4)

    # Check out-of-distribution inputs against training feature statistics
    ood_features: list[str] = []
    stats = bundle.get("feature_stats", {})
    for col, val in raw_values.items():
        if val is not None and col in stats:
            mean = stats[col]["mean"]
            std = max(stats[col]["std"], 1e-6)
            if abs(val - mean) / std > 3.0:
                ood_features.append(col)

    human_review_reasons: list[str] = []
    if risk_level == "high":
        human_review_reasons.append("High advisory risk score requires supportive human review.")
    if confidence < 0.70:
        human_review_reasons.append("Model prediction confidence is below 0.70 threshold.")
    if missing_count >= 2:
        human_review_reasons.append("Two or more academic input features were missing.")
    if ood_features:
        human_review_reasons.append(
            f"Input outside typical training distribution for: {', '.join(ood_features)}."
        )
        warnings.append(f"Out-of-distribution input detected for: {', '.join(ood_features)}.")

    contributions = _compute_shap_contributions(bundle, row)
    reasons, strengths = _build_explanations(student, raw_values, contributions)
    weak_subjects = [
        subj.title() for subj, mark in student.academic.internal_marks.items() if mark < 60.0
    ]

    output = RiskPredictionOutput(
        risk_score=risk_score,
        risk_level=risk_level,  # type: ignore[arg-type]
        confidence=confidence,
        reasons=reasons,
        strengths=strengths,
        human_review_required=bool(human_review_reasons),
        human_review_reasons=human_review_reasons,
        model_version=f"{bundle['model_name']}_v{bundle['model_version']}",
        advisory_disclaimer=ADVISORY_DISCLAIMER,
        profile_updates=build_profile_update(
            student,
            weak_subjects_suggested=weak_subjects,
            risk_level_advisory=risk_level,
            notes=[f"Advisory risk evaluated ({risk_level}, score {risk_score}/100)."],
        ),
    )

    return build_response(
        status="success",
        source="ml",
        data=output.model_dump(),
        confidence=confidence,
        warnings=warnings,
    )


def simulate_risk_change(
    student_context: Any,
    modified_features: Any,
    *,
    model_path: Optional[Path] = None,
) -> dict[str, Any]:
    """What-if simulator recalculating estimated risk under modified engagement features."""
    try:
        student = parse_student_context(student_context)
    except (ValidationError, ValueError) as exc:
        msg = format_validation_error(exc) if isinstance(exc, ValidationError) else str(exc)
        return build_error_response("INVALID_INPUT", msg, source="ml")

    if not isinstance(modified_features, dict) or not modified_features:
        return build_error_response(
            "INVALID_INPUT",
            "modified_features must be a non-empty dictionary.",
            source="ml",
        )

    baseline = predict_risk(student, model_path=model_path)
    if baseline["status"] == "error":
        return baseline

    sim_dict = student.model_dump()
    ac = sim_dict["academic"]
    changed_features: dict[str, dict[str, Any]] = {}

    alias_map = {
        "attendance": "attendance_percentage",
        "attendance_percentage": "attendance_percentage",
        "study_hours": "study_hours_per_week",
        "study_hours_per_week": "study_hours_per_week",
        "assignment_completion": "assignment_completion",
        "previous_performance": "previous_performance",
    }

    try:
        for raw_key, new_val in modified_features.items():
            if raw_key in alias_map:
                field = alias_map[raw_key]
                old_val = ac.get(field)
                ac[field] = float(new_val)
                changed_features[field] = {"from": old_val, "to": float(new_val)}
            elif raw_key == "internal_marks_avg":
                old_avg = (
                    round(float(np.mean(list(ac["internal_marks"].values()))), 2)
                    if ac["internal_marks"]
                    else None
                )
                ac["internal_marks"] = {"simulated_average": float(new_val)}
                changed_features["internal_marks_avg"] = {"from": old_avg, "to": float(new_val)}
            elif raw_key == "internal_marks" and isinstance(new_val, dict):
                old_marks = dict(ac["internal_marks"])
                ac["internal_marks"].update({k: float(v) for k, v in new_val.items()})
                changed_features["internal_marks"] = {"from": old_marks, "to": ac["internal_marks"]}
            else:
                return build_error_response(
                    "INVALID_INPUT",
                    f"Unsupported simulation feature: '{raw_key}'.",
                    source="ml",
                )

        sim_student = StudentContext.model_validate(sim_dict)
    except (ValidationError, TypeError, ValueError) as exc:
        msg = format_validation_error(exc) if isinstance(exc, ValidationError) else str(exc)
        return build_error_response("INVALID_INPUT", msg, source="ml")

    simulated = predict_risk(sim_student, model_path=model_path)
    if simulated["status"] == "error":
        return simulated

    orig_score = float(baseline["data"]["risk_score"])
    sim_score = float(simulated["data"]["risk_score"])
    diff = round(sim_score - orig_score, 1)

    sim_data = {
        "original_risk_score": orig_score,
        "simulated_risk_score": sim_score,
        "risk_difference": diff,
        "original_risk_level": baseline["data"]["risk_level"],
        "simulated_risk_level": simulated["data"]["risk_level"],
        "changed_features": changed_features,
        "confidence": simulated["confidence"],
        "is_hypothetical_simulation": True,
        "advisory_disclaimer": SIMULATION_DISCLAIMER,
    }
    warnings = list(dict.fromkeys(baseline.get("warnings", []) + simulated.get("warnings", [])))
    return build_response(
        status=simulated["status"],
        source=simulated["source"],
        data=sim_data,
        confidence=simulated["confidence"],
        warnings=warnings,
    )
