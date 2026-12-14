"""Fairness evaluation and Responsible AI audit module for EduPath AI."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, precision_score, recall_score

from ai_engine.common import PROTECTED_ATTRIBUTES, build_error_response, build_response
from ai_engine.config import MODELS_DIR
from ai_engine.data.synthetic_generator import FEATURE_COLUMNS

PROXY_RISKS = [
    {
        "feature": "attendance_percentage",
        "proxy_concern": "Low attendance may reflect commute distance, health, caregiving, or part-time work rather than lack of motivation.",
        "mitigation": "Treat attendance-driven risk flags as supportive outreach prompts, never disciplinary triggers.",
    },
    {
        "feature": "study_hours_per_week",
        "proxy_concern": "Self-reported study hours may correlate with household responsibilities or quiet study space access.",
        "mitigation": "Pair risk insights with flexible scheduling and campus/peer study support.",
    },
    {
        "feature": "previous_performance",
        "proxy_concern": "Prior marks may reflect earlier school resource differences.",
        "mitigation": "Combine with current-semester formative support and never exclude students from opportunities.",
    },
]

FAIRNESS_LIMITATIONS = [
    "Training dataset is synthetic and does not capture real institutional demographic distributions.",
    "Protected attributes (gender, caste, religion, disability, socioeconomic status) are excluded from predictive modeling.",
    "When authorized audit group columns are unavailable, group-level parity cannot be empirically verified.",
]


def _verify_model_excludes_protected_attrs(model_path: Optional[Path] = None) -> dict[str, Any]:
    path = model_path or (MODELS_DIR / "risk_model_latest.joblib")
    if not path.exists():
        return {
            "checked": False,
            "excluded": True,
            "model_features": FEATURE_COLUMNS,
            "overlap_with_protected": [],
        }
    bundle = joblib.load(path)
    feats = [str(f).lower() for f in bundle.get("feature_columns", FEATURE_COLUMNS)]
    overlap = [f for f in feats if f in PROTECTED_ATTRIBUTES]
    return {
        "checked": True,
        "excluded": len(overlap) == 0,
        "model_features": bundle.get("feature_columns", FEATURE_COLUMNS),
        "overlap_with_protected": overlap,
    }


def run_fairness_audit(
    dataset: Any,
    group_column: Optional[str] = None,
    *,
    target_column: str = "at_risk",
    pred_column: Optional[str] = None,
    model_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Generate a structured fairness audit report for the admin dashboard."""
    try:
        if isinstance(dataset, (str, Path)):
            df = pd.read_csv(dataset)
        elif isinstance(dataset, list):
            df = pd.DataFrame(dataset)
        elif isinstance(dataset, pd.DataFrame):
            df = dataset.copy()
        else:
            return build_error_response(
                "INVALID_INPUT",
                "dataset must be a pandas DataFrame, list of records, or CSV path.",
                source="rule_based",
            )
    except Exception as exc:
        return build_error_response(
            "INVALID_INPUT",
            f"Unable to load audit dataset: {exc}",
            source="rule_based",
        )

    attr_check = _verify_model_excludes_protected_attrs(model_path)

    # Check if authorized audit column and target exist
    if not group_column or group_column not in df.columns or target_column not in df.columns:
        reason = (
            "No authorized group_column supplied."
            if not group_column
            else f"Required column '{group_column if group_column not in df.columns else target_column}' not present in dataset."
        )
        data = {
            "fairness_assessed": False,
            "assessment_status": f"Group fairness could not be assessed: {reason}",
            "protected_attributes_excluded_from_model": attr_check["excluded"],
            "model_feature_audit": attr_check,
            "total_records": int(len(df)),
            "group_metrics": {},
            "disparities": {},
            "proxy_risks": PROXY_RISKS,
            "limitations": FAIRNESS_LIMITATIONS,
            "recommendations": [
                "Maintain strict exclusion of protected attributes from predictive features.",
                "If lawful and authorized institutional audit data becomes available, re-run run_fairness_audit with the designated group_column.",
            ],
        }
        return build_response(
            status="success",
            source="rule_based",
            data=data,
            confidence=None,
            warnings=[f"Group fairness could not be assessed ({reason})."],
        )

    # Obtain predictions either from pred_column or saved model
    if pred_column and pred_column in df.columns:
        y_pred = df[pred_column].astype(int).to_numpy()
    else:
        bundle_path = model_path or (MODELS_DIR / "risk_model_latest.joblib")
        if not bundle_path.exists() or not all(c in df.columns for c in FEATURE_COLUMNS):
            return build_error_response(
                "MISSING_PREDICTIONS",
                "Provide pred_column or ensure saved model and feature columns exist.",
                source="rule_based",
            )
        bundle = joblib.load(bundle_path)
        probs = bundle["calibrated_model"].predict_proba(df[FEATURE_COLUMNS])[:, 1]
        y_pred = (probs >= float(bundle.get("threshold", 0.45))).astype(int)

    y_true = df[target_column].astype(int).to_numpy()
    groups = df[group_column].fillna("UNKNOWN").astype(str)

    group_metrics: dict[str, dict[str, Any]] = {}
    small_groups: list[str] = []

    for grp_val in sorted(groups.unique()):
        mask = (groups == grp_val).to_numpy()
        n_grp = int(mask.sum())
        if n_grp < 5:
            small_groups.append(f"{grp_val} (n={n_grp})")
        yt = y_true[mask]
        yp = y_pred[mask]
        tn, fp, fn, tp = confusion_matrix(yt, yp, labels=[0, 1]).ravel()
        fpr = float(fp / max(1, fp + tn))
        fnr = float(fn / max(1, fn + tp))
        rec = float(recall_score(yt, yp, zero_division=0))
        prec = float(precision_score(yt, yp, zero_division=0))
        sel_rate = float(np.mean(yp)) if n_grp else 0.0

        group_metrics[grp_val] = {
            "count": n_grp,
            "actual_at_risk_rate": round(float(np.mean(yt)), 4),
            "predicted_at_risk_rate": round(sel_rate, 4),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "false_positive_rate": round(fpr, 4),
            "false_negative_rate": round(fnr, 4),
        }

    disparities: dict[str, float] = {}
    if len(group_metrics) >= 2:
        for metric_key in [
            "recall",
            "precision",
            "false_positive_rate",
            "false_negative_rate",
            "predicted_at_risk_rate",
        ]:
            vals = [m[metric_key] for m in group_metrics.values()]
            disparities[f"{metric_key}_gap"] = round(float(max(vals) - min(vals)), 4)

    warnings: list[str] = []
    if small_groups:
        warnings.append(
            f"Small subgroup sample size (<5) may make rates noisy for: {', '.join(small_groups)}."
        )
    if disparities.get("false_negative_rate_gap", 0.0) > 0.15 or disparities.get("false_positive_rate_gap", 0.0) > 0.15:
        warnings.append("Detected >15% error-rate disparity across subgroups; review threshold calibration and support outreach.")

    data = {
        "fairness_assessed": True,
        "group_column": group_column,
        "protected_attributes_excluded_from_model": attr_check["excluded"],
        "model_feature_audit": attr_check,
        "total_records": int(len(df)),
        "group_metrics": group_metrics,
        "disparities": disparities,
        "proxy_risks": PROXY_RISKS,
        "limitations": FAIRNESS_LIMITATIONS,
        "recommendations": [
            "Keep academic risk predictions strictly advisory with human-in-the-loop mentoring.",
            "Monitor subgroup false-negative rates so at-risk students across all cohorts receive timely support.",
        ],
    }

    return build_response(
        status="success",
        source="rule_based",
        data=data,
        confidence=0.85 if not small_groups else 0.65,
        warnings=warnings,
    )
