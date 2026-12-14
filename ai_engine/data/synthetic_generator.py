"""Reproducible synthetic student performance dataset generator for EduPath AI.

Generation Rules (documented & deterministic with fixed seed):
1. Features reflect only non-protected academic & engagement indicators available at mid-semester:
   - attendance_percentage (0-100)
   - internal_marks_avg (0-100)
   - assignment_completion (0-100)
   - study_hours_per_week (0-45)
   - previous_performance (0-100)
2. Realistic correlations: higher study hours correlate positively with assignment completion
   and internal marks; attendance correlates moderately with internal marks & assignments.
3. Realistic Gaussian noise prevents perfectly separable classes.
4. ~5% missingness (MAR/MCAR) injected across feature columns to test imputation pipelines.
5. Edge cases (~4%) injected explicitly (e.g., high marks with very low attendance, or high
   study hours with low assignment completion / low test scores).
6. Class imbalance (~23% at_risk=1, ~77% at_risk=0) mirrors realistic early-warning cohorts.
7. All records are explicitly tagged `is_synthetic=True` with anonymized `SYN_XXXX` IDs.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from ai_engine.config import DATA_DIR

FEATURE_COLUMNS = [
    "attendance_percentage",
    "internal_marks_avg",
    "assignment_completion",
    "study_hours_per_week",
    "previous_performance",
]


def generate_synthetic_student_dataset(
    n_samples: int = 1200,
    seed: int = 42,
    output_path: Optional[Path] = None,
) -> pd.DataFrame:
    """Generate a reproducible synthetic student performance dataset."""
    rng = np.random.default_rng(seed)

    # Latent academic readiness & engagement factors (correlated)
    engagement = rng.normal(loc=0.0, scale=1.0, size=n_samples)
    prior_aptitude = 0.45 * engagement + rng.normal(loc=0.0, scale=0.9, size=n_samples)

    previous_performance = np.clip(68.0 + 11.5 * prior_aptitude + rng.normal(0, 5.5, n_samples), 25.0, 98.0)
    study_hours_per_week = np.clip(11.5 + 4.8 * engagement + rng.normal(0, 3.2, n_samples), 0.5, 42.0)
    attendance_percentage = np.clip(
        76.0 + 10.5 * engagement + rng.normal(0, 7.5, n_samples), 22.0, 100.0
    )
    assignment_completion = np.clip(
        73.0 + 11.0 * engagement + 0.35 * (study_hours_per_week - 11.5) + rng.normal(0, 8.0, n_samples),
        10.0,
        100.0,
    )
    internal_marks_avg = np.clip(
        0.38 * previous_performance
        + 0.25 * attendance_percentage
        + 0.22 * assignment_completion
        + 0.55 * study_hours_per_week
        + rng.normal(0, 6.5, n_samples),
        18.0,
        99.0,
    )

    # Inject ~4% realistic edge cases (non-linear mismatches)
    n_edge = max(10, int(0.04 * n_samples))
    edge_indices = rng.choice(n_samples, size=n_edge, replace=False)
    half = n_edge // 2
    # Type A edge case: strong exam marks but dangerously low attendance
    attendance_percentage[edge_indices[:half]] = rng.uniform(28.0, 48.0, size=half)
    internal_marks_avg[edge_indices[:half]] = rng.uniform(74.0, 90.0, size=half)
    # Type B edge case: high study hours but struggling in internal tests/assignments
    study_hours_per_week[edge_indices[half:]] = rng.uniform(18.0, 30.0, size=n_edge - half)
    internal_marks_avg[edge_indices[half:]] = rng.uniform(35.0, 52.0, size=n_edge - half)
    assignment_completion[edge_indices[half:]] = rng.uniform(30.0, 55.0, size=n_edge - half)

    # Latent risk logit (with overlap noise so classes are NOT linearly/perfectly separable)
    risk_logit = (
        4.6
        - 0.042 * attendance_percentage
        - 0.052 * internal_marks_avg
        - 0.030 * assignment_completion
        - 0.065 * study_hours_per_week
        - 0.022 * previous_performance
        + rng.normal(0.0, 0.72, n_samples)
    )
    # Shift intercept slightly so positive (at_risk=1) prevalence is ~22-25%
    risk_prob = 1.0 / (1.0 + np.exp(-(risk_logit + 5.15)))
    at_risk = (rng.uniform(0.0, 1.0, size=n_samples) < risk_prob).astype(int)

    # 3-tier advisory risk label aligned with continuous risk_prob
    risk_level = np.where(
        risk_prob >= 0.62,
        "high",
        np.where(risk_prob >= 0.34, "medium", "low"),
    )

    df = pd.DataFrame(
        {
            "student_id": [f"SYN_{i + 1:04d}" for i in range(n_samples)],
            "attendance_percentage": np.round(attendance_percentage, 2),
            "internal_marks_avg": np.round(internal_marks_avg, 2),
            "assignment_completion": np.round(assignment_completion, 2),
            "study_hours_per_week": np.round(study_hours_per_week, 2),
            "previous_performance": np.round(previous_performance, 2),
            "at_risk": at_risk,
            "risk_level": risk_level,
            "is_synthetic": True,
        }
    )

    # Inject ~5% missing values across numeric features (never on target or ID)
    for col in FEATURE_COLUMNS:
        missing_mask = rng.uniform(0.0, 1.0, size=n_samples) < 0.05
        df.loc[missing_mask, col] = np.nan

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(output_path, index=False)

    return df


if __name__ == "__main__":
    target = DATA_DIR / "student_performance.csv"
    generated = generate_synthetic_student_dataset(n_samples=1200, seed=42, output_path=target)
    print(f"Generated {len(generated)} synthetic records at {target}")
    print(f"At-risk prevalence: {generated['at_risk'].mean():.3f}")
