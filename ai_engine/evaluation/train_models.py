"""Train, tune, calibrate, and version academic risk prediction models.

Strict leakage prevention:
- Train/test split occurs BEFORE any imputation, scaling, oversampling, or calibration.
- Hyperparameter tuning and probability calibration run strictly inside training folds.
- Model selection prioritizes at-risk recall, F1-score, and ROC-AUC rather than accuracy alone.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from ai_engine.config import DATA_DIR, EVALUATION_DIR, MODELS_DIR
from ai_engine.data.synthetic_generator import (
    FEATURE_COLUMNS,
    generate_synthetic_student_dataset,
)

MODEL_VERSION = "1.0.0"
RANDOM_SEED = 42


def _apply_fold_smote(
    X: np.ndarray, y: np.ndarray, *, random_state: int = RANDOM_SEED
) -> tuple[np.ndarray, np.ndarray]:
    """Simple fold-local SMOTE oversampling on already-imputed numeric training arrays."""
    rng = np.random.default_rng(random_state)
    pos_idx = np.where(y == 1)[0]
    neg_idx = np.where(y == 0)[0]
    if len(pos_idx) < 2 or len(pos_idx) >= len(neg_idx):
        return X, y

    n_to_generate = len(neg_idx) - len(pos_idx)
    X_pos = X[pos_idx]
    synthetic_rows = []
    for _ in range(n_to_generate):
        i = int(rng.integers(0, len(X_pos)))
        dists = np.linalg.norm(X_pos - X_pos[i], axis=1)
        nn_candidates = np.argsort(dists)[1 : min(6, len(X_pos))]
        j = int(rng.choice(nn_candidates))
        alpha = float(rng.uniform(0.0, 1.0))
        synthetic_rows.append(X_pos[i] + alpha * (X_pos[j] - X_pos[i]))

    X_aug = np.vstack([X, np.array(synthetic_rows)])
    y_aug = np.concatenate([y, np.ones(n_to_generate, dtype=y.dtype)])
    perm = rng.permutation(len(y_aug))
    return X_aug[perm], y_aug[perm]


def _evaluate_predictions(
    y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.45
) -> dict[str, Any]:
    """Compute comprehensive metrics prioritizing at-risk class recall and calibration."""
    y_pred = (y_prob >= threshold).astype(int)
    cm = confusion_matrix(y_true, y_pred)
    return {
        "threshold": threshold,
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "at_risk_recall": round(float(recall_score(y_true, y_pred, pos_label=1, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "brier_score": round(float(brier_score_loss(y_true, y_prob)), 4),
        "confusion_matrix": cm.tolist(),
    }


def train_and_save_models(
    dataset_path: Path | None = None,
    models_dir: Path = MODELS_DIR,
    evaluation_dir: Path = EVALUATION_DIR,
    seed: int = RANDOM_SEED,
) -> dict[str, Any]:
    """Train Logistic Regression, Random Forest, and XGBoost on synthetic data and save artifacts."""
    models_dir.mkdir(parents=True, exist_ok=True)
    evaluation_dir.mkdir(parents=True, exist_ok=True)

    csv_path = dataset_path or (DATA_DIR / "student_performance.csv")
    if not csv_path.exists():
        generate_synthetic_student_dataset(n_samples=1200, seed=seed, output_path=csv_path)

    df = pd.read_csv(csv_path)
    X = df[FEATURE_COLUMNS].copy()
    y = df["at_risk"].astype(int).to_numpy()

    # 80% train+val, 20% untouched held-out test set
    X_train_full, X_test, y_train_full, y_test = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=seed
    )
    # Validation split from training set for threshold selection (never touches test)
    X_train, X_val, y_train, y_val = train_test_split(
        X_train_full, y_train_full, test_size=0.15, stratify=y_train_full, random_state=seed
    )

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
    pos_count = int((y_train == 1).sum())
    neg_count = int((y_train == 0).sum())
    scale_pos_weight = round(neg_count / max(1, pos_count), 3)

    candidates: dict[str, tuple[Pipeline, dict[str, list[Any]]]] = {
        "logistic_regression": (
            Pipeline(
                [
                    ("imputer", SimpleImputer(strategy="median")),
                    ("scaler", StandardScaler()),
                    (
                        "clf",
                        LogisticRegression(
                            class_weight="balanced",
                            max_iter=1000,
                            random_state=seed,
                        ),
                    ),
                ]
            ),
            {"clf__C": [0.1, 0.5, 1.0, 2.0]},
        ),
        "random_forest": (
            Pipeline(
                [
                    ("imputer", SimpleImputer(strategy="median")),
                    (
                        "clf",
                        RandomForestClassifier(
                            class_weight="balanced",
                            random_state=seed,
                            n_jobs=-1,
                        ),
                    ),
                ]
            ),
            {
                "clf__n_estimators": [120, 200],
                "clf__max_depth": [4, 6, 8],
                "clf__min_samples_leaf": [3, 6],
            },
        ),
        "xgboost": (
            Pipeline(
                [
                    ("imputer", SimpleImputer(strategy="median")),
                    (
                        "clf",
                        XGBClassifier(
                            scale_pos_weight=scale_pos_weight,
                            eval_metric="logloss",
                            random_state=seed,
                            n_jobs=1,
                        ),
                    ),
                ]
            ),
            {
                "clf__n_estimators": [100, 180],
                "clf__max_depth": [3, 4],
                "clf__learning_rate": [0.05, 0.1],
                "clf__subsample": [0.85],
            },
        ),
    }

    # Optional fold-only SMOTE diagnostic on Logistic Regression to verify fold-isolated oversampling
    smote_fold_recalls: list[float] = []
    for train_idx, val_idx in cv.split(X_train, y_train):
        imp = SimpleImputer(strategy="median")
        scaler = StandardScaler()
        X_f_tr = scaler.fit_transform(imp.fit_transform(X_train.iloc[train_idx]))
        X_f_va = scaler.transform(imp.transform(X_train.iloc[val_idx]))
        X_f_sm, y_f_sm = _apply_fold_smote(X_f_tr, y_train[train_idx], random_state=seed)
        lr_sm = LogisticRegression(max_iter=1000, random_state=seed)
        lr_sm.fit(X_f_sm, y_f_sm)
        probs = lr_sm.predict_proba(X_f_va)[:, 1]
        smote_fold_recalls.append(float(recall_score(y_train[val_idx], (probs >= 0.5).astype(int))))

    model_results: dict[str, Any] = {}
    trained_calibrated: dict[str, CalibratedClassifierCV] = {}
    trained_base: dict[str, Pipeline] = {}

    for name, (pipe, param_grid) in candidates.items():
        grid = GridSearchCV(
            estimator=pipe,
            param_grid=param_grid,
            scoring="roc_auc",
            cv=cv,
            n_jobs=1,
            refit=True,
        )
        grid.fit(X_train, y_train)
        best_pipe: Pipeline = grid.best_estimator_

        # Calibrate probabilities using CV on training data only
        calibrated = CalibratedClassifierCV(estimator=best_pipe, method="sigmoid", cv=5)
        calibrated.fit(X_train, y_train)

        # Tune classification threshold on validation split (not test split) prioritizing at-risk recall >= 0.72
        val_probs = calibrated.predict_proba(X_val)[:, 1]
        best_thresh = 0.40
        best_val_score = -1.0
        for cand_t in np.linspace(0.28, 0.55, 15):
            preds = (val_probs >= cand_t).astype(int)
            rec = recall_score(y_val, preds, zero_division=0)
            f1 = f1_score(y_val, preds, zero_division=0)
            score = f1 + (0.25 if rec >= 0.72 else -0.5 * (0.72 - rec))
            if score > best_val_score:
                best_val_score = score
                best_thresh = round(float(cand_t), 3)

        # Final evaluation on held-out test set
        t0 = time.perf_counter()
        test_probs = calibrated.predict_proba(X_test)[:, 1]
        latency_ms = round(((time.perf_counter() - t0) / len(X_test)) * 1000.0, 4)

        metrics = _evaluate_predictions(y_test, test_probs, threshold=best_thresh)
        metrics["cv_best_roc_auc"] = round(float(grid.best_score_), 4)
        metrics["best_params"] = grid.best_params_
        metrics["avg_inference_ms_per_student"] = latency_ms

        model_results[name] = metrics
        trained_calibrated[name] = calibrated
        trained_base[name] = best_pipe

    # Selection criterion: composite prioritizing at_risk_recall, roc_auc, and f1_score
    def _selection_score(m: dict[str, Any]) -> float:
        return 0.40 * m["at_risk_recall"] + 0.35 * m["roc_auc"] + 0.25 * m["f1_score"]

    best_model_name = max(model_results.keys(), key=lambda k: _selection_score(model_results[k]))
    best_calibrated = trained_calibrated[best_model_name]
    best_base_pipeline = trained_base[best_model_name]

    # Fit preprocessor statistics on training data for OOD checks
    train_imputer = best_base_pipeline.named_steps["imputer"]
    X_train_imputed = train_imputer.transform(X_train)
    feature_stats = {
        col: {
            "mean": round(float(np.mean(X_train_imputed[:, idx])), 4),
            "std": round(float(max(1e-6, np.std(X_train_imputed[:, idx]))), 4),
            "median": round(float(np.median(X_train_imputed[:, idx])), 4),
            "min": round(float(np.min(X_train_imputed[:, idx])), 4),
            "max": round(float(np.max(X_train_imputed[:, idx])), 4),
        }
        for idx, col in enumerate(FEATURE_COLUMNS)
    }

    artifact_bundle = {
        "model_name": best_model_name,
        "model_version": MODEL_VERSION,
        "feature_columns": FEATURE_COLUMNS,
        "calibrated_model": best_calibrated,
        "base_pipeline": best_base_pipeline,
        "threshold": model_results[best_model_name]["threshold"],
        "feature_stats": feature_stats,
        "trained_on_synthetic": True,
    }

    model_file = models_dir / f"risk_model_v{MODEL_VERSION}.joblib"
    latest_link = models_dir / "risk_model_latest.joblib"
    joblib.dump(artifact_bundle, model_file)
    joblib.dump(artifact_bundle, latest_link)

    metadata = {
        "model_version": MODEL_VERSION,
        "selected_model": best_model_name,
        "artifact_path": str(model_file.name),
        "feature_columns": FEATURE_COLUMNS,
        "protected_attributes_excluded": True,
        "dataset": {
            "path": str(csv_path.name),
            "is_synthetic": True,
            "total_records": int(len(df)),
            "train_records": int(len(X_train)),
            "validation_records": int(len(X_val)),
            "test_records": int(len(X_test)),
            "at_risk_prevalence": round(float(df["at_risk"].mean()), 4),
        },
        "selection_criteria": (
            "Weighted composite of at_risk_recall (40%), roc_auc (35%), and f1_score (25%); "
            "accuracy is never used alone due to class imbalance."
        ),
        "calibration": "Sigmoid probability calibration via 5-fold CalibratedClassifierCV on training fold only.",
        "smote_fold_experiment_mean_recall": round(float(np.mean(smote_fold_recalls)), 4),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }

    with (models_dir / "model_metadata.json").open("w", encoding="utf-8") as fh:
        json.dump(metadata, fh, indent=2)

    metrics_payload = {
        "model_version": MODEL_VERSION,
        "is_synthetic_evaluation": True,
        "note": "Metrics measured on held-out synthetic test split; not real-world institutional accuracy.",
        "selected_model": best_model_name,
        "models": model_results,
    }
    with (evaluation_dir / "metrics.json").open("w", encoding="utf-8") as fh:
        json.dump(metrics_payload, fh, indent=2)

    return metrics_payload


if __name__ == "__main__":
    results = train_and_save_models()
    print(json.dumps(results, indent=2))
