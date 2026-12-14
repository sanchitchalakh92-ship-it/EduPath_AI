import json
from typing import Optional
from flask import Blueprint, g, current_app
from pydantic import Field
from core import Body, body, ok, APIError, auth, not_found, limiter, require_student
from db import db, one, many, run
from services import ai_gateway, student as svc
from services.privacy import redact

bp = Blueprint("ai", __name__, url_prefix="/api")
limiter.limit(lambda: current_app.config["AI_LIMIT"])(bp)  # per client IP, per route
TURNS = 3

class Chat(Body):
    message: str = Field(min_length=2, max_length=500)
class Target(Body):
    student_id: Optional[int] = None
class Empty(Body):
    pass
class ResumeIn(Body):
    resume_id: Optional[int] = None
class Start(Body):
    role_id: Optional[int] = None
class Respond(Body):
    session_id: int
    answer: str = Field(min_length=1, max_length=3000)

def reply(result, data=None, status=200):
    db().commit()
    return ok(result["data"] if data is None else data, status, result["source"], result["confidence"], result["warnings"])

def me_name():
    return svc.profile(g.user["id"])["full_name"]

@bp.post("/admission-chat")
@auth("student")
def admission_chat():
    d = body(Chat)
    question = redact(d.message, me_name())
    r = ai_gateway.call(g.user["id"], "admission_chat", {"question": question})
    run("INSERT INTO admission_logs(user_id,question,answer,source) VALUES (?,?,?,?)",
        g.user["id"], question, r["data"]["answer"], r["source"])
    return reply(r)

@bp.post("/predict-risk")
@auth()
def predict_risk():
    sid = body(Target).student_id or g.user["id"]
    require_student(sid)
    return reply(svc.predict_risk(sid))

@bp.post("/analyze-resume")
@auth("student")
def analyze_resume():
    uid, d = g.user["id"], body(ResumeIn)
    row = one("""SELECT text_redacted FROM resumes WHERE user_id=? AND deleted_at IS NULL AND (? IS NULL OR id=?)
                 ORDER BY id DESC LIMIT 1""", uid, d.resume_id, d.resume_id)
    if not row:
        raise not_found("Resume")
    vocab = sorted({s for role in svc.all_roles() for s in role["required_skills"]})
    r = ai_gateway.call(uid, "analyze_resume", {"resume_text": row["text_redacted"], "skill_vocabulary": vocab})
    if not r["cached"]:
        for name in r["data"]["skills"][:30]:
            if 0 < len(name.strip()) <= 50:
                svc.upsert_skill(uid, name, "resume")
    return reply(r)

@bp.post("/career-recommend")
@auth("student")
def career():
    body(Empty)
    uid = g.user["id"]
    r = ai_gateway.call(uid, "career_recommend", {**svc.context(uid), "roles": svc.all_roles()})
    if not r["cached"]:
        for rec in r["data"]["recommendations"]:
            run("INSERT INTO recommendations(user_id,role_name,match_score,missing_skills,source) VALUES (?,?,?,?,?)",
                uid, rec["role"], rec["match_score"], json.dumps(rec["missing_skills"]), r["source"])
    return reply(r)

@bp.post("/learning-path")
@auth("student")
def learning_path():
    body(Empty)
    uid = g.user["id"]
    ctx = svc.context(uid)
    ctx.pop("plan_completion_pct")  # ticking an item must not regenerate the plan
    r = ai_gateway.call(uid, "learning_path", ctx)
    latest = one("SELECT MAX(id) AS id FROM learning_plans WHERE user_id=? AND deleted_at IS NULL", uid)["id"]
    def shape(rows):
        return sorted((x["week"], x["title"], x["skill"] or "") for x in rows)
    current = many("SELECT title,skill,week FROM learning_plan_items WHERE plan_id=?", latest)
    if shape(current) != shape(r["data"]["items"]):  # an unchanged plan keeps its ticked items
        latest = run("INSERT INTO learning_plans(user_id,source) VALUES (?,?)", uid, r["source"]).lastrowid
        for i in r["data"]["items"]:
            run("INSERT INTO learning_plan_items(plan_id,title,skill,week) VALUES (?,?,?,?)", latest, i["title"], i["skill"], i["week"])
    items = many("SELECT id,title,skill,week,completed FROM learning_plan_items WHERE plan_id=? ORDER BY week,id", latest)
    return reply(r, {"plan_id": latest, "items": items})

