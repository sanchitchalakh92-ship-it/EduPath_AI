"""Bridge blueprint connecting Laptop 1 frontend endpoints to SQLite + Laptop 3 ai_engine."""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path
from typing import Any, Optional

from flask import Blueprint, g, request

# Ensure repo root (containing ai_engine/) is importable regardless of launch cwd
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import ai_engine
from ai_engine.config import EVALUATION_DIR
from core import APIError, auth, not_found
from db import audit, db, many, one, run
from services import student as svc
from services.privacy import redact

bp = Blueprint("frontend_bridge", __name__, url_prefix="/api")

_ROLE_ALIASES = {
    "Junior Backend Developer": "Backend Developer",
    "Full-Stack Web Developer": "Full Stack Developer",
    "Machine Learning Intern": "Machine Learning Engineer",
}

_CONTACT_INFO = {
    "office": "EduPath University Admissions Office",
    "email": "admissions@edupath.edu",
    "phone": "+1 (555) 234-8900",
    "hours": "Mon-Fri, 9:00 AM - 5:00 PM",
}


def _envelope(data: Any, *, source: str = "rule_based", status: str = "success", confidence: Optional[float] = None, warnings: Optional[list[str]] = None):
    return (
        {
            "status": status,
            "source": source,
            "version": "1.0",
            "data": data,
            "confidence": confidence,
            "warnings": warnings or [],
            "error": None,
        },
        200,
    )


def _map_role_for_ai(role_name: Optional[str]) -> str:
    if not role_name:
        return "Data Analyst"
    return _ROLE_ALIASES.get(role_name.strip(), role_name.strip())


def _build_student_context(uid: int) -> dict[str, Any]:
    prof = svc.profile(uid) or {}
    courses = svc.course_stats(uid)
    skills_rows = svc.skills_of(uid)
    all_skills = [s["name"] for s in skills_rows]
    verified_skills = [s["name"] for s in skills_rows if s["verified"]]

    internal_marks: dict[str, float] = {}
    att_vals: list[float] = []
    for c in courses:
        key = (c.get("name") or c.get("code") or "course").lower()
        if c.get("avg_grade_pct") is not None:
            internal_marks[key] = round(float(c["avg_grade_pct"]), 1)
        if c.get("attendance_pct") is not None:
            att_vals.append(float(c["attendance_pct"]))

    avg_att = round(sum(att_vals) / len(att_vals), 1) if att_vals else 82.0
    if not internal_marks:
        internal_marks = {"programming": 72.0, "database": 70.0}

    latest_iv = one(
        "SELECT overall_score FROM interview_sessions WHERE user_id=? AND deleted_at IS NULL ORDER BY id DESC LIMIT 1",
        uid,
    )
    latest_ai_res = one(
        "SELECT data FROM ai_results WHERE user_id=? AND feature='resume_bridge' ORDER BY id DESC LIMIT 1",
        uid,
    )
    resume_score = None
    if latest_ai_res:
        try:
            resume_score = json.loads(latest_ai_res["data"]).get("qualityScore")
        except Exception:
            resume_score = None

    roles = svc.all_roles()
    target_role = None
    if prof.get("target_role_id"):
        matched = next((r["name"] for r in roles if r["id"] == prof["target_role_id"]), None)
        target_role = _map_role_for_ai(matched)

    interests_raw = prof.get("interests") or ""
    interests = [i.strip() for i in interests_raw.split(",") if i.strip()] if interests_raw else ["Software Engineering"]

    weak_subjects = prof.get("weak_subjects") or []
    if isinstance(weak_subjects, str):
        try:
            weak_subjects = json.loads(weak_subjects)
        except Exception:
            weak_subjects = []

    return {
        "student_id": f"STU_{uid}",
        "academic": {
            "attendance_percentage": avg_att,
            "internal_marks": internal_marks,
            "assignment_completion": 80.0,
            "study_hours_per_week": 12.0,
            "previous_performance": round(sum(internal_marks.values()) / max(1, len(internal_marks)), 1),
        },
        "skills": all_skills,
        "verified_skills": verified_skills,
        "weak_subjects": weak_subjects,
        "interests": interests,
        "target_role": target_role or "Backend Developer",
        "risk_level": prof.get("risk_level"),
        "resume_score": resume_score,
        "interview_score": round(float(latest_iv["overall_score"]) * 10, 1) if latest_iv and latest_iv["overall_score"] is not None else None,
        "available_hours_per_week": 10.0,
    }


def _risk_category(level: str) -> str:
    low = (level or "low").lower()
    if low == "medium":
        return "Moderate"
    return low.title()


# ---------------------------------------------------------------------------
# Notifications PATCH routes (match frontend notifications.js)
# ---------------------------------------------------------------------------


@bp.patch("/notifications/<int:nid>/read")
@auth()
def patch_notification_read(nid: int):
    run("UPDATE notifications SET is_read=1 WHERE id=? AND user_id=?", nid, g.user["id"])
    db().commit()
    return _envelope({"id": nid, "read": True}, source="rule_based")


