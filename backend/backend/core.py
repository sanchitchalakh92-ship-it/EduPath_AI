"""Envelope, errors, auth, validation, limiter."""
from datetime import datetime, timedelta, timezone
from functools import wraps
import jwt
from flask import jsonify, request, g, current_app
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from pydantic import BaseModel, ConfigDict, ValidationError
from config import VERSION
from db import one

limiter = Limiter(key_func=get_remote_address, storage_uri="memory://")

def ok(data=None, status=200, source="db", confidence=None, warnings=None):
    return jsonify(status="ok", source=source, version=VERSION, data=data,
                   confidence=confidence, warnings=warnings or [], error=None), status

def fail(status, code, message, details=None):
    return jsonify(status="error", source="system", version=VERSION, data=None, confidence=None,
                   warnings=[], error={"code": code, "message": message, "details": details}), status

class APIError(Exception):
    def __init__(self, status, code, message, details=None):
        self.args_ = (status, code, message, details)

def not_found(what="Resource"):
    return APIError(404, "not_found", f"{what} not found")

def forbidden():
    return APIError(403, "forbidden", "You do not have access to this resource")

class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

def body(model):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise APIError(400, "bad_json", "Request body must be a JSON object")
    try:
        return model.model_validate(payload)
    except ValidationError as e:
        raise APIError(422, "validation_error", "Invalid input",
                       [{"field": ".".join(map(str, x["loc"])), "message": x["msg"]} for x in e.errors()])

def make_token(user_id):
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user_id), "iat": now,
                       "exp": now + timedelta(hours=current_app.config["TOKEN_HOURS"])},
                      current_app.config["SECRET_KEY"], algorithm="HS256")

def auth(*roles):
    def wrap(fn):
        @wraps(fn)
        def inner(*a, **kw):
            header = request.headers.get("Authorization", "")
            try:
                if not header.startswith("Bearer "):
                    raise ValueError
                uid = int(jwt.decode(header[7:], current_app.config["SECRET_KEY"], algorithms=["HS256"],
                                     options={"require": ["exp", "sub"]})["sub"])
            except (jwt.PyJWTError, ValueError):
                raise APIError(401, "unauthorized", "Missing or invalid token")
            # role is read from the DB each time, so deleted or demoted users lose access at once
            g.user = one("SELECT id,email,role FROM users WHERE id=? AND deleted_at IS NULL", uid)
            if not g.user:
                raise APIError(401, "unauthorized", "Account not available")
            if roles and g.user["role"] not in roles:
                raise forbidden()
            return fn(*a, **kw)
        return inner
    return wrap

def teaches(faculty_id, student_id):
    return bool(one("""SELECT 1 FROM enrollments e JOIN courses c ON c.id=e.course_id
        WHERE e.student_id=? AND c.faculty_id=? AND e.deleted_at IS NULL AND c.deleted_at IS NULL""",
        student_id, faculty_id))

def require_student(student_id):
    """Self, admin, or faculty teaching this student."""
    u = g.user
    if not (u["role"] == "admin" or u["id"] == student_id
            or (u["role"] == "faculty" and teaches(u["id"], student_id))):
        raise forbidden()
    if not one("""SELECT 1 FROM student_profiles p JOIN users u ON u.id=p.user_id
                  WHERE p.user_id=? AND p.deleted_at IS NULL AND u.deleted_at IS NULL""", student_id):
        raise not_found("Student")
