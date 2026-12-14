import io, sys, time, types, pytest
from app import create_app
from db import connect
from seed import seed, PASSWORD

@pytest.fixture
def app(tmp_path):
    path = str(tmp_path / "t.db")
    seed(path)
    return create_app({"DATABASE": path, "SECRET_KEY": "x" * 40, "TESTING": True,
                       "RATELIMIT_ENABLED": False, "AI_ENGINE_MODULE": "no_engine"})

@pytest.fixture
def c(app):
    return app.test_client()

def login(c, who):
    d = c.post("/api/auth/login", json={"email": f"{who}@demo.edu", "password": PASSWORD}).get_json()["data"]
    return {"Authorization": f"Bearer {d['token']}"}, d["user"]["id"]

def engine(app, monkeypatch, **fns):
    mod = types.ModuleType("fake_engine")
    mod.__dict__.update(fns)
    monkeypatch.setitem(sys.modules, "fake_engine", mod)
    app.config["AI_ENGINE_MODULE"] = "fake_engine"

def test_health_and_errors(c):
    assert c.get("/api/health").get_json()["status"] == "ok"
    assert c.get("/api/nope").get_json()["error"]["code"] == "not_found"
    assert c.get("/api/courses").status_code == 401
    assert c.post("/api/auth/login", data="x").status_code == 400
    assert c.post("/api/auth/login", json={"email": "a@b.co"}).status_code == 422
    assert c.post("/api/auth/login", json={"email": "ready@demo.edu", "password": "wrongpass"}).status_code == 401

def test_register_cannot_choose_role(c):
    base = {"email": "new@demo.edu", "password": "longpassword", "full_name": "New Person"}
    assert c.post("/api/auth/register", json={**base, "role": "admin"}).status_code == 422
    assert c.post("/api/auth/register", json=base).status_code == 201
    assert c.post("/api/auth/register", json=base).status_code == 400

def test_access_control(c):
    student, sid = login(c, "ready")
    _, other = login(c, "atrisk")
    assert c.get(f"/api/students/{other}", headers=student).status_code == 403
    assert c.get("/api/faculty/at-risk", headers=student).status_code == 403
    assert c.post("/api/grades", headers=student, json={}).status_code == 403
    assert c.put(f"/api/students/{sid}/skills", headers=student,
                 json={"skills": [{"name": "Go", "verified": True}]}).status_code == 403

def test_faculty_and_academics(c):
    fac, _ = login(c, "faculty")
    _, sid = login(c, "ready")
    assert c.get("/api/faculty/class-overview", headers=fac).get_json()["data"]["total"] == 30
    assert b"Demo Meera" in c.get("/api/faculty/export.csv", headers=fac).data
    course = c.get(f"/api/students/{sid}/academics", headers=fac).get_json()["data"][0]
    eid = course["enrollment_id"]
    assert c.post("/api/grades", headers=fac, json={"enrollment_id": eid, "assessment": "x", "score": 9, "max_score": 5}).status_code == 422
    gid = c.post("/api/grades", headers=fac, json={"enrollment_id": eid, "assessment": "x", "score": 4, "max_score": 5}).get_json()["data"]["id"]
    assert c.patch(f"/api/grades/{gid}", headers=fac, json={"score": 5, "max_score": 5}).status_code == 200
    assert c.delete(f"/api/grades/{gid}", headers=fac).status_code == 200
    assert c.delete(f"/api/grades/{gid}", headers=fac).status_code == 404
    day = {"enrollment_id": eid, "date": "2026-12-01", "present": True}
    assert c.post("/api/attendance", headers=fac, json=day).status_code == 201
    assert c.post("/api/attendance", headers=fac, json=day).status_code == 400

def test_resume_checks_and_redaction(app, c):
    h, sid = login(c, "ready")
    up = lambda name, raw: c.post(f"/api/students/{sid}/resume", headers=h, data={"file": (io.BytesIO(raw), name)})
    assert up("a.exe", b"MZ" * 100).status_code == 422
    assert up("a.pdf", b"not a pdf" * 20).status_code == 422
    assert up("a.txt", b"x" * (3 * 1024 * 1024)).status_code == 413
    assert up("a.txt", b"Meera me@x.com +91 98765 43210. Python and SQL projects, many of them here.").status_code == 201
    stored = connect(app.config["DATABASE"]).execute("SELECT text_redacted FROM resumes ORDER BY id DESC").fetchone()[0]
    assert not any(x in stored for x in ("Meera", "me@x.com", "98765"))

@pytest.mark.parametrize("route,payload", [("admission-chat", {"message": "What are the fees?"}), ("predict-risk", {}),
    ("analyze-resume", {}), ("career-recommend", {}), ("learning-path", {})])
def test_every_ai_route_falls_back(c, route, payload):
    h, _ = login(c, "ready")
    r = c.post(f"/api/{route}", headers=h, json=payload).get_json()
    assert r["status"] == "ok" and r["source"] == "fallback" and r["warnings"]

def test_interview_flow(c):
    h, _ = login(c, "ready")
    sid = c.post("/api/interview/start", headers=h, json={}).get_json()["data"]["session_id"]
    for i in range(3):
        d = c.post("/api/interview/respond", headers=h, json={"session_id": sid, "answer": "Because of my project."}).get_json()["data"]
    assert d["completed"] and "risk" in d
    assert c.post("/api/interview/respond", headers=h, json={"session_id": sid, "answer": "a"}).status_code == 400

def test_cache_notification_timeout_and_bad_output(app, c, monkeypatch):
    h, _ = login(c, "ready")
    calls = []
    def risk(ctx):
        calls.append(ctx)
        return {"data": {"score": 80, "level": "high", "reasons": ["r"]}, "confidence": 0.9, "model_version": "t1"}
    engine(app, monkeypatch, predict_risk=risk)
    post = lambda: c.post("/api/predict-risk", headers=h, json={}).get_json()
    assert post()["source"] == "ai"
    assert post()["source"] == "cache" and len(calls) == 1
    assert "Meera" not in str(calls[0]) and "@" not in str(calls[0])
    assert len(c.get("/api/notifications", headers=h).get_json()["data"]) == 1
    app.config["AI_CACHE_SECONDS"] = -1
    engine(app, monkeypatch, predict_risk=lambda ctx: {"data": {"score": 999}})
    assert post()["source"] == "fallback"
    app.config["AI_TIMEOUT"] = 0.05
    engine(app, monkeypatch, predict_risk=lambda ctx: time.sleep(0.3))
    assert post()["source"] == "fallback"

def test_login_rate_limit(tmp_path):
    app = create_app({"DATABASE": str(tmp_path / "r.db"), "SECRET_KEY": "x" * 40})
    c = app.test_client()
    codes = [c.post("/api/auth/login", json={"email": "a@b.co", "password": "bad"}).status_code for _ in range(7)]
    assert codes[-1] == 429

def test_unchanged_plan_keeps_ticks(c):
    h, _ = login(c, "atrisk")
    make = lambda: c.post("/api/learning-path", headers=h, json={}).get_json()["data"]
    first = make()
    c.patch(f"/api/learning-items/{first['items'][0]['id']}", headers=h, json={"completed": True})
    again = make()
    assert again["plan_id"] == first["plan_id"] and again["items"][0]["completed"] == 1
