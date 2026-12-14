/**
 * EduPath AI — Personalized Learning Path Generator
 */
import { apiRequest } from "../api.js";
import { initProtectedPage } from "../router.js";
import { validateRange } from "../validators.js";
import { clearNode, el, icon, renderErrorState, renderSkeleton, showToast } from "../utils.js";

const ctx = initProtectedPage({ pageTitle: "Personalized Learning Path", allowedRoles: ["student"] });
const root = document.getElementById("learning-root");

let learningData = null;

function computeOverallProgress(weeks) {
  const tasks = weeks.flatMap((w) => w.tasks);
  if (tasks.length === 0) return 0;
  const done = tasks.filter((t) => t.completed).length;
  return Math.round((done / tasks.length) * 100);
}

function renderLearningPage() {
  clearNode(root);
  const d = learningData;
  const pct = computeOverallProgress(d.weeks);

  root.appendChild(
    el("div", { className: "page-header" }, [
      el("div", {}, [
        el("h1", { text: "Personalized Learning Path" }),
        el("p", { className: "page-subtitle", text: "Week-by-week roadmap tailored to your skill gaps and weekly availability." })
      ]),
      el("div", { style: "display:flex;gap:0.5rem;align-items:center;" }, [
        el("span", { className: "badge badge-low", text: `${d.streakWeeks}-Week Learning Streak` }),
        el("span", { className: "badge badge-info", text: `${pct}% Complete` })
      ])
    ])
  );

  // Progress + Replan Controls + Badges
  const hoursInput = el("input", {
    id: "hours-per-week-input",
    type: "number",
    className: "form-control",
    min: 2,
    max: 40,
    value: d.hoursPerWeek,
    style: "max-width:120px;"
  });
  const replanErr = el("div", { className: "form-error" });
  const replanBtn = el("button", { type: "button", className: "btn btn-primary" }, "Re-plan Learning Path");

  replanBtn.addEventListener("click", async () => {
    const err = validateRange(hoursInput.value, 2, 40, "Hours per week");
    if (err) {
      replanErr.textContent = err;
      return;
    }
    replanErr.textContent = "";
    replanBtn.disabled = true;
    replanBtn.textContent = "Re-planning...";
    try {
      const res = await apiRequest("/api/learning/replan", {
        method: "POST",
        body: JSON.stringify({ hoursPerWeek: Number(hoursInput.value) })
      });
      learningData = res.data;
      showToast(learningData.replannedNote || "Learning roadmap updated.", "success");
      renderLearningPage();
    } catch (e) {
      showToast(e.message || "Could not re-plan roadmap.", "error");
    } finally {
      replanBtn.disabled = false;
      replanBtn.textContent = "Re-plan Learning Path";
    }
  });

  root.appendChild(
    el("section", { className: "grid grid-2 mb-4" }, [
      el("div", { className: "card" }, [
        el("div", { style: "display:flex;justify-content:space-between;align-items:center;margin-bottom:0.5rem;" }, [
          el("strong", { text: "Overall Roadmap Progress" }),
          el("strong", { id: "learning-pct-text", text: `${pct}%` })
        ]),
        el("div", { className: "progress-track mb-4" }, [
          el("div", { id: "learning-pct-bar", className: "progress-fill", style: `width:${pct}%` })
        ]),
        el("div", { style: "display:flex;flex-wrap:wrap;gap:0.75rem;align-items:flex-end;" }, [
          el("div", {}, [
            el("label", { className: "form-label", for: "hours-per-week-input", text: "Hours / Week" }),
            hoursInput
          ]),
          replanBtn
        ]),
        replanErr
      ]),
      el("div", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Achievement Badges" }),
        el(
          "div",
          { className: "badge-shelf" },
          d.badges.map((b) =>
            el("div", { className: "achievement-badge" }, [
              icon("check", 16),
              el("div", {}, [
                el("div", { text: b.title }),
                el("div", { className: "text-xs text-muted", text: `Earned ${b.earnedOn}` })
              ])
            ])
          )
        )
      ])
    ])
  );

  // Week-by-Week Roadmap
  for (const week of d.weeks) {
    const weekCard = el("section", { className: "week-card" }, [
      el("div", { className: "card-header" }, [
        el("div", {}, [
          el("h2", { className: "card-title", text: week.title }),
          el("p", { className: "card-subtitle", text: `Objective: ${week.objective}` })
        ]),
        el("span", {
          className: "badge badge-neutral",
          text: `${week.tasks.filter((t) => t.completed).length}/${week.tasks.length} done`
        })
      ])
    ]);

    for (const task of week.tasks) {
      const titleSpan = el("span", {
        className: `text-sm ${task.completed ? "task-completed" : ""}`,
        style: "font-weight:600;",
        text: task.title
      });

      const checkbox = el("input", {
        type: "checkbox",
        className: "task-checkbox",
        checked: task.completed
      });

      checkbox.addEventListener("change", async () => {
        const prev = task.completed;
        task.completed = checkbox.checked;
        renderLearningPage();
        try {
          await apiRequest(`/api/learning/tasks/${task.id}`, {
            method: "PATCH",
            body: JSON.stringify({ completed: task.completed })
          });
          showToast(task.completed ? "Activity marked complete!" : "Activity marked incomplete.", "success");
        } catch (err) {
          task.completed = prev;
          renderLearningPage();
          showToast(err.message || "Failed to save progress.", "error");
        }
      });

      weekCard.appendChild(
        el("div", { className: "task-row" }, [
          el("label", { className: "task-checkbox-label" }, [
            checkbox,
            el("div", {}, [
              titleSpan,
              el("div", { className: "text-xs text-muted", text: `Resource: ${task.resource}` })
            ])
          ]),
          el("span", { className: "badge badge-neutral", text: task.duration })
        ])
      );
    }

    root.appendChild(weekCard);
  }
}

async function load() {
  if (!ctx || !ctx.authorized) return;
  renderSkeleton(root, 3);
  try {
    const res = await apiRequest("/api/learning/path");
    learningData = res.data;
    renderLearningPage();
  } catch (err) {
    renderErrorState(root, { message: err.message, onRetry: load });
  }
}

load();
