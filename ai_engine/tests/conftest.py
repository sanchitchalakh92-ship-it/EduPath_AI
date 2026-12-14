"""Shared pytest fixtures for EduPath AI Engine tests."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from reportlab.pdfgen import canvas


@pytest.fixture(autouse=True)
def enforce_offline_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure tests run offline without external API keys unless explicitly overridden."""
    monkeypatch.setenv("AI_OFFLINE_MODE", "true")
    monkeypatch.delenv("LLM_API_KEY", raising=False)


@pytest.fixture
def sample_student() -> dict:
    return {
        "student_id": "STU_001",
        "academic": {
            "attendance_percentage": 72,
            "internal_marks": {
                "mathematics": 58,
                "programming": 76,
                "database": 64,
            },
            "assignment_completion": 70,
            "study_hours_per_week": 8,
            "previous_performance": 69,
        },
        "skills": ["Python", "HTML", "JavaScript"],
        "verified_skills": ["Python"],
        "weak_subjects": ["Mathematics"],
        "interests": ["Artificial Intelligence", "Web Development"],
        "target_role": "Data Analyst",
        "risk_level": "medium",
        "resume_score": 65,
        "interview_score": 70,
        "available_hours_per_week": 10,
    }


@pytest.fixture
def at_risk_student() -> dict:
    return {
        "student_id": "STU_RISK_01",
        "academic": {
            "attendance_percentage": 42,
            "internal_marks": {
                "mathematics": 38,
                "programming": 45,
                "database": 41,
            },
            "assignment_completion": 40,
            "study_hours_per_week": 3,
            "previous_performance": 48,
        },
        "skills": ["Python"],
        "verified_skills": [],
        "weak_subjects": ["Mathematics", "Database"],
        "interests": ["Backend"],
        "target_role": "Backend Developer",
        "available_hours_per_week": 8,
    }


@pytest.fixture
def sample_pdf_file(tmp_path: Path) -> Path:
    """Create a real multi-line PDF resume in tmp_path using reportlab."""
    pdf_path = tmp_path / "sample_resume.pdf"
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    lines = [
        "Education: B.Tech in Computer Science, CGPA 8.4",
        "Skills: Python3, JS, SQL, Pandas, Git, REST APIs",
        "Projects:",
        "- Built an analytics dashboard processing 10000 records with 92% accuracy.",
        "- Reduced API response latency by 35% using SQL indexing.",
        "Experience: Software Engineering Intern (Summer 2025)",
        "Achievements: Finalist in Campus Hackathon 2025",
    ]
    y = 760
    for ln in lines:
        c.drawString(50, y, ln)
        y -= 20
    c.save()
    pdf_path.write_bytes(buf.getvalue())
    return pdf_path