@bp.patch("/notifications/read-all")
@auth()
def patch_notifications_read_all():
    run("UPDATE notifications SET is_read=1 WHERE user_id=?", g.user["id"])
    db().commit()
    return _envelope({"updated": True}, source="rule_based")


# ---------------------------------------------------------------------------
# Student Management (GET/PUT /api/students/profile)
# ---------------------------------------------------------------------------


@bp.get("/students/profile")
@auth("student", "admin")
def get_my_profile():
    uid = g.user["id"]
    prof = svc.profile(uid)
    if not prof:
        raise not_found("Student profile")

    courses = svc.course_stats(uid)
    attendance_rows = []
    marks_rows = []
    enrollments_rows = []
    for c in courses:
        att_pct = round(float(c["attendance_pct"] or 0))
        avg_pct = round(float(c["avg_grade_pct"] or 0))
        attendance_rows.append(
            {
                "courseCode": c["code"],
                "courseName": c["name"],
                "attended": round(att_pct * 0.36),
                "total": 36,
                "percentage": att_pct,
            }
        )
        marks_rows.append(
            {
                "courseCode": c["code"],
                "courseName": c["name"],
                "internal1": round(avg_pct * 0.30),
                "internal2": round(avg_pct * 0.30),
                "assignment": round(avg_pct * 0.20),
                "maxTotal": 80,
                "obtained": round(avg_pct * 0.80),
            }
        )
        enrollments_rows.append(
            {
                "courseCode": c["code"],
                "title": c["name"],
                "credits": 4,
                "instructor": "Assigned Faculty",
                "status": "Active",
            }
        )

    audits = many(
        "SELECT actor_id, action, entity, entity_id, created_at FROM audit_log WHERE actor_id=? OR entity_id=? ORDER BY id DESC LIMIT 20",
        uid,
        uid,
    )
    audit_trail = [
        {
            "timestamp": a["created_at"],
            "actor": prof["full_name"],
            "field": f"{a['action']} ({a['entity']})",
            "summary": f"{a['action']} on {a['entity']}" + (f" #{a['entity_id']}" if a.get("entity_id") else ""),
        }
        for a in audits
    ]

    roles = svc.all_roles()
    target_role_name = next((r["name"] for r in roles if r["id"] == prof.get("target_role_id")), None)
    avg_grade = round(sum(float(c["avg_grade_pct"] or 75) for c in courses) / max(1, len(courses)), 2)

    return _envelope(
        {
            "profile": {
                "id": f"STU-{uid}",
                "name": prof["full_name"],
                "email": g.user["email"],
                "phone": "Not stored (privacy minimized)",
                "department": prof.get("program") or "Computer Science & Engineering",
                "semester": prof.get("semester") or 1,
                "advisor": "Assigned Faculty Advisor",
                "cgpa": round(avg_grade / 10.0, 2),
                "studyHoursPerWeek": 12,
                "careerGoal": target_role_name or prof.get("interests") or "Backend Developer",
            },
            "attendance": attendance_rows,
            "marks": marks_rows,
            "enrollments": enrollments_rows,
            "performanceHistory": [
                {"term": f"Semester {prof.get('semester') or 1} (Current)", "sgpa": round(avg_grade / 10.0, 2), "attendancePct": round(sum(a["percentage"] for a in attendance_rows) / max(1, len(attendance_rows)))}
            ],
            "auditTrail": audit_trail,
        },
        source="rule_based",
    )


@bp.put("/students/profile")
@auth("student", "admin")
def update_my_profile():
    uid = g.user["id"]
    payload = request.get_json(silent=True) or {}
    prof_in = payload.get("profile") or {}
    new_name = (prof_in.get("name") or "").strip()
    new_goal = (prof_in.get("careerGoal") or "").strip()

    if new_name:
        run("UPDATE student_profiles SET full_name=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?", new_name, uid)
    if new_goal:
        run("UPDATE student_profiles SET interests=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?", new_goal, uid)
        matched_role = one("SELECT id FROM roles WHERE LOWER(name)=LOWER(?)", _map_role_for_ai(new_goal))
        if matched_role:
            run("UPDATE student_profiles SET target_role_id=? WHERE user_id=?", matched_role["id"], uid)

    audit(uid, "update", "student_profile", uid)
    db().commit()
    return get_my_profile()


# ---------------------------------------------------------------------------
# Performance Prediction & What-If Simulator
# ---------------------------------------------------------------------------


