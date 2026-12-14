/**
 * EduPath AI — Explainable Student Performance Prediction & What-If Simulator
 */
import { CONFIG } from "../config.js";
import { apiRequest } from "../api.js";
import { initProtectedPage } from "../router.js";
import { getChartPalette, onThemeRedraw, renderChart } from "../charts.js";
import { clearNode, el, icon, renderErrorState, renderSkeleton, riskBadge } from "../utils.js";

const ctx = initProtectedPage({
  pageTitle: "Performance Prediction & Simulator",
  allowedRoles: ["student", "faculty", "admin"]
});
const root = document.getElementById("performance-root");

let perfEnvelope = null;
let simulatedScore = null;
let simulatedCategory = null;
let simTimer = null;

function drawRiskGauge(score, category) {
  const p = getChartPalette();
  const norm = String(category || "").toLowerCase();
  const activeColor = norm.includes("high") ? p.c4 : norm.includes("moderate") ? p.c3 : p.c2;

  renderChart(
    "perf-risk-gauge",
    {
      type: "doughnut",
      data: {
        labels: ["Estimated Risk", "Remaining Buffer"],
        datasets: [
          {
            data: [score, Math.max(0, 100 - score)],
            backgroundColor: [activeColor, p.grid],
            borderWidth: 0
          }
        ]
      },
      options: {
        rotation: -90,
        circumference: 180,
        cutout: "74%",
        plugins: { legend: { display: false } }
      }
    },
    `Risk gauge showing ${score} out of 100 (${category} tier).`
  );
}

function drawTrends(data) {
  const p = getChartPalette();
  renderChart(
    "perf-attendance-marks-chart",
    {
      type: "line",
      data: {
        labels: data.marksTrend.labels,
        datasets: [
          { label: "Your Marks (%)", data: data.marksTrend.studentValues, borderColor: p.c1, backgroundColor: p.c1, tension: 0.3 },
          { label: "Cohort Average (%)", data: data.marksTrend.classAvgValues, borderColor: p.c3, backgroundColor: p.c3, borderDash: [5, 4], tension: 0.3 }
        ]
      },
      options: { scales: { y: { min: 40, max: 100 } } }
    },
    "Line chart comparing your marks trend against cohort average."
  );

  renderChart(
    "perf-attendance-trend-chart",
    {
      type: "line",
      data: {
        labels: data.attendanceTrend.labels,
        datasets: [
          { label: "Weekly Attendance (%)", data: data.attendanceTrend.values, borderColor: p.c2, backgroundColor: p.c2, tension: 0.3 }
        ]
      },
      options: { scales: { y: { min: 50, max: 100 } } }
    },
    "Line chart of weekly attendance percentage."
  );

  renderChart(
    "perf-weekly-chart",
    {
      type: "bar",
      data: {
        labels: data.weeklyPerformance.labels,
        datasets: [
          { label: "Study Hours", data: data.weeklyPerformance.studyHours, backgroundColor: p.c1, borderRadius: 6 }
        ]
      }
    },
    "Bar chart showing daily study hours across the week."
  );
}

