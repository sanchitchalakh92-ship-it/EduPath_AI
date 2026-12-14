# Dataset Sources & Feature Mapping Documentation

All external datasets documented below were researched for schema alignment, feature behavior, and responsible-AI suitability. **Model training in this repository uses our documented synthetic generator (`synthetic_generator.py`), and synthetic evaluation metrics must never be presented as real-world educational accuracy.**

---

## 1. UCI Student Performance Dataset
- **Dataset Name:** Student Performance (Cortez & Silva, 2008)
- **Source URL:** https://archive.ics.uci.edu/dataset/320/student+performance
- **License:** Creative Commons Attribution 4.0 International (CC BY 4.0)
- **Features:** School, sex, age, address, family size, parent education/jobs, `studytime` (1–4 ordinal weekly study buckets), `failures` (past class failures), `absences` (0–93), `G1` (period 1 grade, 0–20), `G2` (period 2 grade, 0–20), extracurricular activities, internet access, health.
- **Target Variable:** `G3` (final grade, 0–20; often binarized as pass/fail `< 10`).
- **Dataset Limitations:**
  - Small sample size (395 Math, 649 Portuguese secondary-school students in Portugal).
  - High-school grading scale (0–20) differs from university internal marks (0–100).
  - Contains demographic/family columns (`sex`, `age`, `address`, `Pstatus`, `Medu`, `Fedu`) that must **not** be used as predictive features in EduPath AI due to fairness and privacy rules.
  - No assignment completion percentage or LMS engagement logs.
- **Suitability for EduPath AI:** High conceptual relevance for validating strong correlations between `G1/G2` (early internal marks), `absences` (inverse of attendance), `studytime`, and final performance; unsuitable for direct drop-in deployment without feature mapping and demographic exclusion.

### Feature Mapping (UCI -> EduPath Hackathon Schema)
| UCI Feature | EduPath Feature | Mapping / Transformation Notes |
|---|---|---|
| `absences` | `attendance_percentage` | Inverse proxy: `100 - min(100, absences * 100 / total_classes)` |
| `G1`, `G2` (0–20) | `internal_marks` avg (0–100) | Scaled `(G1 + G2) / 2 * 5` |
| `studytime` (1–4) | `study_hours_per_week` | Bucket midpoint mapping (`<2h`, `2-5h`, `5-10h`, `>10h`) |
| `failures` | `previous_performance` | Inverse penalty proxy combined with prior term average |
| `G3 < 10` | `at_risk` / `risk_level` | Mapped to binary at-risk target and 3-tier advisory risk (`low/medium/high`) |

---

## 2. Open University Learning Analytics Dataset (OULAD)
- **Dataset Name:** Open University Learning Analytics Dataset (Kuzilek et al., 2017)
- **Source URL:** https://analyse.kmi.open.ac.uk/open_dataset
- **License:** CC BY 4.0
- **Features:** Student demographics (excluded from prediction), course module/presentation, `assessments` & `studentAssessment` (submission dates, weighted assignment scores), `studentVle` (daily LMS clickstream interactions), `studentRegistration` (registration/unregistration dates).
- **Target Variable:** `final_result` (`Pass`, `Distinction`, `Fail`, `Withdrawn`).
- **Dataset Limitations:**
  - Distance-learning university clickstream logs do not directly map to physical classroom attendance.
  - Potential leakage if late-term withdrawal or post-exam assessment events are included before the prediction cutoff.
- **Suitability for EduPath AI:** Strong motivation for including `assignment_completion` and weekly engagement consistency (`study_hours_per_week`) while enforcing strict time-cutoff leakage prevention.

---

## 3. Predict Students' Dropout and Academic Success (UCI ID 697)
- **Dataset Name:** Predict Students' Dropout and Academic Success (Realinho et al., 2021)
- **Source URL:** https://archive.ics.uci.edu/dataset/697/predict+students+dropout+and+academic+success
- **License:** CC BY 4.0
- **Features:** Application mode, previous qualification grade, admission grade, 1st/2nd semester curricular units enrolled/approved/grade, tuition fee status, macroeconomic indicators, demographic attributes (excluded from prediction).
- **Target Variable:** `Target` (`Dropout`, `Enrolled`, `Graduate`).
- **Dataset Limitations:**
  - Contains socioeconomic and demographic fields (`Scholarship holder`, `Debtor`, `Gender`, `Age at enrollment`) that require strict exclusion or fairness auditing.
  - Semester-end unit counts reflect retrospective outcomes rather than early-semester internal marks.
- **Suitability for EduPath AI:** Useful for validating `previous_performance` and early semester internal evaluation signals (`curricular units grade` -> `internal_marks`).

---

## 4. O*NET Occupational Information Network (Career Role-Skill Reference)
- **Dataset Name:** O*NET Content Model / Occupation Technology Skills
- **Source URL:** https://www.onetonline.org/
- **License:** CC BY 4.0 (U.S. Department of Labor / O*NET Resource Center)
- **Features:** Occupation codes (SOC), core tasks, technology skills, knowledge domains, abilities.
- **Limitations:** Broad U.S. occupational taxonomy; student hackathon entry-level tech roles (e.g., AI Engineer, Full Stack Developer) require mapping to modern software/data sub-skills without fabricating salary or demand statistics.
- **Suitability for EduPath AI:** Primary reference basis for `role_skills.json` occupational descriptions and skill-role mappings.
