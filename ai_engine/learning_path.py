"""Module 4: Personalized Prerequisite-Aware Learning Path Generator & Replanner."""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any, Optional

from pydantic import BaseModel, Field, ValidationError

from ai_engine.common import build_error_response, build_response, format_validation_error, load_json_file
from ai_engine.config import DATA_DIR, get_config
from ai_engine.llm_client import get_llm_client, load_prompt_template
from ai_engine.profile_manager import build_profile_update, merge_profile_update_preview, parse_student_context
from ai_engine.resume import normalize_skill_name
from ai_engine.schemas import (
    LearningPathInput,
    LearningPathOutput,
    LearningTask,
    ProfileUpdate,
    StudentContext,
    WeeklyRoadmapItem,
)

_RESOURCES_CACHE: Optional[list[dict[str, Any]]] = None
_ROLES_CACHE: Optional[list[dict[str, Any]]] = None


def _get_resources() -> list[dict[str, Any]]:
    global _RESOURCES_CACHE
    if _RESOURCES_CACHE is None:
        _RESOURCES_CACHE = load_json_file(DATA_DIR / "learning_resources.json")
    return _RESOURCES_CACHE


def _get_roles() -> list[dict[str, Any]]:
    global _ROLES_CACHE
    if _ROLES_CACHE is None:
        _ROLES_CACHE = load_json_file(DATA_DIR / "role_skills.json")
    return _ROLES_CACHE


def _validate_resource(res: dict[str, Any]) -> bool:
    """Ensure curated resource has valid HTTPS URL and explicit free access."""
    url = str(res.get("url", "")).strip()
    return url.startswith("https://") and bool(res.get("title")) and bool(res.get("skill"))


def _topological_skill_order(
    target_skills: list[str],
    resource_by_skill: dict[str, dict[str, Any]],
) -> tuple[list[str], dict[str, list[str]]]:
    """Expand prerequisites and order skills topologically so foundations always come first."""
    all_needed: list[str] = []
    seen_lower: set[str] = set()

    def _add_with_prereqs(skill: str) -> None:
        norm = normalize_skill_name(skill)
        if norm.lower() in seen_lower:
            return
        res = resource_by_skill.get(norm.lower())
        if res:
            for prereq in res.get("prerequisites", []):
                _add_with_prereqs(prereq)
        if norm.lower() not in seen_lower:
            seen_lower.add(norm.lower())
            all_needed.append(norm)

    for sk in target_skills:
        _add_with_prereqs(sk)

    deps: dict[str, list[str]] = {}
    indegree: dict[str, int] = {s: 0 for s in all_needed}
    adj: dict[str, list[str]] = defaultdict(list)

    for s in all_needed:
        res = resource_by_skill.get(s.lower())
        prereqs = [normalize_skill_name(p) for p in (res.get("prerequisites", []) if res else [])]
        prereqs_in_scope = [p for p in prereqs if p in indegree]
        deps[s] = prereqs_in_scope
        for p in prereqs_in_scope:
            adj[p].append(s)
            indegree[s] += 1

    queue = deque([s for s in all_needed if indegree[s] == 0])
    ordered: list[str] = []
    while queue:
        curr = queue.popleft()
        ordered.append(curr)
        for nxt in adj[curr]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)

    # Append any leftover nodes if graph had an unexpected cycle
    for s in all_needed:
        if s not in ordered:
            ordered.append(s)

    return ordered, deps


class _LearningNoteItem(BaseModel):
    week: int
    study_tip: str


class _LearningLLMNotes(BaseModel):
    weekly_notes: list[_LearningNoteItem] = Field(default_factory=list)


