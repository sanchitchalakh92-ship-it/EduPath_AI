"""Generate structured fairness audit reports for EduPath AI evaluation."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ai_engine.config import DATA_DIR, EVALUATION_DIR
from ai_engine.fairness_audit import run_fairness_audit


def generate_fairness_report() -> dict:
    """Run fairness audit on the synthetic dataset and a controlled synthetic subgroup test."""
    df = pd.read_csv(DATA_DIR / "student_performance.csv")

    # 1. Production dataset check (has no protected columns -> explicitly reports unavailable)
    unlabeled_audit = run_fairness_audit(df, group_column=None)

    # 2. Synthetic subgroup stress-test (strictly synthetic audit simulation; not real demographics)
    rng = np.random.default_rng(42)
    df_syn_audit = df.copy()
    df_syn_audit["synthetic_cohort_tag"] = rng.choice(["cohort_a", "cohort_b"], size=len(df_syn_audit))
    synthetic_cohort_audit = run_fairness_audit(
        df_syn_audit, group_column="synthetic_cohort_tag"
    )

    report = {
        "is_synthetic_audit": True,
        "production_dataset_audit": unlabeled_audit,
        "synthetic_cohort_stress_test": synthetic_cohort_audit,
    }
    out_path = EVALUATION_DIR / "fairness_report.json"
    with out_path.open("w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    return report


if __name__ == "__main__":
    rep = generate_fairness_report()
    print(json.dumps(rep, indent=2))
