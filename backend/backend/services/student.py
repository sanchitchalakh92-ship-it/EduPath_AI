"""Shared student state: PII-free AI context and the closed-loop updates."""
import json
from db import one, many, run
from services import ai_gateway

def course_stats(uid):
    return many("""SELECT c.name AS course,
      (SELECT ROUND(100.0*AVG(present),1) FROM attendance a WHERE a.enrollment_id=e.id AND a.deleted_at IS NULL) AS attendance_pct,
      (SELECT ROUND(100.0*SUM(score)/SUM(max_score),1) FROM grades g WHERE g.enrollment_id=e.id AND g.deleted_at IS NULL) AS marks_pct
      FROM enrollments e JOIN courses c ON c.id=e.course_id
      WHERE e.student_id=? AND e.deleted_at IS NULL AND c.deleted_at IS NULL ORDER BY c.id""", uid)

def skills_of(uid):
    return many("SELECT name,proficiency,verified,source FROM skills WHERE user_id=? AND deleted_at IS NULL ORDER BY name", uid)

def all_roles():
    return [{**r, "required_skills": json.loads(r["required_skills"])} for r in many("SELECT * FROM roles ORDER BY id")]

def profile(uid):
    p = one("""SELECT p.*, r.name AS target_role FROM student_profiles p
               LEFT JOIN roles r ON r.id=p.target_role_id WHERE p.user_id=?""", uid)
    p["weak_subjects"] = json.loads(p["weak_subjects"])
    p.pop("deleted_at")
    return p

def context(uid):
    """No name, email or ids. Only what the models need."""
    p = profile(uid)
    plan = one("""SELECT ROUND(100.0*AVG(completed),1) AS pct FROM learning_plan_items WHERE deleted_at IS NULL AND plan_id=
                  (SELECT MAX(id) FROM learning_plans WHERE user_id=? AND deleted_at IS NULL)""", uid)
    interview = one("SELECT ROUND(AVG(overall_score),1) AS s FROM interview_sessions WHERE user_id=? AND status='completed'", uid)
    return {"program": p["program"], "semester": p["semester"], "courses": course_stats(uid),
            "weak_subjects": p["weak_subjects"], "skills": skills_of(uid),
            "target_role": next((r for r in all_roles() if r["id"] == p["target_role_id"]), None),
            "plan_completion_pct": plan["pct"], "interview_avg": interview["s"]}

def refresh_weak_subjects(uid):
    weak = [c["course"] for c in course_stats(uid) if c["marks_pct"] is not None and c["marks_pct"] < 50]
    run("UPDATE student_profiles SET weak_subjects=? WHERE user_id=?", json.dumps(weak), uid)

def upsert_skill(uid, name, source, proficiency=1, verified=False):
    """Verification is sticky: an unverified source never downgrades a verified skill."""
    run("""INSERT INTO skills(user_id,name,proficiency,verified,source) VALUES (?,?,?,?,?)
      ON CONFLICT(user_id,name) DO UPDATE SET
        proficiency=CASE WHEN skills.verified AND NOT excluded.verified AND skills.deleted_at IS NULL
                    THEN skills.proficiency ELSE excluded.proficiency END,
        source=CASE WHEN skills.verified AND NOT excluded.verified AND skills.deleted_at IS NULL
                    THEN skills.source ELSE excluded.source END,
        verified=CASE WHEN skills.deleted_at IS NULL THEN MAX(skills.verified,excluded.verified) ELSE excluded.verified END,
        deleted_at=NULL""", uid, name.strip(), proficiency, int(verified), source)

def predict_risk(uid):
    result = ai_gateway.call(uid, "predict_risk", context(uid))
    d = result["data"]
    old = one("SELECT risk_level FROM student_profiles WHERE user_id=?", uid)["risk_level"]
    last = one("SELECT level,score FROM risk_predictions WHERE user_id=? ORDER BY id DESC LIMIT 1", uid)
    if not result["cached"] or not last or (last["level"], last["score"]) != (d["level"], d["score"]):
        run("INSERT INTO risk_predictions(user_id,score,level,reasons,model_version,source) VALUES (?,?,?,?,?,?)",
            uid, d["score"], d["level"], json.dumps(d["reasons"]), result["model_version"], result["source"])
    if old != d["level"]:
        run("UPDATE student_profiles SET risk_level=? WHERE user_id=?", d["level"], uid)
        run("INSERT INTO notifications(user_id,message) VALUES (?,?)", uid,
            f"Your risk level changed from {old or 'not assessed'} to {d['level']}.")
    return result
