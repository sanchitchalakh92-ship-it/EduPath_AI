import sqlite3
from pathlib import Path
from flask import g, current_app

BASE = Path(__file__).parent
TOUCH = ["users","student_profiles","courses","enrollments","attendance","grades","skills","resumes",
         "learning_plans","learning_plan_items","interview_sessions","interview_turns","notifications"]

def connect(path):
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA journal_mode=WAL")
    return con

def migrate(path):
    """schema.sql is version 1; add migrations/002_name.sql, 003_... for later changes."""
    con = connect(path)
    version = con.execute("PRAGMA user_version").fetchone()[0]
    steps = [(1, BASE / "schema.sql")] + sorted(
        (int(p.name.split("_")[0]), p) for p in (BASE / "migrations").glob("*.sql"))
    for number, file in steps:
        if number <= version:
            continue
        sql = file.read_text()
        if number == 1:
            sql += "".join(
                f"CREATE TRIGGER touch_{t} AFTER UPDATE ON {t} WHEN NEW.updated_at = OLD.updated_at "
                f"BEGIN UPDATE {t} SET updated_at = CURRENT_TIMESTAMP WHERE rowid = NEW.rowid; END;" for t in TOUCH)
        con.executescript(f"BEGIN; {sql}; PRAGMA user_version={number}; COMMIT;")
    con.close()

def db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db

def close_db(_=None):
    con = g.pop("db", None)
    if con:
        con.close()  # uncommitted work is rolled back

def one(sql, *args):
    row = db().execute(sql, args).fetchone()
    return dict(row) if row else None

def many(sql, *args):
    return [dict(r) for r in db().execute(sql, args).fetchall()]

def run(sql, *args):
    return db().execute(sql, args)

def audit(actor, action, entity, entity_id=None):
    run("INSERT INTO audit_log(actor_id,action,entity,entity_id) VALUES (?,?,?,?)", actor, action, entity, entity_id)
