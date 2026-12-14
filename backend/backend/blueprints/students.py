import io, zipfile, re
from typing import Optional, Literal
from flask import Blueprint, g, request
from pydantic import Field
from pypdf import PdfReader
from core import Body, body, ok, APIError, auth, require_student, forbidden, not_found
from db import db, one, many, run, audit
from services.privacy import redact
from services import student as svc

bp = Blueprint("students", __name__, url_prefix="/api")

class ProfileIn(Body):
    full_name: Optional[str] = Field(None, min_length=2, max_length=80)
    program: Optional[str] = Field(None, max_length=80)
    semester: Optional[int] = Field(None, ge=1, le=12)
    interests: Optional[str] = Field(None, max_length=300)
    target_role_id: Optional[int] = None

class SkillIn(Body):
    name: str = Field(min_length=1, max_length=50)
    proficiency: int = Field(1, ge=1, le=5)
    verified: bool = False

class SkillsIn(Body):
    skills: list[SkillIn] = Field(min_length=1, max_length=30)

@bp.get("/roles")
@auth()
def roles():
    return ok(svc.all_roles())

@bp.get("/students/<int:sid>")
@auth()
def get_student(sid):
    require_student(sid)
    return ok({"profile": svc.profile(sid), "skills": svc.skills_of(sid), "courses": svc.course_stats(sid)})

@bp.patch("/students/<int:sid>")
@auth("student", "admin")
def update_student(sid):
    require_student(sid)
    changes = body(ProfileIn).model_dump(exclude_unset=True)
    if not changes:
        raise APIError(422, "validation_error", "Nothing to update")
    if "full_name" in changes and changes["full_name"] is None:
        raise APIError(422, "validation_error", "full_name cannot be null")
    if changes.get("target_role_id") is not None and not one("SELECT 1 FROM roles WHERE id=?", changes["target_role_id"]):
        raise not_found("Role")
    # column names come from the pydantic model, never from the client
    run(f"UPDATE student_profiles SET {','.join(k + '=?' for k in changes)} WHERE user_id=?", *changes.values(), sid)
    audit(g.user["id"], "update", "profile", sid)
    db().commit()
    return ok(svc.profile(sid))

@bp.delete("/students/<int:sid>")
@auth("admin")
def delete_student(sid):
    require_student(sid)
    run("UPDATE users SET deleted_at=CURRENT_TIMESTAMP WHERE id=?", sid)
    run("UPDATE student_profiles SET deleted_at=CURRENT_TIMESTAMP WHERE user_id=?", sid)
    audit(g.user["id"], "delete", "student", sid)
    db().commit()
    return ok({"deleted": sid})

@bp.put("/students/<int:sid>/skills")
@auth()
def update_skills(sid):
    require_student(sid)
    staff = g.user["role"] != "student"
    for s in body(SkillsIn).skills:
        if s.verified and not staff:
            raise forbidden()
        svc.upsert_skill(sid, s.name, "faculty" if staff else "self", s.proficiency, s.verified)
    audit(g.user["id"], "update", "skills", sid)
    db().commit()
    return ok(svc.skills_of(sid))

@bp.delete("/students/<int:sid>/skills/<name>")
@auth("student", "admin")
def delete_skill(sid, name):
    require_student(sid)
    if not run("UPDATE skills SET deleted_at=CURRENT_TIMESTAMP WHERE user_id=? AND name=? AND deleted_at IS NULL", sid, name).rowcount:
        raise not_found("Skill")
    db().commit()
    return ok({"deleted": name})

def extract_text(filename, raw):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    try:
        if ext == "pdf" and raw.startswith(b"%PDF-"):
            pages = PdfReader(io.BytesIO(raw)).pages
            if len(pages) > 10:
                raise ValueError
            return "\n".join(p.extract_text() or "" for p in pages)
        if ext == "docx" and raw.startswith(b"PK"):
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                if z.getinfo("word/document.xml").file_size > 5_000_000:
                    raise ValueError
                xml = z.read("word/document.xml").decode("utf-8")
            return re.sub(r"<[^>]+>", "", xml.replace("</w:p>", "\n"))
        if ext == "txt" and b"\0" not in raw:
            return raw.decode("utf-8")
    except Exception:
        raise APIError(422, "bad_file", "The file could not be read")
    raise APIError(422, "bad_file_type", "Upload a real PDF, DOCX or UTF-8 TXT file")