function renderPerformancePage() {
  const data = perfEnvelope.data;
  const confidence = perfEnvelope.confidence;
  const isLowConfidence = typeof confidence === "number" && confidence < CONFIG.LOW_CONFIDENCE_THRESHOLD;

  clearNode(root);

  root.appendChild(
    el("div", { className: "page-header" }, [
      el("div", {}, [
        el("h1", { text: "Academic Performance & Risk Insights" }),
        el("p", { className: "page-subtitle", text: "Transparent, advisory factors explaining your current academic standing." })
      ]),
      el("div", { style: "display:flex;gap:0.5rem;align-items:center;" }, [
        typeof confidence === "number"
          ? el("span", {
              className: `badge ${isLowConfidence ? "badge-moderate" : "badge-info"}`,
              text: isLowConfidence
                ? `Low Confidence (${Math.round(confidence * 100)}%) — Verify with Advisor`
                : `Model Confidence: ${Math.round(confidence * 100)}%`
            })
          : null
      ])
    ])
  );

  // Supportive Advisory Callout
  root.appendChild(
    el("div", { className: "callout callout-info mb-4" }, [
      icon("info", 18),
      el("div", {}, [
        el("strong", { text: "Advisory Guidance Only: " }),
        el("span", { text: data.advisoryNote })
      ])
    ])
  );

  const activeScore = simulatedScore ?? data.riskScore;
  const activeCat = simulatedCategory ?? data.riskCategory;

  // Gauge + Strengths + What-If Simulator
  const simResultBox = el("div", { id: "sim-result-box", className: "callout callout-success mt-4" }, [
    icon("info", 18),
    el("span", { id: "sim-result-text", text: "Adjust the sliders above to preview how study and attendance habits affect estimated risk." })
  ]);

  const attSlider = el("input", {
    id: "sim-att",
    type: "range",
    className: "range-input",
    min: 40,
    max: 100,
    value: data.simulatorDefaults.attendancePct
  });
  const hrsSlider = el("input", {
    id: "sim-hrs",
    type: "range",
    className: "range-input",
    min: 2,
    max: 35,
    value: data.simulatorDefaults.studyHoursPerWeek
  });
  const assignSlider = el("input", {
    id: "sim-assign",
    type: "range",
    className: "range-input",
    min: 30,
    max: 100,
    value: data.simulatorDefaults.assignmentCompletionPct
  });

  const attVal = el("span", { text: `${attSlider.value}%` });
  const hrsVal = el("span", { text: `${hrsSlider.value} hrs/wk` });
  const assignVal = el("span", { text: `${assignSlider.value}%` });
  const gaugeScoreText = el("div", { className: "kpi-value", text: `${activeScore}/100` });
  const gaugeBadgeWrap = el("div", {}, riskBadge(activeCat));

  const runSimulation = () => {
    attVal.textContent = `${attSlider.value}%`;
    hrsVal.textContent = `${hrsSlider.value} hrs/wk`;
    assignVal.textContent = `${assignSlider.value}%`;

    clearTimeout(simTimer);
    simTimer = setTimeout(async () => {
      try {
        const res = await apiRequest("/api/performance/simulate", {
          method: "POST",
          body: JSON.stringify({
            attendancePct: Number(attSlider.value),
            studyHoursPerWeek: Number(hrsSlider.value),
            assignmentCompletionPct: Number(assignSlider.value)
          })
        });
        simulatedScore = res.data.simulatedRiskScore;
        simulatedCategory = res.data.simulatedCategory;
        gaugeScoreText.textContent = `${simulatedScore}/100`;
        clearNode(gaugeBadgeWrap);
        gaugeBadgeWrap.appendChild(riskBadge(simulatedCategory));
        drawRiskGauge(simulatedScore, simulatedCategory);
        document.getElementById("sim-result-text").textContent = res.data.explanation;
      } catch (err) {
        document.getElementById("sim-result-text").textContent = err.message || "Simulation unavailable right now.";
      }
    }, 180);
  };

  [attSlider, hrsSlider, assignSlider].forEach((s) => s.addEventListener("input", runSimulation));

  root.appendChild(
    el("section", { className: "grid grid-3 mb-4" }, [
      el("div", { className: "card", style: "text-align:center;" }, [
        el("h2", { className: "card-title", text: "Estimated Academic Risk" }),
        el("p", { className: "card-subtitle", text: "Lower score indicates stronger momentum" }),
        el("div", { className: "gauge-wrap mt-2" }, [
          el("canvas", { id: "perf-risk-gauge" }),
          el("div", { className: "gauge-center" }, [gaugeScoreText])
        ]),
        el("div", { className: "mt-2" }, gaugeBadgeWrap)
      ]),
      el("div", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "What-If Habit Simulator" }),
        el("div", { className: "slider-group" }, [
          el("div", { className: "slider-header" }, [el("label", { for: "sim-att", text: "Attendance Percentage" }), attVal]),
          attSlider
        ]),
        el("div", { className: "slider-group" }, [
          el("div", { className: "slider-header" }, [el("label", { for: "sim-hrs", text: "Weekly Study Hours" }), hrsVal]),
          hrsSlider
        ]),
        el("div", { className: "slider-group" }, [
          el("div", { className: "slider-header" }, [el("label", { for: "sim-assign", text: "Assignment Completion" }), assignVal]),
          assignSlider
        ]),
        simResultBox
      ]),
      el("div", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Academic Strengths" }),
        el(
          "ul",
          { className: "action-list" },
          data.strengths.map((s) =>
            el("li", { className: "action-item" }, [icon("check", 16), el("span", { className: "text-sm", text: s })])
          )
        )
      ])
    ])
  );

  // Top Contributing Factors (Plain-Language + 1 Actionable Recommendation Each)
  root.appendChild(
    el("section", { className: "card mb-4" }, [
      el("div", { className: "card-header" }, [
        el("div", {}, [
          el("h2", { className: "card-title", text: "Top Contributing Factors & Next Steps" }),
          el("p", { className: "card-subtitle", text: "Every factor pairs a plain-language reason with one constructive action" })
        ])
      ]),
      el(
        "div",
        { className: "factor-list" },
        data.factors.map((f) =>
          el("article", { className: "factor-card" }, [
            el("div", { style: "display:flex;justify-content:space-between;flex-wrap:wrap;gap:0.5rem;margin-bottom:0.35rem;" }, [
              el("strong", { text: f.name }),
              el("span", { className: "badge badge-neutral", text: f.impact })
            ]),
            el("p", { className: "text-sm", text: f.plainExplanation }),
            el("div", { className: "text-sm", style: "color:var(--color-secondary);font-weight:600;" }, `Recommended Action: ${f.recommendation}`)
          ])
        )
      )
    ])
  );

  // Charts Grid
  root.appendChild(
    el("section", { className: "grid grid-3" }, [
      el("div", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Marks Trend vs. Cohort" }),
        el("div", { className: "chart-box" }, [el("canvas", { id: "perf-attendance-marks-chart" })])
      ]),
      el("div", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Attendance Trend" }),
        el("div", { className: "chart-box" }, [el("canvas", { id: "perf-attendance-trend-chart" })])
      ]),
      el("div", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Weekly Study Distribution" }),
        el("div", { className: "chart-box" }, [el("canvas", { id: "perf-weekly-chart" })])
      ])
    ])
  );

  drawRiskGauge(activeScore, activeCat);
  drawTrends(data);
}

async function load() {
  if (!ctx || !ctx.authorized) return;
  renderSkeleton(root, 3);
  try {
    perfEnvelope = await apiRequest("/api/performance/prediction");
    renderPerformancePage();
    onThemeRedraw(() => {
      if (perfEnvelope) {
        drawRiskGauge(simulatedScore ?? perfEnvelope.data.riskScore, simulatedCategory ?? perfEnvelope.data.riskCategory);
        drawTrends(perfEnvelope.data);
      }
    });
  } catch (err) {
    renderErrorState(root, { message: err.message, onRetry: load });
  }
}

load();
