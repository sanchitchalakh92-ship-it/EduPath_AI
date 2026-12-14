"""Evaluate saved risk prediction models on the synthetic test split and measure latency."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

from ai_engine.config import DATA_DIR, EVALUATION_DIR, MODELS_DIR
from ai_engine.data.synthetic_generator import FEATURE_COLUMNS


def evaluate_saved_model(
    model_path: Path | None = None,
    dataset_path: Path | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Evaluate the saved model bundle on the held-out synthetic test split."""
    bundle_path = model_path or (MODELS_DIR / "risk_model_latest.joblib")
    if not bundle_path.exists():
        raise FileNotFoundError(f"Saved model bundle not found at {bundle_path}")

    bundle = joblib.load(bundle_path)
    df = pd.read_csv(dataset_path or (DATA_DIR / "student_performance.csv"))

    X = df[FEATURE_COLUMNS].copy()
    y = df["at_risk"].astype(int).to_numpy()
    _, X_test, _, y_test = train_test_split(X, y, test_size=0.20, stratify=y, random_state=seed)

    model = bundle["calibrated_model"]
    threshold = float(bundle.get("threshold", 0.45))

    t0 = time.perf_counter()
    probs = model.predict_proba(X_test)[:, 1]
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    preds = (probs >= threshold).astype(int)

    # Also measure single-record inference latency
    single_row = X_test.iloc[[0]]
    single_times: list[float] = []
    for _ in range(25):
        s0 = time.perf_counter()
        _ = model.predict_proba(single_row)
        single_times.append((time.perf_counter() - s0) * 1000.0)

    return {
        "model_name": bundle["model_name"],
        "model_version": bundle["model_version"],
        "is_synthetic_evaluation": True,
        "test_samples": int(len(X_test)),
        "threshold": threshold,
        "accuracy": round(float(accuracy_score(y_test, preds)), 4),
        "precision": round(float(precision_score(y_test, preds, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, preds, zero_division=0)), 4),
        "at_risk_recall": round(float(recall_score(y_test, preds, pos_label=1, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_test, preds, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, probs)), 4),
        "brier_score": round(float(brier_score_loss(y_test, probs)), 4),
        "confusion_matrix": confusion_matrix(y_test, preds).tolist(),
        "batch_latency_ms": round(elapsed_ms, 3),
        "single_prediction_median_ms": round(float(np.median(single_times)), 3),
    }


if __name__ == "__main__":
    report = evaluate_saved_model()
    out_path = EVALUATION_DIR / "saved_model_eval.json"
    with out_path.open("w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps(report, indent=2))