@bp.post("/students/<int:sid>/resume")
@auth("student")
def upload_resume(sid):
    require_student(sid)
    file = request.files.get("file")
    if not file or not file.filename:
        raise APIError(400, "no_file", "Send multipart/form-data with a 'file' field")
    text = extract_text(file.filename, file.read()).strip()
    if len(text) < 50:
        raise APIError(422, "empty_resume", "No readable text found (scanned images are not supported)")
    clean = redact(text[:20000], svc.profile(sid)["full_name"])
    rid = run("INSERT INTO resumes(user_id,text_redacted) VALUES (?,?)", sid, clean).lastrowid
    audit(g.user["id"], "upload", "resume", rid)
    db().commit()
    return ok({"resume_id": rid, "characters": len(clean)}, 201)

@bp.get("/students/<int:sid>/interviews")
@auth()
def interviews(sid):
    require_student(sid)
    sessions = many("""SELECT id,role_name,status,overall_score,created_at FROM interview_sessions
                       WHERE user_id=? AND deleted_at IS NULL ORDER BY id DESC""", sid)
    for s in sessions:
        s["turns"] = many("""SELECT turn_no,skill,question,answer,score,feedback,source FROM interview_turns
                             WHERE session_id=? ORDER BY turn_no""", s["id"])
    return ok(sessions)

@bp.get("/students/<int:sid>/history")
@auth()
def history(sid):
    require_student(sid)
    return ok({
        "risk": many("SELECT score,level,source,model_version,created_at FROM risk_predictions WHERE user_id=? ORDER BY id DESC LIMIT 50", sid),
        "recommendations": many("SELECT role_name,match_score,source,created_at FROM recommendations WHERE user_id=? ORDER BY id DESC LIMIT 30", sid)})

@bp.get("/students/<int:sid>/learning-plan")
@auth()
def learning_plan(sid):
    require_student(sid)
    return ok(many("""SELECT id,plan_id,title,skill,week,completed FROM learning_plan_items WHERE deleted_at IS NULL AND plan_id=
      (SELECT MAX(id) FROM learning_plans WHERE user_id=? AND deleted_at IS NULL) ORDER BY week,id""", sid))

class ItemIn(Body):
    completed: bool

@bp.patch("/learning-items/<int:item_id>")
@auth("student")
def complete_item(item_id):
    d = body(ItemIn)
    if not run("""UPDATE learning_plan_items SET completed=? WHERE id=? AND deleted_at IS NULL AND plan_id IN
                  (SELECT id FROM learning_plans WHERE user_id=?)""", int(d.completed), item_id, g.user["id"]).rowcount:
        raise not_found("Learning item")
    db().commit()
    return ok({"id": item_id, "completed": d.completed})

@bp.get("/notifications")
@auth()
def notifications():
    return ok(many("SELECT id,message,is_read,created_at FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 50", g.user["id"]))


