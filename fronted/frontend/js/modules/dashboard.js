/**
 * EduPath AI — Unified Student Dashboard Module (Progressive Disclosure)
 */
import { apiRequest } from "../api.js";
import { initProtectedPage } from "../router.js";
import { getChartPalette, onThemeRedraw, renderChart } from "../charts.js";
import { clearNode, el, icon, renderErrorState, renderSkeleton, riskBadge } from "../utils.js";

const ctx = initProtectedPage({ pageTitle: "Student Dashboard", allowedRoles: ["student"] });
const root = document.getElementById("dashboard-root");

let lastDashboardData = null;

function createDisclosureSection(title, subtitle, contentNode, defaultOpen = false) {
  const panelId = `panel-${title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
  const panel = el("div", { id: panelId, className: `disclosure-panel ${defaultOpen ? "" : "hidden"}` }, contentNode);
  const statusSpan = el("span", { className: "text-xs text-muted", text: defaultOpen ? "Hide details" : "Show details" });

  const toggleBtn = el(
    "button",
    {
      type: "button",
      className: "disclosure-btn",
      "aria-expanded": String(defaultOpen),
      "aria-controls": panelId,
      onClick: () => {
        const isOpen = toggleBtn.getAttribute("aria-expanded") === "true";
        toggleBtn.setAttribute("aria-expanded", String(!isOpen));
        panel.classList.toggle("hidden", isOpen);
        statusSpan.textContent = isOpen ? "Show details" : "Hide details";
        if (!isOpen && lastDashboardData) drawOverviewChart(lastDashboardData.academicOverview);
      }
    },
    [
      el("div", { style: "text-align:left;" }, [
        el("div", { text: title }),
        subtitle ? el("div", { className: "text-xs text-muted", style: "font-weight:400;", text: subtitle }) : null
      ]),
      statusSpan
    ]
  );

  return el("section", { className: "card mt-4" }, [toggleBtn, panel]);
}

function drawOverviewChart(overview) {
  if (!overview || !document.getElementById("dash-overview-chart")) return;
  const p = getChartPalette();
  renderChart(
    "dash-overview-chart",
    {
      type: "line",
      data: {
        labels: overview.labels,
        datasets: [
          {
            label: "Marks (%)",
            data: overview.marksPct,
            borderColor: p.c1,
            backgroundColor: p.c1,
            tension: 0.3
          },
          {
            label: "Attendance (%)",
            data: overview.attendancePct,
            borderColor: p.c2,
            backgroundColor: p.c2,
            tension: 0.3
          }
        ]
      },
      options: { scales: { y: { min: 40, max: 100 } } }
    },
    "Line chart comparing monthly academic marks percentage and attendance percentage."
  );
}

function renderDashboard(data) {
  lastDashboardData = data;
  clearNode(root);

  const header = el("div", { className: "page-header" }, [
    el("div", {}, [
      el("h1", { text: `Welcome back, ${data.studentName}` }),
      el("p", { className: "page-subtitle", text: `${data.semester} • Advisory academic & career overview` })
    ]),
    el("a", { href: "learning-path.html", className: "btn btn-primary" }, [icon("book", 16), "Resume Learning Path"])
  ]);
  root.appendChild(header);

  // 4 Primary Summary Cards
  const { academicRisk, careerReadiness, nextLearningTask, recentInterviewScore } = data.summaryCards;
  const summaryGrid = el("section", { className: "grid grid-4 summary-grid", "aria-label": "Key performance summary" }, [
    el("article", { className: "card kpi-card" }, [
      el("span", { className: "kpi-label", text: "Academic Risk Score" }),
      el("div", { className: "summary-card-meta" }, [
        el("span", { className: "kpi-value", text: `${academicRisk.score}/100` }),
        riskBadge(academicRisk.category)
      ]),
      el("p", { className: "text-xs text-muted", text: academicRisk.summary }),
      el("a", { href: "performance.html", className: "text-xs", text: "Open risk simulator →" })
    ]),
    el("article", { className: "card kpi-card" }, [
      el("span", { className: "kpi-label", text: "Career Readiness" }),
      el("div", { className: "summary-card-meta" }, [
        el("span", { className: "kpi-value", text: `${careerReadiness.score}%` }),
        el("span", { className: "badge badge-info", text: careerReadiness.delta })
      ]),
      el("p", { className: "text-xs text-muted", text: careerReadiness.summary }),
      el("a", { href: "career-recommendations.html", className: "text-xs", text: "Explore career matches →" })
    ]),
    el("article", { className: "card kpi-card" }, [
      el("span", { className: "kpi-label", text: "Next Learning Task" }),
      el("div", { className: "text-sm", style: "font-weight:700;", text: nextLearningTask.title }),
      el("div", { className: "text-xs text-muted", text: `${nextLearningTask.weekLabel} • ~${nextLearningTask.estimatedMinutes} min` }),
      el("a", { href: nextLearningTask.link || "learning-path.html", className: "text-xs mt-2", text: "Go to task →" })
    ]),
    el("article", { className: "card kpi-card" }, [
      el("span", { className: "kpi-label", text: "Recent Interview Score" }),
      el("div", { className: "summary-card-meta" }, [
        el("span", { className: "kpi-value", text: `${recentInterviewScore.score}/100` }),
        el("span", { className: "badge badge-low", text: recentInterviewScore.role })
      ]),
      el("p", { className: "text-xs text-muted", text: recentInterviewScore.summary }),
      el("a", { href: "interview-preparation.html", className: "text-xs", text: "Practice mock interview →" })
    ])
  ]);
  root.appendChild(summaryGrid);

  // Quick Next Actions + Deadlines
  const quickRow = el("section", { className: "grid grid-2" }, [
    el("div", { className: "card" }, [
      el("div", { className: "card-header" }, [
        el("div", {}, [
          el("h2", { className: "card-title", text: "Recommended Next Actions" }),
          el("p", { className: "card-subtitle", text: "Small, constructive steps for this week" })
        ])
      ]),
      el(
        "ul",
        { className: "action-list" },
        data.nextActions.map((act) =>
          el("li", { className: "action-item" }, [
            el("div", {}, [
              el("div", { className: "text-sm", style: "font-weight:600;", text: act.title }),
              el("div", { className: "text-xs text-muted", text: act.impact })
            ]),
            el("a", { href: act.href, className: "btn btn-secondary btn-sm" }, "Open")
          ])
        )
      )
    ]),
    el("div", { className: "card" }, [
      el("div", { className: "card-header" }, [
        el("div", {}, [
          el("h2", { className: "card-title", text: "Upcoming Deadlines & Streak" }),
          el("p", { className: "card-subtitle", text: `${data.learningProgress.streakWeeks}-week learning streak active` })
        ]),
        el("span", { className: "badge badge-low", text: `${data.learningProgress.overallPct}% Roadmap` })
      ]),
      el("div", { className: "progress-track mb-4" }, [
        el("div", { className: "progress-fill", style: `width:${data.learningProgress.overallPct}%` })
      ]),
      el(
        "ul",
        { className: "action-list" },
        data.deadlines.map((d) =>
          el("li", { className: "action-item" }, [
            el("div", {}, [
              el("div", { className: "text-sm", style: "font-weight:600;", text: d.title }),
              el("div", { className: "text-xs text-muted", text: d.course })
            ]),
            el("span", { className: "badge badge-neutral", text: d.dueDate })
          ])
        )
      )
    ])
  ]);
  root.appendChild(quickRow);

  // Progressive Disclosure: Detailed Academic Overview & Career Matches
  const academicDetails = el("div", { className: "grid grid-2-1" }, [
    el("div", {}, [
      el("div", { className: "chart-box compact" }, [el("canvas", { id: "dash-overview-chart" })])
    ]),
    el("div", {}, [
      el("h3", { className: "text-sm", text: "Academic Strengths" }),
      el(
        "ul",
        { className: "text-sm", style: "margin-bottom:1rem;" },
        data.academicOverview.strengths.map((s) => el("li", { text: s }))
      ),
      el("h3", { className: "text-sm", text: "Focus Areas" }),
      el(
        "ul",
        { className: "text-sm" },
        data.academicOverview.focusAreas.map((f) => el("li", { text: f }))
      )
    ])
  ]);
  root.appendChild(
    createDisclosureSection(
      "Detailed Academic Performance Overview",
      "Expand to view semester marks vs. attendance trends and subject strengths",
      academicDetails,
      false
    )
  );

  const careerDetails = el(
    "div",
    { className: "grid grid-3" },
    data.careerSnapshot.map((c) =>
      el("div", { className: "card" }, [
        el("div", { style: "display:flex;justify-content:space-between;align-items:center;" }, [
          el("strong", { className: "text-sm", text: c.role }),
          el("span", { className: "badge badge-info", text: `${c.matchPct}% Match` })
        ]),
        el("p", { className: "text-xs text-muted mt-2", text: `${c.gapCount} suggested skills to strengthen` })
      ])
    )
  );
  root.appendChild(
    createDisclosureSection(
      "Career Recommendations Snapshot",
      "Expand to preview top career matches and stretch opportunities",
      careerDetails,
      false
    )
  );
}

async function load() {
  if (!ctx || !ctx.authorized) return;
  renderSkeleton(root, 4);
  try {
    const res = await apiRequest("/api/dashboard/student");
    renderDashboard(res.data);
    onThemeRedraw(() => {
      if (lastDashboardData) drawOverviewChart(lastDashboardData.academicOverview);
    });
  } catch (err) {
    renderErrorState(root, { message: err.message, onRetry: load });
  }
}

load();