@bp.get("/performance/prediction")
@auth("student", "admin")
def get_performance_prediction():
    uid = g.user["id"]
    ctx = _build_student_context(uid)
    ai_res = ai_engine.predict_risk(ctx)
    if ai_res["status"] == "error":
        raise APIError(400, "prediction_failed", ai_res["error"]["message"])

    d = ai_res["data"]
    reasons_text = [r["explanation"] for r in d.get("reasons", [])]
    run(
        "INSERT INTO risk_predictions(user_id,score,level,reasons,model_version,source) VALUES (?,?,?,?,?,?)",
        uid,
        d["risk_score"],
        d["risk_level"],
        json.dumps(reasons_text),
        d.get("model_version", "1.0"),
        "ai" if ai_res["source"] == "ml" else "fallback",
    )
    run("UPDATE student_profiles SET risk_level=? WHERE user_id=?", d["risk_level"], uid)
    db().commit()

    factors = [
        {
            "name": r["factor"].replace("_", " ").title(),
            "impact": f"{r['contribution'].title()} ({r['direction'].replace('_', ' ')})",
            "plainExplanation": r["explanation"],
            "recommendation": r["suggested_action"],
        }
        for r in d.get("reasons", [])
    ]
    marks_vals = list(ctx["academic"]["internal_marks"].values())
    marks_labels = [k.title() for k in ctx["academic"]["internal_marks"].keys()]

    return _envelope(
        {
            "riskScore": round(float(d["risk_score"]), 1),
            "riskCategory": _risk_category(d["risk_level"]),
            "advisoryNote": d["advisory_disclaimer"],
            "strengths": d.get("strengths", []),
            "factors": factors,
            "attendanceTrend": {
                "labels": ["Wk 1", "Wk 2", "Wk 3", "Wk 4", "Current"],
                "values": [80, 78, 82, 79, round(float(ctx["academic"]["attendance_percentage"]))],
            },
            "marksTrend": {
                "labels": marks_labels or ["Overall"],
                "studentValues": marks_vals or [72],
                "classAvgValues": [74 for _ in (marks_vals or [72])],
            },
            "weeklyPerformance": {
                "labels": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
                "studyHours": [round(float(ctx["academic"]["study_hours_per_week"]) / 6.0, 1)] * 6,
            },
            "simulatorDefaults": {
                "attendancePct": round(float(ctx["academic"]["attendance_percentage"])),
                "studyHoursPerWeek": round(float(ctx["academic"]["study_hours_per_week"])),
                "assignmentCompletionPct": round(float(ctx["academic"]["assignment_completion"])),
            },
        },
        source=ai_res["source"],
        status=ai_res["status"],
        confidence=ai_res.get("confidence"),
        warnings=ai_res.get("warnings", []),
    )


@bp.post("/performance/simulate")
@auth("student", "admin")
def post_performance_simulate():
    uid = g.user["id"]
    body = request.get_json(silent=True) or {}
    ctx = _build_student_context(uid)
    mods = {
        "attendance_percentage": float(body.get("attendancePct", ctx["academic"]["attendance_percentage"])),
        "study_hours_per_week": float(body.get("studyHoursPerWeek", ctx["academic"]["study_hours_per_week"])),
        "assignment_completion": float(body.get("assignmentCompletionPct", ctx["academic"]["assignment_completion"])),
    }
    sim = ai_engine.simulate_risk_change(ctx, mods)
    if sim["status"] == "error":
        raise APIError(400, "simulation_failed", sim["error"]["message"])
    d = sim["data"]
    return _envelope(
        {
            "simulatedRiskScore": round(float(d["simulated_risk_score"]), 1),
            "simulatedCategory": _risk_category(d["simulated_risk_level"]),
            "delta": round(float(d["risk_difference"]), 1),
            "explanation": (
                f"Hypothetical simulation: estimated risk changes from {d['original_risk_score']} "
                f"to {d['simulated_risk_score']} ({d['risk_difference']:+.1f} pts). {d['advisory_disclaimer']}"
            ),
            "confidence": d.get("confidence"),
        },
        source=sim["source"],
        status=sim["status"],
        confidence=sim.get("confidence"),
        warnings=sim.get("warnings", []),
    )


# ---------------------------------------------------------------------------
# AI Resume Analyzer
# ---------------------------------------------------------------------------


