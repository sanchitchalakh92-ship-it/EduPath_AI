import os
from dotenv import load_dotenv

load_dotenv()
VERSION = "1.0.0"

def settings(overrides=None):
    cfg = dict(
        DEBUG=os.getenv("FLASK_DEBUG") == "1",
        SECRET_KEY=os.getenv("SECRET_KEY", ""),
        DATABASE=os.getenv("DATABASE", "edupath.db"),
        CORS_ORIGINS=[o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")],
        TOKEN_HOURS=int(os.getenv("TOKEN_HOURS", "8")),
        AI_ENGINE_MODULE=os.getenv("AI_ENGINE_MODULE", "ai_engine"),
        AI_TIMEOUT=float(os.getenv("AI_TIMEOUT", "8")),
        AI_CACHE_SECONDS=int(os.getenv("AI_CACHE_SECONDS", "3600")),
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
        RATELIMIT_ENABLED=True,
        LOGIN_LIMIT="5 per minute",
        AI_LIMIT="20 per minute",
    )
    cfg.update(overrides or {})
    if len(cfg["SECRET_KEY"]) < 32:
        raise RuntimeError("Set SECRET_KEY (32+ characters) in .env")
    return cfg
