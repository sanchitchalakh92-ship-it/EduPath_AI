"""One door to the AI engine: timeout, output validation, fallback, cache, history."""
import hashlib, importlib, json, logging
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from typing import Literal, Optional
from flask import current_app
from pydantic import BaseModel, Field
from db import db, one, run
from services import fallbacks

log = logging.getLogger("edupath.ai")
pool, slots = ThreadPoolExecutor(max_workers=4), BoundedSemaphore(4)

class Risk(BaseModel):
    score: float = Field(ge=0, le=100); level: Literal["low", "medium", "high"]; reasons: list[str]
class Resume(BaseModel):
    skills: list[str]; score: float = Field(ge=0, le=100); suggestions: list[str]
class Rec(BaseModel):
    role: str; match_score: float = Field(ge=0, le=100); missing_skills: list[str]
class Career(BaseModel):
    recommendations: list[Rec]
class Item(BaseModel):
    title: str = Field(min_length=1); skill: Optional[str] = None; week: int = Field(ge=1)
class Path_(BaseModel):
    items: list[Item] = Field(min_length=1, max_length=30)
class Answer(BaseModel):
    answer: str = Field(min_length=1)
class Question(BaseModel):
    question: str = Field(min_length=1); skill: str
class Evaluation(BaseModel):
    score: float = Field(ge=0, le=10); feedback: str

OUTPUT = dict(predict_risk=Risk, analyze_resume=Resume, career_recommend=Career, learning_path=Path_,
              admission_chat=Answer, interview_question=Question, interview_evaluate=Evaluation)

def _call_engine(feature, ctx):
    module = importlib.import_module(current_app.config["AI_ENGINE_MODULE"])
    fn = getattr(module, feature)
    if not slots.acquire(blocking=False):
        raise RuntimeError("busy")
    future = pool.submit(fn, json.loads(json.dumps(ctx)))
    future.add_done_callback(lambda _: slots.release())
    return future.result(timeout=current_app.config["AI_TIMEOUT"])

def call(user_id, feature, ctx, cache=True):
    """Returns dict(data, source, confidence, warnings, model_version, cached). Never raises for AI failure."""
    digest = hashlib.sha256(json.dumps(ctx, sort_keys=True).encode()).hexdigest()
    if cache:
        hit = one("""SELECT * FROM ai_results WHERE user_id=? AND feature=? AND input_hash=? AND source='ai'
                     AND created_at >= datetime('now', ?) ORDER BY id DESC LIMIT 1""",
                  user_id, feature, digest, f"-{current_app.config['AI_CACHE_SECONDS']} seconds")
        if hit:
            return dict(data=json.loads(hit["data"]), source="cache", confidence=hit["confidence"],
                        warnings=[], model_version=hit["model_version"], cached=True)
    db().commit()  # never hold SQLite's write lock while waiting on the model
    try:
        raw = _call_engine(feature, ctx)
        data = OUTPUT[feature].model_validate(raw["data"]).model_dump()
        result = dict(data=data, source="ai", confidence=raw.get("confidence"), warnings=[],
                      model_version=str(raw.get("model_version", "unknown")))
    except Exception as e:  # timeout, rate limit, missing module, bad output
        log.warning("ai_fallback feature=%s reason=%s", feature, type(e).__name__)
        data = OUTPUT[feature].model_validate(getattr(fallbacks, feature)(ctx)).model_dump()
        result = dict(data=data, source="fallback", confidence=0.3, model_version="rules-1",
                      warnings=["AI engine unavailable; rule-based result shown"])
    run("INSERT INTO ai_results(user_id,feature,input_hash,source,model_version,data,confidence) VALUES (?,?,?,?,?,?,?)",
        user_id, feature, digest, result["source"], result["model_version"], json.dumps(result["data"]), result["confidence"])
    return {**result, "cached": False}