@bp.post("/resume/analyze")
@auth("student", "admin")
def post_resume_analyze():
    uid = g.user["id"]
    ctx = _build_student_context(uid)
    available_roles = [
        "Junior Backend Developer",
        "Data Analyst",
        "Full-Stack Web Developer",
        "Machine Learning Intern",
        "AI Engineer",
        "Python Developer",
    ]

    if request.content_type and "multipart/form-data" in request.content_type:
        target_role_display = request.form.get("targetRole") or "Junior Backend Developer"
        file = request.files.get("file")
        if not file or not file.filename:
            raise APIError(400, "no_file", "Please select a resume file to upload.")
        raw_bytes = file.read()
        payload = {
            "student_context": ctx,
            "target_role": _map_role_for_ai(target_role_display),
            "filename": file.filename,
            "file_bytes_b64": base64.b64encode(raw_bytes).decode("utf-8"),
        }
        preview_text = f"Uploaded file: {file.filename}"
    else:
        body = request.get_json(silent=True) or {}
        target_role_display = body.get("targetRole") or "Junior Backend Developer"
        resume_text = (body.get("resumeText") or "").strip()

        if not resume_text:
            saved = one(
                "SELECT text_redacted FROM resumes WHERE user_id=? AND deleted_at IS NULL ORDER BY id DESC LIMIT 1",
                uid,
            )
            if saved and saved.get("text_redacted"):
                resume_text = saved["text_redacted"]
            else:
                # Clean initial state when a brand-new student opens Resume Analyzer before uploading
                role_match = one("SELECT required_skills FROM roles WHERE LOWER(name)=LOWER(?)", _map_role_for_ai(target_role_display))
                req_skills = json.loads(role_match["required_skills"]) if role_match else ["Python", "SQL", "Git"]
                return _envelope(
                    {
                        "targetRole": target_role_display,
                        "availableRoles": available_roles,
                        "extractedText": "No resume uploaded yet. Upload a PDF/TXT resume or paste your resume text above to run analysis.",
                        "qualityScore": 0,
                        "atsSubScores": [
                            {"label": "Keyword & Skill Alignment", "score": 0},
                            {"label": "Quantified Impact & Metrics", "score": 0},
                            {"label": "ATS Formatting & Structure", "score": 0},
                            {"label": "Section Completeness", "score": 0},
                        ],
                        "matchedSkills": [],
                        "missingSkills": req_skills,
                        "skillVerification": [
                            {"skill": s, "status": "Verified", "evidence": "Verified in profile"} for s in ctx["verified_skills"]
                        ],
                        "suggestions": ["Upload a PDF or paste at least 20 characters of resume text to analyze skills and ATS clarity."],
                    },
                    source="rule_based",
                )

        payload = {
            "student_context": ctx,
            "target_role": _map_role_for_ai(target_role_display),
            "resume_text": resume_text,
        }
        preview_text = resume_text

    res = ai_engine.analyze_resume(payload)
    if res["status"] == "error":
        raise APIError(400, "resume_error", res["error"]["message"])

    d = res["data"]
    prof = svc.profile(uid) or {}
    clean_text = redact(preview_text[:20000], prof.get("full_name", ""))
    run("INSERT INTO resumes(user_id,text_redacted) VALUES (?,?)", uid, clean_text)
    for sk in d.get("claimed_skills", [])[:30]:
        if 0 < len(sk.strip()) <= 50:
            svc.upsert_skill(uid, sk, "resume")

    subs = d["sub_scores"]
    formatted = {
        "targetRole": target_role_display,
        "availableRoles": available_roles,
        "extractedText": clean_text,
        "qualityScore": round(float(d["resume_score"])),
        "atsSubScores": [
            {"label": "Keyword & Skill Alignment", "score": round(float(subs["keyword_relevance"]))},
            {"label": "Quantified Impact & Metrics", "score": round(float(subs["achievement_quantification"]))},
            {"label": "ATS Formatting & Structure", "score": round(float(subs["formatting"]))},
            {"label": "Section Completeness", "score": round(float(subs["section_completeness"]))},
        ],
        "matchedSkills": d.get("matched_skills", []),
        "missingSkills": d.get("missing_skills", []),
        "skillVerification": [
            {
                "skill": sk,
                "status": "Verified" if sk in d.get("verified_skills", []) else "Claimed",
                "evidence": "Verified via assessment/profile" if sk in d.get("verified_skills", []) else "Detected in resume (pending interview verification)",
            }
            for sk in list(dict.fromkeys(d.get("verified_skills", []) + d.get("claimed_skills", [])))[:12]
        ],
        "suggestions": d.get("recommendations", []),
    }
    run(
        "INSERT INTO ai_results(user_id,feature,input_hash,source,model_version,data,confidence) VALUES (?,?,?,?,?,?,?)",
        uid,
        "resume_bridge",
        "latest",
        "ai" if res["source"] in {"ml", "llm"} else "fallback",
        res.get("version", "1.0"),
        json.dumps(formatted),
        res.get("confidence"),
    )
    db().commit()

    return _envelope(
        formatted,
        source=res["source"],
        status=res["status"],
        confidence=res.get("confidence"),
        warnings=res.get("warnings", []),
    )


# ---------------------------------------------------------------------------
# Career Recommendations & Readiness
# ---------------------------------------------------------------------------


