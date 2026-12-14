from datetime import datetime, timedelta, timezone
from typing import Optional
from flask import Blueprint, g, current_app
from pydantic import Field, field_validator, model_validator
from werkzeug.security import generate_password_hash, check_password_hash
from core import Body, body, ok, APIError, auth, make_token, limiter
from db import db, one, run, audit

bp = Blueprint("auth", __name__, url_prefix="/api/auth")
DUMMY = generate_password_hash("timing-equaliser")


class Register(Body):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=120)
    password: str = Field(min_length=8, max_length=128)
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=80)
    name: Optional[str] = Field(default=None, min_length=2, max_length=80)
    department: Optional[str] = Field(default=None, max_length=80)
    program: Optional[str] = Field(default=None, max_length=80)
    semester: Optional[int] = Field(default=None, ge=1, le=12)
    status: str = Field(default="enrolled", pattern="^(applicant|enrolled)$")

    @field_validator("semester", mode="before")
    @classmethod
    def empty_semester_to_none(cls, v):
        if v == "" or v is None:
            return None
        return v

    @model_validator(mode="after")
    def require_name(self):
        if not (self.full_name or self.name):
            raise ValueError("Provide full_name or name")
        return self


class Login(Body):
    email: str = Field(max_length=120)
    password: str = Field(max_length=128)
    role: Optional[str] = Field(default=None, max_length=20)


def _initials(name: str) -> str:
    parts = [p[0] for p in name.split() if p]
    return "".join(parts[:2]).upper() or "EP"


def session(user):
    prof = one(
        "SELECT full_name, program, semester FROM student_profiles WHERE user_id=? AND deleted_at IS NULL",
        user["id"],
    )
    display_name = (prof["full_name"] if prof and prof.get("full_name") else user["email"].split("@")[0])
    hours = int(current_app.config.get("TOKEN_HOURS", 8))
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()
    return {
        "token": make_token(user["id"]),
        "expiresAt": expires_at,
        "user": {
            "id": user["id"],
            "email": user["email"],
            "role": user["role"],
            "name": display_name,
            "department": prof["program"] if prof and prof.get("program") else "",
            "semester": prof["semester"] if prof else None,
            "avatarInitials": _initials(display_name),
        },
    }


@bp.post("/register")
@limiter.limit("10 per hour")
def register():
    d = body(Register)
    email = d.email.lower()
    if one("SELECT 1 FROM users WHERE email=?", email):
        raise APIError(400, "email_taken", "An account with this email already exists")
    full_name = (d.full_name or d.name or "").strip()
    program = (d.program or d.department or "Computer Science").strip()
    uid = run(
        "INSERT INTO users(email,password_hash,role) VALUES (?,?,'student')",
        email,
        generate_password_hash(d.password),
    ).lastrowid
    run(
        "INSERT INTO student_profiles(user_id,full_name,status,program,semester) VALUES (?,?,?,?,?)",
        uid,
        full_name,
        d.status,
        program,
        d.semester,
    )
    audit(uid, "register", "user", uid)
    db().commit()
    return ok(session({"id": uid, "email": email, "role": "student"}), 201)


@bp.post("/login")
@limiter.limit(lambda: current_app.config["LOGIN_LIMIT"])
def login():
    d = body(Login)
    user = one("SELECT * FROM users WHERE email=? AND deleted_at IS NULL", d.email.lower())
    if not check_password_hash(user["password_hash"] if user else DUMMY, d.password) or not user:
        raise APIError(401, "bad_credentials", "Wrong email or password")
    audit(user["id"], "login", "user", user["id"])
    db().commit()
    return ok(session(user))


@bp.post("/logout")
def logout():
    return ok({"loggedOut": True})


@bp.get("/me")
@auth()
def me():
    return ok(g.user)
