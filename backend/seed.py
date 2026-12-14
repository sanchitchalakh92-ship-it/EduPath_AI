"""Demo data. ALL DATA IS SYNTHETIC. Usage: python seed.py [--reset]"""
import json, os, random, sys
from datetime import date, timedelta
from werkzeug.security import generate_password_hash
from config import settings
from db import connect, migrate

PASSWORD = "Demo@12345"
ROLES = {"Backend Developer": ["Python", "Flask", "SQL", "Git", "REST APIs"],
         "Data Analyst": ["SQL", "Excel", "Python", "Statistics", "Power BI"],
         "Frontend Developer": ["HTML", "CSS", "JavaScript", "React", "Git"]}
COURSES = [("CS301", "Data Structures"), ("CS302", "Database Systems"), ("MA301", "Statistics")]
RESUMES = {"ready": "PROJECTS\nBuilt a library REST APIs service with Python, Flask, SQL and Git. Cut query time by 40%.",
           "risk": "EDUCATION\nSecond year computer student. Basic HTML and Python. Interested in web work."}

def seed(path):
    migrate(path)
    con = connect(path)
    if con.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        sys.exit("Database already has data. Use --reset to rebuild it.")
    rng, pw = random.Random(42), generate_password_hash(PASSWORD)
    add = lambda sql, *a: con.execute(sql, a).lastrowid
    roles = [add("INSERT INTO roles(name,required_skills) VALUES (?,?)", n, json.dumps(s)) for n, s in ROLES.items()]

    def user(email, role="student", name=None, status="enrolled", level=None, weak=(), target=None):
        uid = add("INSERT INTO users(email,password_hash,role) VALUES (?,?,?)", email, pw, role)
        if role == "student":
            add("""INSERT INTO student_profiles(user_id,full_name,status,program,semester,target_role_id,risk_level,weak_subjects)
                   VALUES (?,?,?,?,?,?,?,?)""", uid, name, status, "B.Tech CSE", None if status == "applicant" else 5,
                target, level, json.dumps(list(weak)))
        return uid

    faculty = user("faculty@demo.edu", "faculty")
    user("admin@demo.edu", "admin")
    courses = [add("INSERT INTO courses(code,name,faculty_id) VALUES (?,?,?)", c, n, faculty) for c, n in COURSES]

    def academics(uid, att, marks):
        for cid in courses:
            e = add("INSERT INTO enrollments(student_id,course_id) VALUES (?,?)", uid, cid)
            present = round(att * 20)
            days = [1] * present + [0] * (20 - present)
            rng.shuffle(days)
            for i, p in enumerate(days):
                add("INSERT INTO attendance(enrollment_id,date,present) VALUES (?,?,?)", e, str(date(2026, 8, 3) + timedelta(i * 3)), p)
            for test in ("Internal 1", "Internal 2"):
                add("INSERT INTO grades(enrollment_id,assessment,score,max_score) VALUES (?,?,?,50)",
                    e, test, max(0, min(50, round(marks / 2 + rng.randint(-2, 2)))))

    def skill(uid, name, verified):
        add("INSERT INTO skills(user_id,name,proficiency,verified,source) VALUES (?,?,?,?,?)",
            uid, name, 4 if verified else 2, int(verified), "interview" if verified else "self")

    def risk(uid, score, level, reason):
        add("INSERT INTO risk_predictions(user_id,score,level,reasons,model_version,source) VALUES (?,?,?,?,'seed','fallback')",
            uid, score, level, json.dumps([reason]))

    weak = [n for _, n in COURSES]
    at_risk = user("atrisk@demo.edu", name="Demo Aarav", level="high", weak=weak, target=roles[0])
    ready = user("ready@demo.edu", name="Demo Meera", level="low", target=roles[0])
    user("applicant@demo.edu", name="Demo Kabir", status="applicant")
    academics(at_risk, 0.55, 40); academics(ready, 0.95, 86)
    risk(at_risk, 90, "high", "Low attendance and marks"); risk(ready, 0, "low", "No risk signals found")
    for n in ("Python", "HTML"): skill(at_risk, n, False)
    for n in ("Python", "Flask", "SQL", "Git"): skill(ready, n, True)
    add("INSERT INTO resumes(user_id,text_redacted) VALUES (?,?)", ready, RESUMES["ready"])
    add("INSERT INTO resumes(user_id,text_redacted) VALUES (?,?)", at_risk, RESUMES["risk"])
    sid = add("INSERT INTO interview_sessions(user_id,role_name,status,overall_score) VALUES (?,'Backend Developer','completed',8)", ready)
    for i, s in enumerate(["Python", "Flask", "SQL"], 1):
        add("""INSERT INTO interview_turns(session_id,turn_no,skill,question,answer,score,feedback,source)
               VALUES (?,?,?,?,?,8,'Clear answer with an example.','fallback')""",
            sid, i, s, f"Explain a project where you used {s}.", f"I used {s} in a synthetic library project.")

    for i in range(1, 29):  # with the two demo students: a class of 30
        level = "high" if i <= 4 else "medium" if i <= 10 else "low"
        att, marks = {"high": (0.55, 42), "medium": (0.70, 58), "low": (0.90, 76)}[level]
        uid = user(f"student{i:02}@demo.edu", name=f"Synthetic Student {i:02}", level=level,
                   weak=weak if level == "high" else (), target=rng.choice(roles))
        academics(uid, att, marks)
        for n in rng.sample(["Python", "SQL", "Git", "HTML", "Excel"], 2): skill(uid, n, False)
        risk(uid, {"high": 90, "medium": 55, "low": 10}[level], level, "Synthetic baseline")
    con.commit()
    con.close()

if __name__ == "__main__":
    path = settings()["DATABASE"]
    if "--reset" in sys.argv:
        for suffix in ("", "-wal", "-shm"):
            if os.path.exists(path + suffix): os.remove(path + suffix)
    seed(path)
    print(f"Seeded {path} with SYNTHETIC data. Password for all demo accounts: {PASSWORD}")