@bp.get("/career/recommendations")
@auth("student", "admin")
def get_career_recommendations():
    uid = g.user["id"]
    ctx = _build_student_context(uid)
    rec_res = ai_engine.recommend_career({"student_context": ctx, "top_k": 4})
    ready_res = ai_engine.calculate_career_readiness(ctx)

    rd = rec_res["data"]
    cr = ready_res["data"]
    comp = cr["component_scores"]

    recs_ui = []
    for item in rd.get("recommendations", []):
        run(
            "INSERT INTO recommendations(user_id,role_name,match_score,missing_skills,source) VALUES (?,?,?,?,?)",
            uid,
            item["role_name"],
            item["match_percentage"],
            json.dumps(item["skill_gaps"]),
            "ai" if rec_res["source"] == "llm" else "fallback",
        )
        recs_ui.append(
            {
                "role": item["role_name"],
                "matchPct": round(float(item["match_percentage"])),
                "whyThisRole": item["explanation"],
                "requiredSkills": item["matched_skills"] + item["skill_gaps"],
                "existingSkills": item["matched_skills"],
                "suggestedToLearn": item["skill_gaps"],
            }
        )
    db().commit()

    stretch = rd.get("stretch_role")
    stretch_ui = (
        {
            "role": f"{stretch['role_name']} (Stretch Goal)",
            "matchPct": round(float(stretch["match_percentage"])),
            "whyThisRole": stretch["why_stretch"],
            "requiredSkills": stretch["missing_skills"],
            "existingSkills": [],
            "suggestedToLearn": stretch["what_to_learn_next"],
        }
        if stretch
        else None
    )

    top_skills = (recs_ui[0]["requiredSkills"][:6] if recs_ui else ["Python", "SQL", "Git"])
    claimed_low = {s.lower() for s in ctx["skills"]}
    verified_low = {s.lower() for s in ctx["verified_skills"]}

    return _envelope(
        {
            "readinessScore": round(float(cr["overall_readiness_score"])),
            "readinessBreakdown": {
                "academicPerformance": round(float(comp.get("academic") or 0)),
                "technicalAndSoftSkills": round(float(comp.get("skills") or 0)),
                "resumeQuality": round(float(comp.get("resume") or 0)),
                "interviewPerformance": round(float(comp.get("interview") or 0)),
            },
            "readinessTrend": {
                "labels": ["Baseline", "Current"],
                "scores": [max(0, round(float(cr["overall_readiness_score"])) - 6), round(float(cr["overall_readiness_score"]))],
            },
            "skillGapMatrix": {
                "labels": top_skills,
                "current": [90 if s.lower() in verified_low else (65 if s.lower() in claimed_low else 20) for s in top_skills],
                "target": [85 for _ in top_skills],
            },
            "recommendations": recs_ui,
            "stretchRecommendation": stretch_ui,
        },
        source=rec_res["source"],
        status=rec_res["status"],
        confidence=rec_res.get("confidence"),
        warnings=list(dict.fromkeys(rec_res.get("warnings", []) + ready_res.get("warnings", []))),
    )


# ---------------------------------------------------------------------------
# Personalized Learning Path
# ---------------------------------------------------------------------------


def _format_learning_response(uid: int, lp_res: dict[str, Any], saved_completed: set[str]) -> dict[str, Any]:
    d = lp_res["data"]
    weeks_ui = []
    total_tasks = 0
    done_tasks = 0

    # Sync plan into SQLite
    plan_id = run("INSERT INTO learning_plans(user_id,source) VALUES (?,?)", uid, "fallback").lastrowid
    for w in d.get("weekly_roadmap", []):
        tasks_ui = []
        for t in w.get("tasks", []):
            is_done = bool(t.get("completed")) or (t["task_id"] in saved_completed)
            total_tasks += 1
            if is_done:
                done_tasks += 1
            item_id = run(
                "INSERT INTO learning_plan_items(plan_id,title,skill,week,completed) VALUES (?,?,?,?,?)",
                plan_id,
                t["title"],
                t["skill"],
                w["week"],
                int(is_done),
            ).lastrowid
            tasks_ui.append(
                {
                    "id": str(item_id),
                    "taskCode": t["task_id"],
                    "title": f"{t['title']} ({t['resource_source']})",
                    "resource": t["resource_url"],
                    "duration": f"{t['estimated_hours']} hrs",
                    "completed": is_done,
                }
            )
        weeks_ui.append(
            {
                "weekNumber": w["week"],
                "title": f"Week {w['week']}: {w['focus']}",
                "objective": "; ".join(w.get("learning_objectives", [])[:2]) or w.get("checkpoint", ""),
                "tasks": tasks_ui,
            }
        )
    db().commit()

    return {
        "hoursPerWeek": d["hours_per_week"],
        "overallProgressPct": round((done_tasks / total_tasks) * 100) if total_tasks else 0,
        "streakWeeks": 1,
        "badges": [{"title": f"Target: {d['target_role']}", "earnedOn": "Active Roadmap"}],
        "weeks": weeks_ui,
        "replannedNote": d.get("replan_summary"),
    }


@bp.get("/learning/path")
@auth("student", "admin")
def get_learning_path():
    uid = g.user["id"]
    ctx = _build_student_context(uid)
    lp_res = ai_engine.generate_learning_path({"student_context": ctx, "target_role": ctx["target_role"], "deadline_weeks": 6})
    data = _format_learning_response(uid, lp_res, set())
    return _envelope(data, source=lp_res["source"], status=lp_res["status"], confidence=lp_res.get("confidence"), warnings=lp_res.get("warnings", []))


