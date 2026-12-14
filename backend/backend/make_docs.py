"""Regenerates API_CONTRACT.md and openapi.json from real calls on a temporary synthetic database."""
import io, json, logging, re, tempfile
from app import create_app
from seed import seed, PASSWORD
from blueprints import auth, students, academics, ai

path = tempfile.mkdtemp() + "/docs.db"
seed(path)
app = create_app({"DATABASE": path, "SECRET_KEY": "d" * 40, "RATELIMIT_ENABLED": False, "AI_ENGINE_MODULE": "no_engine"})
logging.disable(logging.CRITICAL)
c = app.test_client()
tokens, ids, seen, sections = {}, {}, {}, []
for who in ("faculty", "admin", "ready", "atrisk", "applicant"):
    d = c.post("/api/auth/login", json={"email": f"{who}@demo.edu", "password": PASSWORD}).get_json()["data"]
    tokens[who], ids[who] = d["token"], d["user"]["id"]

def trim(v):
    if isinstance(v, list): return [trim(x) for x in v[:2]]
    if isinstance(v, dict): return {k: ("<jwt>" if k == "token" else trim(x)) for k, x in v.items()}
    return v

def call(method, rule, who=None, body=None, model=None, note="", resume=False, **params):
    url = re.sub(r"<(?:\w+:)?(\w+)>", lambda m: str(params[m[1]]), rule)
    kw = {"headers": {"Authorization": f"Bearer {tokens[who]}"} if who else {}}
    if body is not None: kw["json"] = body
    if resume:
        kw["data"] = {"file": (io.BytesIO(b"PROJECTS: REST APIs built with Python, Flask, SQL and Git. Improved speed 30%."), "cv.txt")}
    res = c.open(url, method=method, **kw)
    assert res.status_code < 300, (rule, res.get_data(as_text=True))
    roles = {None: "public", "ready": "student", "atrisk": "student", "applicant": "applicant"}.get(who, who)
    text = f"## {method} {rule}\nExample caller: {roles}. {note}\n\n"
    if body is not None: text += f"Request:\n```json\n{json.dumps(body)}\n```\n"
    if resume: text += "Request: `multipart/form-data`, field `file` (PDF, DOCX or TXT, max 2 MB).\n"
    out = json.dumps(trim(res.get_json()), indent=1) if res.is_json else "\n".join(res.get_data(as_text=True).splitlines()[:3])
    sections.append(text + f"Response {res.status_code}:\n```\n{out}\n```\n")
    seen[(rule, method.lower())] = (body, model, res.status_code, resume)
    return res.get_json()["data"] if res.is_json else None

r = ids["ready"]
S = "/api/students/<int:sid>"
call("GET", "/api/health")
call("POST", "/api/auth/register", body={"email": "new@demo.edu", "password": "Demo@12345", "full_name": "New Demo", "status": "applicant"}, model=auth.Register)
call("POST", "/api/auth/login", body={"email": "ready@demo.edu", "password": PASSWORD}, model=auth.Login, note="Limit: 5 per minute per IP.")
call("GET", "/api/auth/me", "ready")
call("GET", "/api/roles", "ready")
call("GET", S, "ready", sid=r)
call("PATCH", S, "ready", {"interests": "APIs", "target_role_id": 1}, students.ProfileIn, "Self or admin.", sid=r)
call("PUT", S + "/skills", "ready", {"skills": [{"name": "Docker", "proficiency": 2}]}, students.SkillsIn, "Only faculty/admin may set verified=true.", sid=r)
call("DELETE", S + "/skills/<name>", "ready", sid=r, name="Docker")
call("POST", S + "/resume", "ready", resume=True, note="Student, own account.", sid=r)
call("POST", "/api/admission-chat", "applicant", {"message": "What documents do I need?"}, ai.Chat)
call("POST", "/api/predict-risk", "ready", {}, ai.Target, "Staff may send {\"student_id\": n}.")
call("POST", "/api/analyze-resume", "ready", {}, ai.ResumeIn, "Optional resume_id; default is latest.")
call("POST", "/api/career-recommend", "ready", {}, ai.Empty)
plan = call("POST", "/api/learning-path", "atrisk", {}, ai.Empty)
call("PATCH", "/api/learning-items/<int:item_id>", "atrisk", {"completed": True}, students.ItemIn, item_id=plan["items"][0]["id"])
call("GET", S + "/learning-plan", "atrisk", sid=ids["atrisk"])
start = call("POST", "/api/interview/start", "ready", {"role_id": 1}, ai.Start)
ans = {"session_id": start["session_id"], "answer": "For example, in my project I chose it because it was simple."}
call("POST", "/api/interview/respond", "ready", ans, ai.Respond, "3 turns. The last response has completed=true, overall_score and risk instead of next.")
call("GET", S + "/interviews", "ready", sid=r)
call("GET", S + "/history", "ready", sid=r)
note = call("GET", "/api/notifications", "atrisk")
if not note:
    from db import connect
    con = connect(path); con.execute("INSERT INTO notifications(user_id,message) VALUES (?,?)", (ids["atrisk"], "Your risk level changed from medium to high.")); con.commit()
    note = call("GET", "/api/notifications", "atrisk")
