"""Tests for Module 4: Personalized Learning Path Generator & Replanner."""

from __future__ import annotations

from ai_engine.learning_path import generate_learning_path, replan_learning_path


def test_generate_learning_path_prerequisite_order(sample_student: dict) -> None:
    res = generate_learning_path(
        {
            "student_context": sample_student,
            "target_role": "Data Scientist",
            "deadline_weeks": 8,
            "available_hours_per_week": 10,
        }
    )
    assert res["status"] == "success"
    data = res["data"]
    skills_order = data["prioritized_skills"]
    # Pandas must appear before Scikit-Learn / Machine Learning
    if "Pandas" in skills_order and "Scikit-Learn" in skills_order:
        assert skills_order.index("Pandas") < skills_order.index("Scikit-Learn")
    if "Statistics" in skills_order and "Machine Learning" in skills_order:
        assert skills_order.index("Statistics") < skills_order.index("Machine Learning")
    # Weak subject Mathematics is prioritized
    assert "Mathematics" in skills_order


def test_generate_learning_path_limited_hours_and_deadline(sample_student: dict) -> None:
    res = generate_learning_path(
        {
            "student_context": sample_student,
            "target_role": "Full Stack Developer",
            "deadline_weeks": 2,
            "available_hours_per_week": 4,
        }
    )
    assert res["status"] == "success"
    assert len(res["data"]["weekly_roadmap"]) <= 2
    assert any("exceeds" in w.lower() or "deferred" in w.lower() for w in res["warnings"])


def test_generate_learning_path_skips_invalid_resource(sample_student: dict) -> None:
    bad_resources = [
        {"resource_id": "BAD_1", "title": "Bad", "url": "http://insecure.local", "skill": "Python"},
        {
            "resource_id": "GOOD_1",
            "title": "Official Python Docs",
            "url": "https://docs.python.org/3/tutorial/",
            "topic": "Basics",
            "skill": "Python",
            "difficulty": "beginner",
            "estimated_hours": 4.0,
            "source": "PSF",
            "free_access": True,
            "prerequisites": [],
        },
    ]
    res = generate_learning_path(
        {"student_context": sample_student, "target_role": "Python Developer"},
        resources_override=bad_resources,
    )
    assert res["status"] == "success"
    assert any("skipped 1 invalid resource" in w.lower() for w in res["warnings"])


def test_replan_learning_path_preserves_completed_tasks(sample_student: dict) -> None:
    initial = generate_learning_path(
        {
            "student_context": sample_student,
            "target_role": "Data Analyst",
            "deadline_weeks": 6,
            "available_hours_per_week": 8,
        }
    )
    first_task_id = initial["data"]["weekly_roadmap"][0]["tasks"][0]["task_id"]
    replanned = replan_learning_path(
        sample_student,
        initial["data"],
        {
            "completed_tasks": [first_task_id],
            "verified_skills": ["SQL"],
            "available_hours_per_week": 12,
        },
    )
    assert replanned["status"] == "success"
    assert "Preserved 1 completed task" in replanned["data"]["replan_summary"]
    all_tasks = [
        t for w in replanned["data"]["weekly_roadmap"] for t in w["tasks"]
    ]
    completed_ids = {t["task_id"] for t in all_tasks if t["completed"]}
    assert first_task_id in completed_ids