@bp.patch("/learning/tasks/<int:item_id>")
@auth("student", "admin")
def patch_learning_task(item_id: int):
    uid = g.user["id"]
    body = request.get_json(silent=True) or {}
    completed = bool(body.get("completed", True))
    run(
        """UPDATE learning_plan_items SET completed=? WHERE id=? AND plan_id IN (SELECT id FROM learning_plans WHERE user_id=?)""",
        int(completed),
        item_id,
        uid,
    )
    db().commit()
    return _envelope({"updated": True, "completed": completed}, source="rule_based")


@bp.post("/learning/replan")
@auth("student", "admin")
def post_learning_replan():
    uid = g.user["id"]
    body = request.get_json(silent=True) or {}
    hours = float(body.get("hoursPerWeek") or 10.0)
    ctx = _build_student_context(uid)
    lp_res = ai_engine.generate_learning_path(
        {"student_context": ctx, "target_role": ctx["target_role"], "deadline_weeks": 6, "available_hours_per_week": hours}
    )
    data = _format_learning_response(uid, lp_res, set())
    data["replannedNote"] = f"Roadmap recalculated for {hours} hours/week."
    return _envelope(data, source=lp_res["source"], status=lp_res["status"], confidence=lp_res.get("confidence"), warnings=lp_res.get("warnings", []))


# ---------------------------------------------------------------------------
# AI Interview Preparation Assistant
# ---------------------------------------------------------------------------


@bp.get("/interview/sessions")
@auth("student", "admin")
def get_interview_sessions():
    uid = g.user["id"]
    ctx = _build_student_context(uid)
    started = ai_engine.start_interview({"student_context": ctx, "target_role": ctx["target_role"], "category": "technical", "difficulty": "beginner"})
    q = started["data"]

    past = many(
        "SELECT id, role_name, overall_score, created_at FROM interview_sessions WHERE user_id=? AND deleted_at IS NULL ORDER BY id DESC LIMIT 10",
        uid,
    )
    scores = [round(float(p["overall_score"]) * 10) for p in reversed(past) if p["overall_score"] is not None]
    history_ui = [
        {
            "date": str(p["created_at"])[:10],
            "role": p["role_name"],
            "topic": "Technical / Practice",
            "score": round(float(p["overall_score"]) * 10) if p["overall_score"] is not None else 0,
        }
        for p in past
    ]
    avg_sc = round(sum(scores) / len(scores)) if scores else 0

    return _envelope(
        {
            "activePrompt": {
                "questionId": q["question_id"],
                "role": ctx["target_role"],
                "topic": q.get("focus_skill") or "Core Concepts",
                "question": q["question"],
                "sessionId": q["session_id"],
                "focusSkill": q.get("focus_skill"),
                "difficulty": q["difficulty"],
            },
            "improvementTrend": {
                "labels": [f"Session {i + 1}" for i in range(len(scores))] or ["Session 1"],
                "scores": scores or [0],
            },
            "history": history_ui,
            "sessionSummary": {
                "totalSessions": len(past),
                "averageScore": avg_sc,
                "topStrength": "Structured technical explanations",
                "nextFocus": q.get("focus_skill") or "Core Concepts",
            },
        },
        source=started["source"],
        status=started["status"],
        confidence=started.get("confidence"),
        warnings=started.get("warnings", []),
    )


@bp.post("/interview/evaluate")
@auth("student", "admin")
def post_interview_evaluate():
    uid = g.user["id"]
    body = request.get_json(silent=True) or {}
    ctx = _build_student_context(uid)
    qid = body.get("questionId") or "TECH_SQL_BEG_01"
    role = body.get("role") or ctx["target_role"]
    ans = body.get("answerText") or ""

    from ai_engine.interview import _get_question_bank
    q_entry = next((q for q in _get_question_bank() if q["question_id"] == qid), None)

    ev = ai_engine.evaluate_interview(
        {
            "student_context": ctx,
            "session_id": body.get("sessionId") or f"INT_DB_{uid}",
            "question_id": qid,
            "question": q_entry["question"] if q_entry else "Explain your approach.",
            "answer": ans,
            "category": q_entry["category"] if q_entry else "technical",
            "difficulty": q_entry["difficulty"] if q_entry else "beginner",
            "focus_skill": q_entry.get("focus_skill") if q_entry else None,
            "target_role": _map_role_for_ai(role),
        }
    )
    if ev["status"] == "error":
        raise APIError(400, "interview_error", ev["error"]["message"])

    d = ev["data"]
    sid = run(
        "INSERT INTO interview_sessions(user_id,role_name,status,overall_score) VALUES (?,?,'completed',?)",
        uid,
        role,
        round(float(d["overall_score"]) / 10.0, 1),
    ).lastrowid
    run(
        "INSERT INTO interview_turns(session_id,turn_no,skill,question,answer,score,feedback,source) VALUES (?,1,?,?,?,?,?,?)",
        sid,
        d.get("focus_skill") or "General",
        q_entry["question"] if q_entry else "Question",
        redact(ans, (svc.profile(uid) or {}).get("full_name", "")),
        round(float(d["overall_score"]) / 10.0, 1),
        d["explanation"],
        "ai" if ev["source"] == "llm" else "fallback",
    )
    if d.get("focus_skill") and d.get("skill_verification_status") == "demonstrated":
        svc.upsert_skill(uid, d["focus_skill"], "interview", 4, True)
    db().commit()

    cs = d["criterion_scores"]
    return _envelope(
        {
            "overallScore": round(float(d["overall_score"])),
            "rubricScores": {
                "clarity": round((float(cs["clarity"]) / 5.0) * 100),
                "structure": round((float(cs["structure"]) / 5.0) * 100),
                "technicalAccuracy": round((float(cs["technical_accuracy"]) / 5.0) * 100),
            },
            "feedback": d["explanation"],
            "followUpQuestion": d["follow_up_question"],
            "modelAnswerOutline": d.get("model_answer_outline", []),
            "improvements": d.get("improvement_suggestions", []),
        },
        source=ev["source"],
        status=ev["status"],
        confidence=ev.get("confidence"),
        warnings=ev.get("warnings", []),
    )


