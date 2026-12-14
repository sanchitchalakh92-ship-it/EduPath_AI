import datetime as dt
from typing import Optional
from flask import Blueprint, g
from pydantic import Field, model_validator
from core import Body, body, ok, APIError, auth, require_student, forbidden, not_found
from db import db, one, many, run, audit
from services import student as svc

bp = Blueprint("academics", __name__, url_prefix="/api")

class CourseIn(Body):
    code: str = Field(min_length=2, max_length=12)
    name: str = Field(min_length=2, max_length=80)
    faculty_id: Optional[int] = None

class CourseEdit(Body):
    name: str = Field(min_length=2, max_length=80)

class EnrollIn(Body):
    student_id: int
    course_id: int

class AttendanceIn(Body):
    enrollment_id: int
    date: dt.date
    present: bool

class AttendanceEdit(Body):
    present: bool

class GradeEdit(Body):
    score: float = Field(ge=0)
    max_score: float = Field(gt=0, le=1000)
    @model_validator(mode="after")
    def within(self):
        if self.score > self.max_score:
            raise ValueError("score cannot exceed max_score")
        return self

class GradeIn(GradeEdit):
    enrollment_id: int
    assessment: str = Field(min_length=1, max_length=40)

def own_course(course_id):
    c = one("SELECT * FROM courses WHERE id=? AND deleted_at IS NULL", course_id)
    if not c:
        raise not_found("Course")
    if g.user["role"] == "faculty" and c["faculty_id"] != g.user["id"]:
        raise forbidden()

def own_enrollment(eid):
    e = one("SELECT * FROM enrollments WHERE id=? AND deleted_at IS NULL", eid)
    if not e:
        raise not_found("Enrollment")
    own_course(e["course_id"])
    return e

def done(action, entity, entity_id, student_id=None, status=200):
    if student_id:
        svc.refresh_weak_subjects(student_id)
    audit(g.user["id"], action, entity, entity_id)
    db().commit()
    return ok({"id": entity_id}, status)

@bp.get("/courses")
@auth()
def courses():
    return ok(many("SELECT id,code,name,faculty_id FROM courses WHERE deleted_at IS NULL ORDER BY id"))

@bp.post("/courses")
@auth("admin")
def add_course():
    d = body(CourseIn)
    if d.faculty_id and not one("SELECT 1 FROM users WHERE id=? AND role='faculty' AND deleted_at IS NULL", d.faculty_id):
        raise not_found("Faculty")
    if one("SELECT 1 FROM courses WHERE code=?", d.code):
        raise APIError(400, "duplicate", "Course code already exists")
    cid = run("INSERT INTO courses(code,name,faculty_id) VALUES (?,?,?)", d.code, d.name, d.faculty_id).lastrowid
    return done("create", "course", cid, status=201)

@bp.patch("/courses/<int:cid>")
@auth("faculty", "admin")
def edit_course(cid):
    own_course(cid)
    run("UPDATE courses SET name=? WHERE id=?", body(CourseEdit).name, cid)
    return done("update", "course", cid)

@bp.delete("/courses/<int:cid>")
@auth("admin")
def del_course(cid):
    own_course(cid)
    students = many("SELECT student_id FROM enrollments WHERE course_id=? AND deleted_at IS NULL", cid)
    run("UPDATE courses SET deleted_at=CURRENT_TIMESTAMP WHERE id=?", cid)
    for s in students:
        svc.refresh_weak_subjects(s["student_id"])
    return done("delete", "course", cid)

@bp.post("/enrollments")
@auth("admin")
def enroll():
    d = body(EnrollIn)
    own_course(d.course_id)
    require_student(d.student_id)
    if one("SELECT 1 FROM enrollments WHERE student_id=? AND course_id=?", d.student_id, d.course_id):
        raise APIError(400, "duplicate", "Already enrolled")
    eid = run("INSERT INTO enrollments(student_id,course_id) VALUES (?,?)", d.student_id, d.course_id).lastrowid
    return done("create", "enrollment", eid, d.student_id, 201)

@bp.get("/students/<int:sid>/academics")
@auth()
def academics(sid):
    require_student(sid)
    rows = many("""SELECT e.id AS enrollment_id,c.id AS course_id,c.code,c.name FROM enrollments e
        JOIN courses c ON c.id=e.course_id WHERE e.student_id=? AND e.deleted_at IS NULL AND c.deleted_at IS NULL""", sid)
    for r in rows:
        r["grades"] = many("SELECT id,assessment,score,max_score FROM grades WHERE enrollment_id=? AND deleted_at IS NULL", r["enrollment_id"])
        r["attendance"] = many("SELECT id,date,present FROM attendance WHERE enrollment_id=? AND deleted_at IS NULL ORDER BY date", r["enrollment_id"])
    return ok(rows)

@bp.post("/grades")
@auth("faculty", "admin")
def add_grade():
    d = body(GradeIn)
    e = own_enrollment(d.enrollment_id)
    gid = run("INSERT INTO grades(enrollment_id,assessment,score,max_score) VALUES (?,?,?,?)",
              d.enrollment_id, d.assessment, d.score, d.max_score).lastrowid
    return done("create", "grade", gid, e["student_id"], 201)

@bp.post("/attendance")
@auth("faculty", "admin")
def add_attendance():
    d = body(AttendanceIn)
    e = own_enrollment(d.enrollment_id)
    if one("SELECT 1 FROM attendance WHERE enrollment_id=? AND date=? AND deleted_at IS NULL", d.enrollment_id, str(d.date)):
        raise APIError(400, "duplicate", "Attendance already marked for this date")
    aid = run("INSERT INTO attendance(enrollment_id,date,present) VALUES (?,?,?)", d.enrollment_id, str(d.date), int(d.present)).lastrowid
    return done("create", "attendance", aid, e["student_id"], 201)

def record(table, rid):  # table is a fixed literal below, never user input
    row = one(f"SELECT * FROM {table} WHERE id=? AND deleted_at IS NULL", rid)
    if not row:
        raise not_found("Record")
    return own_enrollment(row["enrollment_id"])["student_id"]

@bp.patch("/grades/<int:rid>")
@auth("faculty", "admin")
def edit_grade(rid):
    sid, d = record("grades", rid), body(GradeEdit)
    run("UPDATE grades SET score=?,max_score=? WHERE id=?", d.score, d.max_score, rid)
    return done("update", "grade", rid, sid)

@bp.patch("/attendance/<int:rid>")
@auth("faculty", "admin")
def edit_attendance(rid):
    sid, d = record("attendance", rid), body(AttendanceEdit)
    run("UPDATE attendance SET present=? WHERE id=?", int(d.present), rid)
    return done("update", "attendance", rid, sid)

@bp.delete("/grades/<int:rid>")
@auth("faculty", "admin")
def del_grade(rid):
    sid = record("grades", rid)
    run("UPDATE grades SET deleted_at=CURRENT_TIMESTAMP WHERE id=?", rid)
    return done("delete", "grade", rid, sid)

@bp.delete("/attendance/<int:rid>")
@auth("faculty", "admin")
def del_attendance(rid):
    sid = record("attendance", rid)
    run("UPDATE attendance SET deleted_at=CURRENT_TIMESTAMP WHERE id=?", rid)
    return done("delete", "attendance", rid, sid)