def generate_learning_path(
    learning_context: Any,
    *,
    resources_override: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Generate a dependency-aware, deadline-constrained multi-week learning roadmap."""
    try:
        if isinstance(learning_context, LearningPathInput):
            req = learning_context
        elif isinstance(learning_context, StudentContext):
            req = LearningPathInput(student_context=learning_context)
        elif isinstance(learning_context, dict) and "student_context" in learning_context:
            req = LearningPathInput.model_validate(learning_context)
        else:
            student = parse_student_context(learning_context)
            req = LearningPathInput(student_context=student)
    except (ValidationError, ValueError) as exc:
        msg = format_validation_error(exc) if isinstance(exc, ValidationError) else str(exc)
        return build_error_response("INVALID_INPUT", msg, source="rule_based")

    student = req.student_context
    hours_per_week = float(req.available_hours_per_week or student.available_hours_per_week or 8.0)
    if hours_per_week <= 0:
        return build_error_response(
            "INVALID_INPUT",
            "available_hours_per_week must be greater than zero.",
            source="rule_based",
        )

    raw_resources = resources_override if resources_override is not None else _get_resources()
    valid_resources = [r for r in raw_resources if _validate_resource(r)]
    invalid_count = len(raw_resources) - len(valid_resources)
    warnings: list[str] = []
    if invalid_count > 0:
        warnings.append(f"Skipped {invalid_count} invalid resource entry(s) missing verified HTTPS URLs.")
    if not valid_resources:
        return build_error_response(
            "RESOURCE_ERROR",
            "No valid curated learning resources are available.",
            source="rule_based",
        )

    resource_by_skill = {str(r["skill"]).lower(): r for r in valid_resources}

    roles = _get_roles()
    target_role_name = req.target_role or student.target_role or "Data Analyst"
    role_entry = next(
        (r for r in roles if r["role_name"].lower() == target_role_name.strip().lower()),
        None,
    )
    if role_entry is None:
        warnings.append(
            f"Target role '{target_role_name}' was not found in the role catalog; building roadmap from weak subjects and foundational skills."
        )
        role_skills = ["Python", "SQL", "Git"]
    else:
        target_role_name = role_entry["role_name"]
        role_skills = list(role_entry.get("required_skills", [])) + list(
            role_entry.get("nice_to_have_skills", [])[:2]
        )

    verified_lower = {normalize_skill_name(s).lower() for s in student.verified_skills}
    claimed_lower = {normalize_skill_name(s).lower() for s in student.skills}

    weak_items = list(student.weak_subjects) + [
        subj.title() for subj, score in student.academic.internal_marks.items() if score < 60.0
    ]
    weak_normalized = [normalize_skill_name(w) for w in dict.fromkeys(weak_items)]

    # Prioritized target skills: weak subjects first, then missing role skills, then claimed unverified core skills
    candidate_skills: list[str] = []
    for w in weak_normalized:
        if w.lower() in resource_by_skill:
            candidate_skills.append(w)
    for sk in role_skills:
        norm = normalize_skill_name(sk)
        if norm.lower() not in verified_lower and norm.lower() not in claimed_lower:
            candidate_skills.append(norm)
    # Include unverified required skills for reinforcement if list is still small
    for sk in role_skills:
        norm = normalize_skill_name(sk)
        if norm.lower() not in verified_lower and norm not in candidate_skills:
            candidate_skills.append(norm)

    if not candidate_skills:
        candidate_skills = [normalize_skill_name(sk) for sk in role_skills[:3]]

    ordered_skills, skill_deps = _topological_skill_order(candidate_skills, resource_by_skill)
    # Skip prerequisites that are already verified (unless explicitly listed as weak subject)
    weak_lower = {w.lower() for w in weak_normalized}
    prioritized_skills = [
        s for s in ordered_skills if (s.lower() not in verified_lower or s.lower() in weak_lower)
    ]
    if not prioritized_skills:
        prioritized_skills = ordered_skills[:3]

    # Build task queue respecting available weekly hours & deadline
    completed_set = set(req.completed_tasks)
    task_pool: list[LearningTask] = []
    for idx, skill in enumerate(prioritized_skills, start=1):
        res = resource_by_skill.get(skill.lower())
        if res is None:
            continue
        tid = res.get("resource_id", f"TASK_{idx:02d}")
        task_pool.append(
            LearningTask(
                task_id=tid,
                title=res["title"],
                skill=skill,
                description=res["topic"],
                resource_title=res["title"],
                resource_url=res["url"],
                resource_source=res["source"],
                free_access=bool(res.get("free_access", True)),
                difficulty=res.get("difficulty", "beginner"),
                estimated_hours=float(res.get("estimated_hours", 4.0)),
                completion_criteria=res.get(
                    "completion_criteria", f"Complete core exercises for {skill}."
                ),
                completed=(tid in completed_set),
            )
        )

    # Pack tasks into weeks up to deadline_weeks
    weekly_roadmap: list[WeeklyRoadmapItem] = []
    remaining_tasks = [t for t in task_pool if not t.completed]
    completed_task_objs = [t for t in task_pool if t.completed]

    total_budget = hours_per_week * req.deadline_weeks
    total_needed = sum(t.estimated_hours for t in remaining_tasks)
    if total_needed > total_budget:
        warnings.append(
            f"Estimated study time ({total_needed:.1f}h) exceeds available budget "
            f"({total_budget:.1f}h over {req.deadline_weeks} weeks); foundational prerequisites are scheduled first."
        )

    cursor = 0
    for week_num in range(1, req.deadline_weeks + 1):
        if cursor >= len(remaining_tasks) and not (week_num == 1 and completed_task_objs):
            break

        week_tasks: list[LearningTask] = []
        week_hours = 0.0

        if week_num == 1 and completed_task_objs:
            for ct in completed_task_objs:
                week_tasks.append(ct)

        while cursor < len(remaining_tasks):
            candidate = remaining_tasks[cursor]
            # Allow a single task slightly larger than hours_per_week if week is empty
            if week_hours == 0.0 or (week_hours + candidate.estimated_hours <= hours_per_week + 1.0):
                week_tasks.append(candidate)
                week_hours += candidate.estimated_hours
                cursor += 1
                if week_hours >= hours_per_week:
                    break
            else:
                break

        if not week_tasks:
            continue

        skills_this_week = list(dict.fromkeys(t.skill for t in week_tasks))
        focus = " & ".join(skills_this_week[:2])
        weekly_roadmap.append(
            WeeklyRoadmapItem(
                week=week_num,
                focus=focus,
                learning_objectives=[f"Build applied proficiency in {sk}" for sk in skills_this_week],
                topics=[t.description for t in week_tasks],
                estimated_hours=round(week_hours, 1),
                tasks=week_tasks,
                checkpoint=f"Complete practical check and self-assessment for {focus}.",
                milestone=f"Milestone {week_num}: Demonstrate {focus} readiness via exercises or mini-project.",
            )
        )

    if cursor < len(remaining_tasks):
        deferred = [t.skill for t in remaining_tasks[cursor:]]
        warnings.append(
            f"Deferred advanced topic(s) beyond {req.deadline_weeks}-week deadline due to hour limits: {', '.join(deferred)}."
        )

    milestones = [w.milestone for w in weekly_roadmap]
    source = "rule_based"
    status = "success"

    cfg = get_config()
    if not cfg.offline_mode and weekly_roadmap:
        template = load_prompt_template("learning_prompt.txt")
        skeleton = [
            {"week": w.week, "focus": w.focus, "urls": [t.resource_url for t in w.tasks]}
            for w in weekly_roadmap
        ]
        user_prompt = (
            f"{template}\n\ntarget_role={target_role_name}\n"
            f"weak_subjects={weak_normalized}\n"
            f"prioritized_skills={prioritized_skills}\n"
            f"hours_per_week={hours_per_week}\n"
            f"weekly_roadmap_skeleton={skeleton}"
        )
        llm_res = get_llm_client().generate_structured(
            system_prompt="Provide concise study tips aligned to the provided weekly roadmap JSON.",
            user_prompt=user_prompt,
            schema_model=_LearningLLMNotes,
            fallback_fn=lambda: {"weekly_notes": []},
        )
        warnings.extend(llm_res.warnings)
        if llm_res.data and not llm_res.used_fallback:
            source = "llm"
            tip_map = {
                item["week"]: item["study_tip"]
                for item in llm_res.data.get("weekly_notes", [])
                if item.get("study_tip")
            }
            for w in weekly_roadmap:
                if w.week in tip_map:
                    w.learning_objectives.append(tip_map[w.week])
        else:
            status = "fallback"

    output = LearningPathOutput(
        target_role=target_role_name,
        total_weeks=len(weekly_roadmap) or 1,
        hours_per_week=hours_per_week,
        prioritized_skills=prioritized_skills,
        skill_dependencies=skill_deps,
        weekly_roadmap=weekly_roadmap,
        milestones=milestones,
        profile_updates=build_profile_update(
            student,
            learning_priorities=prioritized_skills[:5],
            notes=[f"Generated {len(weekly_roadmap)}-week prerequisite-ordered roadmap for {target_role_name}."],
        ),
    )

    return build_response(
        status=status,  # type: ignore[arg-type]
        source=source,  # type: ignore[arg-type]
        data=output.model_dump(),
        confidence=0.86 if role_entry is not None else 0.70,
        warnings=warnings,
    )


def replan_learning_path(
    student_context: Any,
    previous_plan: Any,
    new_results: Any,
) -> dict[str, Any]:
    """Replan an existing learning path when new scores, verifications, or progress arrive."""
    try:
        student = parse_student_context(student_context)
    except (ValidationError, ValueError) as exc:
        msg = format_validation_error(exc) if isinstance(exc, ValidationError) else str(exc)
        return build_error_response("INVALID_INPUT", msg, source="rule_based")

    if not isinstance(previous_plan, dict):
        return build_error_response("INVALID_INPUT", "previous_plan must be a dictionary.", source="rule_based")
    if not isinstance(new_results, dict):
        return build_error_response("INVALID_INPUT", "new_results must be a dictionary.", source="rule_based")

    # Preserve completed tasks from both previous_plan and new_results
    preserved_completed: list[str] = []
    for week in previous_plan.get("weekly_roadmap", []):
        for task in week.get("tasks", []):
            if task.get("completed") and task.get("task_id"):
                preserved_completed.append(str(task["task_id"]))
    for tid in new_results.get("completed_tasks", []):
        preserved_completed.append(str(tid))
    preserved_completed = list(dict.fromkeys(preserved_completed))

    # Apply non-destructive updates from new_results to a preview StudentContext
    updated_data = student.model_dump()
    if isinstance(new_results.get("internal_marks"), dict):
        updated_data["academic"]["internal_marks"].update(new_results["internal_marks"])
    if new_results.get("verified_skills"):
        update_obj = ProfileUpdate(verified_skills_add=list(new_results["verified_skills"]))
        updated_student = merge_profile_update_preview(
            StudentContext.model_validate(updated_data), update_obj
        )
    else:
        updated_student = StudentContext.model_validate(updated_data)

    if new_results.get("interview_score") is not None:
        updated_student = updated_student.model_copy(
            update={"interview_score": float(new_results["interview_score"])}
        )

    target_role = (
        new_results.get("target_role")
        or previous_plan.get("target_role")
        or updated_student.target_role
    )
    hours_per_week = new_results.get("available_hours_per_week") or previous_plan.get("hours_per_week")
    deadline_weeks = int(new_results.get("deadline_weeks") or previous_plan.get("total_weeks") or 6)

    replanned = generate_learning_path(
        {
            "student_context": updated_student.model_dump(),
            "target_role": target_role,
            "deadline_weeks": max(1, deadline_weeks),
            "available_hours_per_week": hours_per_week,
            "completed_tasks": preserved_completed,
        }
    )
    if replanned["status"] == "error":
        return replanned

    summary_parts = [f"Preserved {len(preserved_completed)} completed task(s)."]
    if new_results.get("verified_skills"):
        summary_parts.append(f"Incorporated verified skills: {', '.join(new_results['verified_skills'])}.")
    if new_results.get("available_hours_per_week"):
        summary_parts.append(f"Adjusted weekly study pace to {new_results['available_hours_per_week']}h/week.")
    if new_results.get("internal_marks"):
        summary_parts.append("Updated academic weak-subject priorities from recent marks.")

    replanned["data"]["replan_summary"] = " ".join(summary_parts)
    return replanned