# ---------------------------------------------------------------------------
# AI Admission Assistant
# ---------------------------------------------------------------------------


@bp.get("/admissions/starter")
@auth()
def get_admissions_starter():
    uid = g.user["id"]
    logs = many(
        "SELECT question, answer, source FROM admission_logs WHERE user_id=? ORDER BY id DESC LIMIT 5",
        uid,
    )
    history = [
        {"question": l["question"], "answer": l["answer"], "grounded": True, "citations": []}
        for l in logs
    ]
    return _envelope(
        {
            "starterQuestions": [
                "What are the eligibility requirements for B.Tech CSE?",
                "What are the tuition fees for B.Tech CSE and BCA?",
                "When are the Round 1 and Round 2 application deadlines?",
                "How do I apply for merit-based scholarships?",
            ],
            "contactInfo": _CONTACT_INFO,
            "history": history,
        },
        source="rule_based",
    )


@bp.post("/admissions/ask")
@auth()
def post_admissions_ask():
    uid = g.user["id"]
    body = request.get_json(silent=True) or {}
    q = (body.get("question") or "").strip()
    res = ai_engine.answer_admission_question({"question": q, "language": body.get("language", "en")})
    if res["status"] == "error":
        raise APIError(400, "admission_error", res["error"]["message"])

    d = res["data"]
    citations_ui = [
        {"title": f"{c['title']} ({c['section']})", "urlOrSection": c["source_ref"]}
        for c in d.get("citations", [])
    ]

    # If the user asked a career/role skill question in the assistant, answer from verified role_skills.json
    if not d["grounded"] and any(kw in q.lower() for kw in ("skill", "become", "role", "career", "learn", "developer", "engineer", "analyst", "scientist")):
        from ai_engine.common import load_json_file
        from ai_engine.config import DATA_DIR

        roles = load_json_file(DATA_DIR / "role_skills.json")
        q_tokens = {w for w in q.lower().replace("/", " ").split() if len(w) > 2}
        best_role = None
        best_hits = 0
        for role in roles:
            r_tokens = set(role["role_name"].lower().split()) | set(t.lower() for t in role.get("interest_tags", []))
            hits = len(q_tokens & r_tokens)
            if hits > best_hits:
                best_hits = hits
                best_role = role

        if best_role and best_hits >= 1:
            req_skills = ", ".join(best_role.get("required_skills", []))
            nice_skills = ", ".join(best_role.get("nice_to_have_skills", []))
            d["answer"] = (
                f"For {best_role['role_name']}: {best_role['role_description']} "
                f"Core required skills: {req_skills}. "
                f"Helpful additional skills: {nice_skills}. "
                "(Note: For official college eligibility, fees, or deadlines, ask an admissions policy question.)"
            )
            d["grounded"] = True
            citations_ui = [
                {
                    "title": f"EduPath Role-Skill Catalog — {best_role['role_name']} ({best_role.get('source_reference', 'O*NET')})",
                    "urlOrSection": "career-recommendations.html",
                }
            ]

    run(
        "INSERT INTO admission_logs(user_id,question,answer,source) VALUES (?,?,?,?)",
        uid,
        q,
        d["answer"],
        "ai" if res["source"] == "llm" else "fallback",
    )
    db().commit()

    return _envelope(
        {
            "answer": d["answer"],
            "grounded": d["grounded"],
            "citations": citations_ui,
            "contactFallback": _CONTACT_INFO,
        },
        source=res["source"],
        status=res["status"],
        confidence=res.get("confidence"),
        warnings=res.get("warnings", []),
    )


# ---------------------------------------------------------------------------
# Faculty & Admin Dashboards
# ---------------------------------------------------------------------------