def ask(uid, session_id, role, turn_no):
    ctx = svc.context(uid)
    verified = {s["name"].lower() for s in ctx["skills"] if s["verified"]}
    focus = sorted(role["required_skills"], key=lambda s: s.lower() in verified)
    asked = [t["question"] for t in many("SELECT question FROM interview_turns WHERE session_id=?", session_id)]
    r = ai_gateway.call(uid, "interview_question",
                        {"role": role["name"], "focus_skills": focus, "turn_no": turn_no, "asked": asked}, cache=False)
    run("INSERT INTO interview_turns(session_id,turn_no,skill,question,source) VALUES (?,?,?,?,?)",
        session_id, turn_no + 1, r["data"]["skill"], r["data"]["question"], r["source"])
    return r

@bp.post("/interview/start")
@auth("student")
def start():
    uid = g.user["id"]
    role_id = body(Start).role_id or svc.profile(uid)["target_role_id"]
    role = next((x for x in svc.all_roles() if x["id"] == role_id), None)
    if not role:
        raise APIError(422, "no_target_role", "Pass role_id or set a target role first")
    sid = run("INSERT INTO interview_sessions(user_id,role_name) VALUES (?,?)", uid, role["name"]).lastrowid
    r = ask(uid, sid, role, 0)
    return reply(r, {"session_id": sid, "turn_no": 1, "total_turns": TURNS, **r["data"]}, 201)

@bp.post("/interview/respond")
@auth("student")
def respond():
    uid, d = g.user["id"], body(Respond)
    s = one("SELECT * FROM interview_sessions WHERE id=? AND user_id=? AND deleted_at IS NULL", d.session_id, uid)
    if not s:
        raise not_found("Interview session")
    turn = one("SELECT * FROM interview_turns WHERE session_id=? AND answer IS NULL ORDER BY turn_no", s["id"])
    if s["status"] != "active" or not turn:
        raise APIError(400, "session_closed", "This interview is already complete")
    answer = redact(d.answer, me_name())
    r = ai_gateway.call(uid, "interview_evaluate",
                        {"role": s["role_name"], "skill": turn["skill"], "question": turn["question"], "answer": answer}, cache=False)
    if not run("UPDATE interview_turns SET answer=?,score=?,feedback=?,source=? WHERE id=? AND answer IS NULL",
               answer, r["data"]["score"], r["data"]["feedback"], r["source"], turn["id"]).rowcount:
        raise APIError(400, "already_answered", "This question was already answered")
    data = {"session_id": s["id"], "evaluation": r["data"], "completed": turn["turn_no"] >= TURNS}
    if not data["completed"]:
        role = next(x for x in svc.all_roles() if x["name"] == s["role_name"])
        q = ask(uid, s["id"], role, turn["turn_no"])
        data["next"] = {"turn_no": turn["turn_no"] + 1, **q["data"]}
        if q["source"] == "fallback":
            r["source"], r["warnings"] = "fallback", ["AI engine unavailable; rule-based content shown"]
        return reply(r, data)
    data["overall_score"] = one("SELECT ROUND(AVG(score),1) AS s FROM interview_turns WHERE session_id=?", s["id"])["s"]
    run("UPDATE interview_sessions SET status='completed',overall_score=? WHERE id=?", data["overall_score"], s["id"])
    # Closed loop. Only AI-scored turns may verify a skill; the rule-based estimate is too crude.
    for t in many("""SELECT skill,AVG(score) AS s FROM interview_turns WHERE session_id=? AND source IN ('ai','cache')
                     GROUP BY skill HAVING AVG(score)>=7""", s["id"]):
        svc.upsert_skill(uid, t["skill"], "interview", min(5, round(t["s"] / 2)), True)
    data["risk"] = svc.predict_risk(uid)["data"]
    return reply(r, data)
