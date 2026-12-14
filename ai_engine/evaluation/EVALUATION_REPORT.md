# EduPath AI — Model & Fairness Evaluation Report

> **Important Notice:** All model training and evaluation metrics below were measured on a **synthetic dataset** (`ai_engine/data/student_performance.csv`, 1,200 synthetic records, seed `42`). They must **not** be presented as real-world institutional accuracy.

---

## 1. Dataset & Leakage-Free Split Configuration

- **Source:** [synthetic_generator.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/data/synthetic_generator.py) (`is_synthetic = True`)
- **Total Records:** 1,200 (29.58% `at_risk = 1`, ~5% missing values injected across numeric features, ~4% edge-case mismatches)
- **Split:** 816 train / 144 validation / 240 held-out test (`stratify=y`, `random_state=42`)
- **Features Used (5):** `attendance_percentage`, `internal_marks_avg`, `assignment_completion`, `study_hours_per_week`, `previous_performance`
- **Protected Attributes Excluded:** `gender`, `caste`, `religion`, `disability`, `socioeconomic_background`, `name`, `email`, `phone`, `age`, `photo`, `college_prestige`, `location`
- **Preprocessing & Calibration:** `SimpleImputer(strategy="median")` (+ `StandardScaler` for Logistic Regression) and 5-fold sigmoid `CalibratedClassifierCV` fitted strictly on training folds.
- **Selection Criterion:** Composite score weighting `at_risk_recall` (40%), `roc_auc` (35%), and `f1_score` (25%) — never accuracy alone.

---

## 2. Held-Out Synthetic Test Set Comparison (n = 240)

Measured by [train_models.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/evaluation/train_models.py) and stored in [metrics.json](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/evaluation/metrics.json):

| Model | Threshold | Accuracy | Precision | Recall | At-Risk Recall | F1-Score | ROC-AUC | Brier Score | Confusion Matrix `[[TN, FP], [FN, TP]]` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Logistic Regression | 0.357 | 0.7583 | 0.5867 | 0.6197 | 0.6197 | 0.6027 | 0.8252 | 0.1534 | `[[138, 31], [27, 44]]` |
| **Random Forest (Selected)** | **0.319** | **0.7583** | **0.5783** | **0.6761** | **0.6761** | **0.6234** | **0.8167** | **0.1585** | **`[[134, 35], [23, 48]]`** |
| XGBoost | 0.376 | 0.7583 | 0.5915 | 0.5915 | 0.5915 | 0.5915 | 0.8280 | 0.1545 | `[[140, 29], [29, 42]]` |

- **Fold-local SMOTE experiment (Logistic Regression CV mean recall):** `0.7843`
- **Selected Artifact:** `ai_engine/models/risk_model_v1.0.0.joblib` (`random_forest_v1.0.0`)

---

## 3. Inference Latency

Measured by [evaluate_models.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/evaluation/evaluate_models.py) and stored in [saved_model_eval.json](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/evaluation/saved_model_eval.json):
- **Batch latency (240 test rows):** `181.857 ms`
- **Single-student prediction median latency:** `117.727 ms` (well below the 5-second demo target)
- *Note:* External LLM API latency and hardware differ when `AI_OFFLINE_MODE=false`.

---

## 4. Fairness Audit Results

Measured by [fairness_report.py](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/evaluation/fairness_report.py) and stored in [fairness_report.json](file:///c:/Users/chala/OneDrive/Desktop/AIML_EduPath/ai_engine/evaluation/fairness_report.json):
- **Production dataset (`student_performance.csv`):** `fairness_assessed = false` because authorized demographic group columns are intentionally excluded from training data; `protected_attributes_excluded_from_model = true` (zero overlap with `PROTECTED_ATTRIBUTES`).
- **Synthetic subgroup stress test (`synthetic_cohort_tag`, `cohort_a` n=587, `cohort_b` n=613):**
  - `cohort_a`: precision `0.6127`, recall `0.744`, FPR `0.1885`, FNR `0.256`
  - `cohort_b`: precision `0.6577`, recall `0.7807`, FPR `0.1784`, FNR `0.2193`
  - Observed gaps: `recall_gap = 0.0367`, `precision_gap = 0.045`, `false_positive_rate_gap = 0.0101`, `false_negative_rate_gap = 0.0367`.

---

## 5. Known Limitations

1. Synthetic training data cannot capture institutional grading policies, regional curricula, or real demographic correlation patterns.
2. Proxy risks remain: `attendance_percentage` and `study_hours_per_week` may reflect commute, health, or caregiving constraints rather than academic disinterest.
3. All predictions are advisory only; `human_review_required` is triggered automatically on high risk, low confidence (`< 0.70`), >=2 missing features, or out-of-distribution inputs.
