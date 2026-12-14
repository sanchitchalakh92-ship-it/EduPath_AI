/**
 * EduPath AI — Career Recommendation Engine & Readiness Analytics
 */
import { apiRequest } from "../api.js";
import { initProtectedPage } from "../router.js";
import { getChartPalette, onThemeRedraw, renderChart } from "../charts.js";
import { clearNode, el, icon, renderErrorState, renderSkeleton } from "../utils.js";

const ctx = initProtectedPage({ pageTitle: "Career Recommendation Engine", allowedRoles: ["student"] });
const root = document.getElementById("career-root");

let careerData = null;

function drawCareerCharts(data) {
  const p = getChartPalette();

  renderChart(
    "career-readiness-trend",
    {
      type: "line",
      data: {
        labels: data.readinessTrend.labels,
        datasets: [
          {
            label: "Career Readiness Score",
            data: data.readinessTrend.scores,
            borderColor: p.c1,
            backgroundColor: p.c1,
            tension: 0.3
          }
        ]
      },
      options: { scales: { y: { min: 40, max: 100 } } }
    },
    "Line chart of career readiness score progression over time."
  );

  renderChart(
    "career-skill-gap-chart",
    {
      type: "bar",
      data: {
        labels: data.skillGapMatrix.labels,
        datasets: [
          { label: "Current Level", data: data.skillGapMatrix.current, backgroundColor: p.c2, borderRadius: 4 },
          { label: "Target Role Level", data: data.skillGapMatrix.target, backgroundColor: p.c1, borderRadius: 4 }
        ]
      },
      options: { scales: { y: { min: 0, max: 100 } } }
    },
    "Grouped bar chart comparing current skill levels against target role levels."
  );
}

function renderRoleCard(roleObj, isStretch = false) {
  return el("article", { className: `card career-role-card ${isStretch ? "stretch-card" : ""}` }, [
    el("div", { style: "display:flex;justify-content:space-between;align-items:flex-start;gap:0.5rem;" }, [
      el("div", {}, [
        isStretch ? el("span", { className: "badge badge-info mb-4", text: "Stretch Career Opportunity" }) : null,
        el("h3", { text: roleObj.role })
      ]),
      el("span", { className: `badge ${roleObj.matchPct >= 75 ? "badge-low" : "badge-moderate"}`, text: `${roleObj.matchPct}% Match` })
    ]),
    el("div", { className: "progress-track" }, [
      el("div", { className: "progress-fill", style: `width:${roleObj.matchPct}%` })
    ]),
    el("div", {}, [
      el("strong", { className: "text-xs", text: "Why this role?" }),
      el("p", { className: "text-sm", text: roleObj.whyThisRole })
    ]),
    el("div", {}, [
      el("div", { className: "text-xs text-muted", text: "Existing Skills" }),
      el(
        "div",
        { className: "chip-list mt-2" },
        roleObj.existingSkills.map((s) => el("span", { className: "badge badge-low" }, [icon("check", 12), s]))
      )
    ]),
    el("div", {}, [
      el("div", { className: "text-xs text-muted", text: "Suggested Skills to Learn" }),
      el(
        "div",
        { className: "chip-list mt-2" },
        roleObj.suggestedToLearn.map((s) => el("span", { className: "badge badge-moderate" }, [icon("info", 12), s]))
      )
    ]),
    el("div", { className: "text-xs text-muted" }, `Required: ${roleObj.requiredSkills.join(" • ")}`)
  ]);
}

function renderCareerPage(data) {
  clearNode(root);
  const rb = data.readinessBreakdown;

  root.appendChild(
    el("div", { className: "page-header" }, [
      el("div", {}, [
        el("h1", { text: "Career Recommendation Engine" }),
        el("p", { className: "page-subtitle", text: "Role matches combining academic performance, skills, resume quality, and interview readiness." })
      ]),
      el("a", { href: "learning-path.html", className: "btn btn-primary" }, "Build Learning Roadmap")
    ])
  );

  // Readiness Score & 4-Pillar Breakdown
  root.appendChild(
    el("section", { className: "card mb-4" }, [
      el("div", { className: "card-header" }, [
        el("div", {}, [
          el("h2", { className: "card-title", text: "Overall Career Readiness Score" }),
          el("p", { className: "card-subtitle", text: "Composite readiness across four growth pillars" })
        ]),
        el("span", { className: "kpi-value", text: `${data.readinessScore}/100` })
      ]),
      el("div", { className: "readiness-breakdown" }, [
        el("div", { className: "readiness-pillar" }, [el("div", { className: "text-xs text-muted", text: "Academic Performance" }), el("strong", { className: "text-lg", text: `${rb.academicPerformance}%` })]),
        el("div", { className: "readiness-pillar" }, [el("div", { className: "text-xs text-muted", text: "Technical & Soft Skills" }), el("strong", { className: "text-lg", text: `${rb.technicalAndSoftSkills}%` })]),
        el("div", { className: "readiness-pillar" }, [el("div", { className: "text-xs text-muted", text: "Resume Quality" }), el("strong", { className: "text-lg", text: `${rb.resumeQuality}%` })]),
        el("div", { className: "readiness-pillar" }, [el("div", { className: "text-xs text-muted", text: "Interview Performance" }), el("strong", { className: "text-lg", text: `${rb.interviewPerformance}%` })])
      ])
    ])
  );

  // Charts Row
  root.appendChild(
    el("section", { className: "grid grid-2 mb-4" }, [
      el("div", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Career Readiness Trend" }),
        el("div", { className: "chart-box" }, [el("canvas", { id: "career-readiness-trend" })])
      ]),
      el("div", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Skill Gap Comparison" }),
        el("div", { className: "chart-box" }, [el("canvas", { id: "career-skill-gap-chart" })])
      ])
    ])
  );

  // Recommended Roles + Stretch Role
  root.appendChild(el("h2", { className: "mb-4", text: "Recommended Career Paths" }));
  root.appendChild(
    el("section", { className: "grid grid-3" }, [
      ...data.recommendations.map((r) => renderRoleCard(r, false)),
      renderRoleCard(data.stretchRecommendation, true)
    ])
  );

  drawCareerCharts(data);
}

async function load() {
  if (!ctx || !ctx.authorized) return;
  renderSkeleton(root, 3);
  try {
    const res = await apiRequest("/api/career/recommendations");
    careerData = res.data;
    renderCareerPage(careerData);
    onThemeRedraw(() => {
      if (careerData) drawCareerCharts(careerData);
    });
  } catch (err) {
    renderErrorState(root, { message: err.message, onRetry: load });
  }
}

load();