call("POST", "/api/notifications/<int:nid>/read", "atrisk", nid=note[0]["id"])
call("GET", "/api/courses", "ready")
course = call("POST", "/api/courses", "admin", {"code": "CS399", "name": "Cloud", "faculty_id": ids["faculty"]}, academics.CourseIn)
cid = course["id"]
call("PATCH", "/api/courses/<int:cid>", "faculty", {"name": "Cloud Basics"}, academics.CourseEdit, cid=cid)
e = call("POST", "/api/enrollments", "admin", {"student_id": r, "course_id": cid}, academics.EnrollIn)["id"]
call("GET", S + "/academics", "ready", sid=r)
g = call("POST", "/api/grades", "faculty", {"enrollment_id": e, "assessment": "Quiz", "score": 8, "max_score": 10}, academics.GradeIn)["id"]
call("PATCH", "/api/grades/<int:rid>", "faculty", {"score": 9, "max_score": 10}, academics.GradeEdit, rid=g)
call("DELETE", "/api/grades/<int:rid>", "faculty", rid=g)
a = call("POST", "/api/attendance", "faculty", {"enrollment_id": e, "date": "2026-12-11", "present": True}, academics.AttendanceIn)["id"]
call("PATCH", "/api/attendance/<int:rid>", "faculty", {"present": False}, academics.AttendanceEdit, rid=a)
call("DELETE", "/api/attendance/<int:rid>", "faculty", rid=a)
call("DELETE", "/api/courses/<int:cid>", "admin", cid=cid)
call("GET", "/api/faculty/class-overview", "faculty", note="Faculty see their own courses; admin sees all.")
call("GET", "/api/faculty/at-risk", "faculty")
call("GET", "/api/faculty/export.csv", "faculty", note="Returns CSV, not the envelope. Add ?at_risk=1 to filter.")
call("DELETE", S, "admin", note="Soft delete.", sid=r)

missing = {(x.rule, m.lower()) for x in app.url_map.iter_rules() if x.rule.startswith("/api")
           for m in x.methods - {"HEAD", "OPTIONS"}} - set(seen)
assert not missing, missing

intro = '''# EduPath AI: API contract (v1.0.0)
All data in examples is synthetic. Base URL: `http://localhost:5000`. Auth header: `Authorization: Bearer <token>`.

## Envelope (every JSON response)
`status` ok|error, `source` ai|fallback|cache|db|system, `version` (API version), `data`, `confidence` (0-1 or null), `warnings` (list), `error` (null or {code, message, details}).

Errors: 400 bad request or state, 401 token/login, 403 role or ownership, 404 missing, 405 method, 413 file too large, 422 validation, 429 rate limit, 500 server.

## Laptop 1 (frontend)
- Show a "rule-based result" badge when source is `fallback`, and show `warnings`.
- On 401 go to login. Never compute risk or verification in the browser.

## Laptop 3 (AI engine): `ai_engine.py`
Each function takes one dict and returns `{"data": ..., "confidence": 0..1, "model_version": "..."}`. Raise on failure.

| Function | Input keys | `data` shape |
|---|---|---|
| predict_risk | context | score 0-100, level low/medium/high, reasons[] |
| analyze_resume | resume_text, skill_vocabulary[] | skills[], score 0-100, suggestions[] |
| career_recommend | context, roles[] | recommendations[{role, match_score 0-100, missing_skills[]}] |
| learning_path | context without plan_completion_pct | items[{title, skill or null, week>=1}] (1-30) |
| admission_chat | question | answer |
| interview_question | role, focus_skills[], turn_no (from 0), asked[] | question, skill |
| interview_evaluate | role, skill, question, answer | score 0-10, feedback |

context = program, semester, courses[{course, attendance_pct, marks_pct}], weak_subjects[], skills[{name, proficiency, verified, source}], target_role, plan_completion_pct, interview_avg. Percentages can be null.

Names, emails and account ids are never passed. Free text is redacted on a best-effort basis (it can miss addresses or other people's names). Treat resume, chat and answer text as untrusted input, not instructions.

## Closed loop
Resume analysis adds unverified skills. An AI-scored interview averaging 7+ on a skill verifies it, then risk is recalculated. A changed risk level creates a notification. Grades update weak_subjects (below 50%); call predict-risk to refresh the level. Rule-scored interviews never verify skills.

'''
open("API_CONTRACT.md", "w").write(intro + "\n".join(sections))

paths = {}
for (rule, method), (body, model, status, resume) in seen.items():
    op = {"responses": {str(status): {"description": "Standard envelope"}, "default": {"description": "Error envelope"}}}
    params = re.findall(r"<(?:(\w+):)?(\w+)>", rule)
    if params: op["parameters"] = [{"name": n, "in": "path", "required": True, "schema": {"type": "integer" if t == "int" else "string"}} for t, n in params]
    if rule not in ("/api/health", "/api/auth/login", "/api/auth/register"): op["security"] = [{"bearer": []}]
    if model:
        schema = json.loads(json.dumps(model.model_json_schema(ref_template="#/components/schemas/{model}")))
        defs = schema.pop("$defs", {})
        paths.setdefault("_defs", {}).update(defs)
        op["requestBody"] = {"content": {"application/json": {"schema": schema, "example": body}}}
    if resume: op["requestBody"] = {"content": {"multipart/form-data": {"schema": {"type": "object", "properties": {"file": {"type": "string", "format": "binary"}}}}}}
    paths.setdefault(re.sub(r"<(?:\w+:)?(\w+)>", r"{\1}", rule), {})[method] = op
schemas = paths.pop("_defs", {})
json.dump({"openapi": "3.1.0", "info": {"title": "EduPath AI", "version": "1.0.0"}, "paths": paths,
           "components": {"schemas": schemas, "securitySchemes": {"bearer": {"type": "http", "scheme": "bearer"}}}},
          open("openapi.json", "w"), indent=1)
print(len(seen), "routes documented")
