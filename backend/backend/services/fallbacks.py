"""Deterministic rules used when the AI engine is missing, slow or broken.
Same signatures and output shapes as Laptop 3's ai_engine functions."""
import re

def predict_risk(ctx):
    score, reasons = 0, []
    att = [c["attendance_pct"] for c in ctx["courses"] if c["attendance_pct"] is not None]
    marks = [c["marks_pct"] for c in ctx["courses"] if c["marks_pct"] is not None]
    if att and (a := sum(att) / len(att)) < 75:
        score += 35; reasons.append(f"Average attendance is {a:.0f}% (below 75%)")
    if marks and (m := sum(marks) / len(marks)) < 60:
        score += 40 if m < 50 else 20; reasons.append(f"Average marks are {m:.0f}%")
    if ctx["weak_subjects"]:
        score += min(25, 10 * len(ctx["weak_subjects"])); reasons.append("Weak in: " + ", ".join(ctx["weak_subjects"]))
    level = "high" if score >= 60 else "medium" if score >= 30 else "low"
    if not att and not marks:
        reasons.append("No academic records yet")
    return {"score": min(score, 100), "level": level, "reasons": reasons or ["No risk signals found"]}

def analyze_resume(ctx):
    text = ctx["resume_text"].lower()
    found = [s for s in ctx["skill_vocabulary"]
             if re.search(rf"(?<!\w){re.escape(s.lower())}(?!\w)", text)]
    tips = []
    if "project" not in text: tips.append("Add a projects section")
    if not re.search(r"\d+\s*%", text): tips.append("Quantify at least one result")
    return {"skills": found, "score": min(100, 30 + 10 * len(found)), "suggestions": tips}

def career_recommend(ctx):
    have = {s["name"].lower(): (1.0 if s["verified"] else 0.6) for s in ctx["skills"]}
    out = []
    for role in ctx["roles"]:
        req = role["required_skills"]
        out.append({"role": role["name"],
                    "match_score": round(100 * sum(have.get(s.lower(), 0) for s in req) / max(len(req), 1), 1),
                    "missing_skills": [s for s in req if s.lower() not in have]})
    return {"recommendations": sorted(out, key=lambda r: -r["match_score"])[:3]}

def learning_path(ctx):
    have = {s["name"].lower() for s in ctx["skills"] if s["verified"]}
    gaps = [s for s in (ctx["target_role"] or {}).get("required_skills", []) if s.lower() not in have]
    topics = [(f"Revise {s}", None) for s in ctx["weak_subjects"]] + [(f"Learn and practise {s}", s) for s in gaps]
    topics = topics or [("Build a portfolio project", None)]
    return {"items": [{"title": t, "skill": s, "week": i + 1} for i, (t, s) in enumerate(topics[:8])]}

FAQ = {"fee": "Fee details depend on the program; please confirm with the admissions office.",
       "eligib": "Typical undergraduate eligibility is 10+2 with the required subjects; confirm the cut-off with the office.",
       "document": "Keep mark sheets, ID proof, transfer certificate and photographs ready.",
       "deadline": "Deadlines change every cycle; please check the official admission notice."}

def admission_chat(ctx):
    q = ctx["question"].lower()
    answer = next((v for k, v in FAQ.items() if k in q),
                  "I can help with fees, eligibility, documents and deadlines. Please contact the admissions office for details.")
    return {"answer": answer}

def interview_question(ctx):
    skills = ctx["focus_skills"] or ["problem solving"]
    skill = skills[ctx["turn_no"] % len(skills)] if ctx["turn_no"] < len(skills) else skills[-1]
    prompts = ["Explain a project where you used {}.", "What is a common mistake with {}, and how do you avoid it?",
               "How would you teach {} to a beginner? Give an example."]
    return {"skill": skill, "question": prompts[ctx["turn_no"] % 3].format(skill)}

def interview_evaluate(ctx):
    answer = ctx["answer"].lower()
    score = min(7, len(answer.split()) // 8) + (1 if ctx["skill"].lower() in answer else 0) \
            + (1 if re.search(r"example|because|project", answer) else 0)
    return {"score": min(score, 10), "feedback": "Rough automatic estimate. Explain your reasoning and give a concrete example."}