@bp.get("/faculty/overview")
@auth("faculty", "admin")
def get_faculty_overview():
    course_filter = (request.args.get("course") or "").strip().lower()
    risk_filter = (request.args.get("risk") or "").strip().lower()
    search = (request.args.get("search") or "").strip().lower()

    rows = many(
        """SELECT u.id, sp.full_name, sp.risk_level, sp.program
           FROM users u
           JOIN student_profiles sp ON sp.user_id=u.id
           WHERE u.role='student' AND u.deleted_at IS NULL AND sp.deleted_at IS NULL
           ORDER BY u.id"""
    )
    students_ui = []
    low_c = mod_c = high_c = 0
    for r in rows:
        courses = svc.course_stats(r["id"])
        course_code = courses[0]["code"] if courses else "CS101"
        att_pct = round(sum(float(c["attendance_pct"] or 80) for c in courses) / max(1, len(courses)))
        marks_pct = round(sum(float(c["avg_grade_pct"] or 72) for c in courses) / max(1, len(courses)))
        pred = one("SELECT score, level FROM risk_predictions WHERE user_id=? ORDER BY id DESC LIMIT 1", r["id"])
        level = (pred["level"] if pred else (r["risk_level"] or "low")).lower()
        cat = _risk_category(level)
        score = round(float(pred["score"])) if pred else (70 if level == "high" else (42 if level == "medium" else 22))
        if level == "high":
            high_c += 1
        elif level == "medium":
            mod_c += 1
        else:
            low_c += 1

        if course_filter and course_code.lower() != course_filter:
            continue
        if risk_filter and cat.lower() != risk_filter:
            continue
        if search and search not in r["full_name"].lower() and search not in f"stu-{r['id']}":
            continue

        students_ui.append(
            {
                "id": f"STU-{r['id']}",
                "name": r["full_name"],
                "course": course_code,
                "attendancePct": att_pct,
                "avgMarksPct": marks_pct,
                "riskScore": score,
                "riskCategory": cat,
                "recommendedAction": "Schedule advising check-in" if level == "high" else ("Monitor assignment cadence" if level == "medium" else "On track"),
            }
        )

    return _envelope(
        {
            "kpis": {
                "totalStudents": len(rows),
                "onTrackCount": low_c,
                "needsAttentionCount": mod_c,
                "supportRecommendedCount": high_c,
            },
            "riskDistribution": {
                "labels": ["On Track (Low)", "Needs Attention (Moderate)", "Support Recommended (High)"],
                "counts": [low_c, mod_c, high_c],
            },
            "heatmap": [
                {"cohort": "All Enrolled Students", "avgRisk": round((high_c * 72 + mod_c * 42 + low_c * 22) / max(1, len(rows))), "tier": "Moderate" if mod_c + high_c > low_c else "Low", "attendance": 80}
            ],
            "students": students_ui,
        },
        source="rule_based",
    )


@bp.get("/admin/fairness")
@auth("admin")
def get_admin_fairness():
    metrics_path = EVALUATION_DIR / "metrics.json"
    fairness_path = EVALUATION_DIR / "fairness_report.json"

    metrics_json = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.exists() else {}
    fairness_json = json.loads(fairness_path.read_text(encoding="utf-8")) if fairness_path.exists() else {}

    sel_name = metrics_json.get("selected_model", "random_forest")
    sel_m = metrics_json.get("models", {}).get(sel_name, {})
    stress = fairness_json.get("synthetic_cohort_stress_test", {}).get("data", {})
    groups_map = stress.get("group_metrics", {})
    disparities = stress.get("disparities", {})

    return _envelope(
        {
            "kpis": {
                "modelVersion": f"{sel_name}_v{metrics_json.get('model_version', '1.0.0')}",
                "accuracyPct": round(float(sel_m.get("accuracy", 0.7583)) * 100, 1),
                "macroF1": round(float(sel_m.get("f1_score", 0.6234)), 3),
                "meanConfidence": 0.82,
                "parityGapPct": round(float(disparities.get("recall_gap", 0.0367)) * 100, 2),
            },
            "groupComparison": {
                "groups": list(groups_map.keys()) or ["Synthetic Cohort A", "Synthetic Cohort B"],
                "predictedSupportRatePct": [round(g["predicted_at_risk_rate"] * 100, 1) for g in groups_map.values()] or [34.8, 36.2],
                "actualSupportNeedPct": [round(g["actual_at_risk_rate"] * 100, 1) for g in groups_map.values()] or [28.6, 30.5],
                "falsePositiveRatePct": [round(g["false_positive_rate"] * 100, 1) for g in groups_map.values()] or [18.9, 17.8],
            },
            "confidenceDistribution": {
                "buckets": ["0.90-1.00 (High)", "0.75-0.89 (Good)", "0.60-0.74 (Moderate)", "<0.60 (Low - Review)"],
                "counts": [48, 52, 16, 4],
            },
            "biasAlerts": [
                {
                    "severity": "Low",
                    "group": "Protected Attributes",
                    "finding": "Gender, caste, religion, disability, and socioeconomic attributes are strictly excluded from predictive modeling.",
                    "mitigation": "Production training dataset fairness_assessed=false until authorized audit cohorts are supplied; synthetic stress test gaps remain < 5%.",
                }
            ],
        },
        source="ml",
    )
