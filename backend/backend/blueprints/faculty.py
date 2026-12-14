import csv, io
from flask import Blueprint, g, request, Response
from core import ok, auth, APIError
from db import db, many, audit
from services import student as svc

bp = Blueprint("faculty", __name__, url_prefix="/api/faculty")

def class_rows(at_risk=False):
    admin = g.user["role"] == "admin"
    rows = many("""SELECT DISTINCT p.user_id AS student_id,p.full_name,p.program,p.semester,p.risk_level
        FROM student_profiles p JOIN enrollments e ON e.student_id=p.user_id AND e.deleted_at IS NULL
        JOIN courses c ON c.id=e.course_id AND c.deleted_at IS NULL
        WHERE p.deleted_at IS NULL AND (? OR c.faculty_id=?) ORDER BY p.user_id""", admin, g.user["id"])
    if at_risk:
        rows = [r for r in rows if r["risk_level"] in ("high", "medium")]
        rows.sort(key=lambda r: r["risk_level"] != "high")
    for r in rows:
        stats = svc.course_stats(r["student_id"])
        for key in ("attendance_pct", "marks_pct"):
            values = [s[key] for s in stats if s[key] is not None]
            r[key] = round(sum(values) / len(values), 1) if values else None
    return rows

@bp.get("/class-overview")
@auth("faculty", "admin")
def overview():
    rows = class_rows()
    counts = {k: sum(r["risk_level"] == k for r in rows) for k in ("low", "medium", "high")}
    counts["unassessed"] = sum(r["risk_level"] is None for r in rows)
    return ok({"total": len(rows), "risk_counts": counts, "students": rows})

@bp.get("/at-risk")
@auth("faculty", "admin")
def at_risk():
    return ok(class_rows(at_risk=True))

@bp.get("/export.csv")
@auth("faculty", "admin")
def export():
    cols = ["student_id", "full_name", "program", "semester", "risk_level", "attendance_pct", "marks_pct"]
    safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@\t\r" and v else v  # CSV injection
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(cols)
    writer.writerows([safe(r[c]) for c in cols] for r in class_rows(request.args.get("at_risk") == "1"))
    audit(g.user["id"], "export", "class")
    db().commit()
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=class.csv"})