@bp.get("/dashboard/student")
@auth("student", "admin")
def student_dashboard():
    sid = g.user["id"]
    prof = svc.profile(sid) or {}
    courses = svc.course_stats(sid)
    latest_risk = one(
        "SELECT score, level, reasons, created_at FROM risk_predictions WHERE user_id=? ORDER BY id DESC LIMIT 1",
        sid,
    )
    recs = many(
        "SELECT role_name, match_score, missing_skills FROM recommendations WHERE user_id=? ORDER BY id DESC LIMIT 3",
        sid,
    )
    plan_items = many(
        """SELECT title, skill, week, completed FROM learning_plan_items
           WHERE deleted_at IS NULL AND plan_id=(SELECT MAX(id) FROM learning_plans WHERE user_id=? AND deleted_at IS NULL)
           ORDER BY week, id""",
        sid,
    )
    completed_count = sum(1 for item in plan_items if item["completed"])
    total_count = len(plan_items)
    next_item = next((item for item in plan_items if not item["completed"]), None)
    latest_iv = one(
        "SELECT role_name, overall_score, created_at FROM interview_sessions WHERE user_id=? AND deleted_at IS NULL ORDER BY id DESC LIMIT 1",
        sid,
    )

    risk_score = round(float(latest_risk["score"]), 1) if latest_risk else 25
    risk_level = (latest_risk["level"] if latest_risk else (prof.get("risk_level") or "low")).title()
    avg_marks = (
        round(sum(c["avg_grade_pct"] or 0 for c in courses) / len(courses), 1)
        if courses
        else 75
    )
    avg_att = (
        round(sum(c["attendance_pct"] or 0 for c in courses) / len(courses), 1)
        if courses
        else 85
    )

    return ok(
        {
            "studentName": prof.get("full_name") or g.user["email"].split("@")[0],
            "semester": f"Semester {prof.get('semester') or 1} • {prof.get('program') or 'B.Tech CSE'}",
            "summaryCards": {
                "academicRisk": {
                    "score": risk_score,
                    "category": risk_level,
                    "summary": "Synced from your database profile and recent academic assessments.",
                    "confidence": 0.85 if latest_risk else 0.6,
                },
                "careerReadiness": {
                    "score": round(float(recs[0]["match_score"]), 1) if recs else 60,
                    "delta": "Synced with profile",
                    "summary": f"Top match: {recs[0]['role_name']}" if recs else "Complete skills and resume analysis to compute readiness.",
                },
                "nextLearningTask": {
                    "title": next_item["title"] if next_item else "Generate your personalized learning path",
                    "weekLabel": f"Week {next_item['week']}" if next_item else "Getting Started",
                    "estimatedMinutes": 45,
                    "link": "learning-path.html",
                },
                "recentInterviewScore": {
                    "score": round(float(latest_iv["overall_score"]), 1) if latest_iv and latest_iv["overall_score"] is not None else 0,
                    "role": latest_iv["role_name"] if latest_iv else "No interview yet",
                    "date": str(latest_iv["created_at"])[:10] if latest_iv else "-",
                    "summary": "Recent mock interview summary." if latest_iv else "Start a mock interview to track your score.",
                },
            },
            "academicOverview": {
                "labels": [c["code"] for c in courses] or ["Current"],
                "marksPct": [round(float(c["avg_grade_pct"] or 0), 1) for c in courses] or [avg_marks],
                "attendancePct": [round(float(c["attendance_pct"] or 0), 1) for c in courses] or [avg_att],
                "strengths": [f"{c['name']} ({round(c['avg_grade_pct'] or 0)}%)" for c in courses if (c["avg_grade_pct"] or 0) >= 75] or ["Profile active in database"],
                "focusAreas": prof.get("weak_subjects") or ["Keep attendance and assignments steady"],
            },
            "careerSnapshot": [
                {
                    "role": r["role_name"],
                    "matchPct": round(float(r["match_score"]), 1),
                    "gapCount": len(__import__("json").loads(r["missing_skills"] or "[]")),
                }
                for r in recs
            ],
            "learningProgress": {
                "completedTasks": completed_count,
                "totalTasks": total_count,
                "overallPct": round((completed_count / total_count) * 100) if total_count else 0,
                "streakWeeks": 1,
            },
            "deadlines": [],
            "nextActions": [
                {"title": "Review Performance Prediction", "impact": "Inspect risk & what-if habits", "href": "performance.html"},
                {"title": "Analyze Your Resume", "impact": "Sync claimed skills with profile", "href": "resume-analyzer.html"},
            ],
        }
    )

@bp.post("/notifications/<int:nid>/read")
@auth()
def read_notification(nid):
    if not run("UPDATE notifications SET is_read=1 WHERE id=? AND user_id=?", nid, g.user["id"]).rowcount:
        raise not_found("Notification")
    db().commit()
    return ok({"id": nid, "is_read": True})
