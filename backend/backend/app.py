import logging, time, uuid, importlib
from flask import Flask, request, g
from flask_cors import CORS
from werkzeug.exceptions import HTTPException
from config import settings
from core import ok, fail, APIError, limiter
from db import migrate, close_db, one

log = logging.getLogger("edupath")

def create_app(overrides=None):
    app = Flask(__name__)
    app.config.update(settings(overrides))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    migrate(app.config["DATABASE"])
    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}}, supports_credentials=True)
    limiter.init_app(app)
    app.teardown_appcontext(close_db)

    for name in ("auth", "students", "academics", "faculty", "ai", "frontend_bridge"):
        app.register_blueprint(importlib.import_module(f"blueprints.{name}").bp)

    @app.get("/api/health")
    def health():
        one("SELECT 1")
        return ok({"database": "up"})

    @app.before_request
    def start_timer():
        g.started, g.rid = time.perf_counter(), uuid.uuid4().hex[:8]

    @app.after_request
    def access_log(res):  # no bodies, query strings, emails or names
        log.info("rid=%s method=%s route=%s status=%s ms=%.0f", g.get("rid"), request.method,
                 request.url_rule.rule if request.url_rule else "unmatched", res.status_code,
                 (time.perf_counter() - g.get("started", time.perf_counter())) * 1000)
        res.headers["X-Content-Type-Options"] = "nosniff"
        res.headers["Cache-Control"] = "no-store"
        return res

    @app.errorhandler(APIError)
    def api_error(e):
        return fail(*e.args_)

    @app.errorhandler(HTTPException)
    def http_error(e):
        codes = {400: "bad_request", 404: "not_found", 405: "method_not_allowed", 413: "too_large", 429: "rate_limited"}
        message = "Too many requests, try again shortly" if e.code == 429 else e.description
        return fail(e.code, codes.get(e.code, "http_error"), message)

    @app.errorhandler(Exception)
    def crash(e):
        log.exception("rid=%s unhandled %s", g.get("rid"), type(e).__name__)
        return fail(500, "server_error", "Something went wrong")

    return app

if __name__ == "__main__":
    app = create_app()
    app.run(port=5000, debug=app.config["DEBUG"])
