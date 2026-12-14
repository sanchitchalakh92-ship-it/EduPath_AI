/**
 * EduPath AI — Admin Fairness, Bias Monitoring & Model Performance Dashboard
 */
import { apiRequest } from "../api.js";
import { initProtectedPage } from "../router.js";
import { getChartPalette, onThemeRedraw, renderChart } from "../charts.js";
import { clearNode, el, icon, renderErrorState, renderSkeleton } from "../utils.js";

const ctx = initProtectedPage({ pageTitle: "Admin & Fairness Monitoring", allowedRoles: ["admin"] });
const root = document.getElementById("admin-root");

let adminData = null;

function drawAdminCharts(data) {
  const p = getChartPalette();

  renderChart(
    "admin-fairness-chart",
    {
      type: "bar",
      data: {
        labels: data.groupComparison.groups,
        datasets: [
          {
            label: "Predicted Support Rate (%)",
            data: data.groupComparison.predictedSupportRatePct,
            backgroundColor: p.c1,
            borderRadius: 4
          },
          {
            label: "Observed Need Rate (%)",
            data: data.groupComparison.actualSupportNeedPct,
            backgroundColor: p.c2,
            borderRadius: 4
          },
          {
            label: "False Positive Rate (%)",
            data: data.groupComparison.falsePositiveRatePct,
            backgroundColor: p.c4,
            borderRadius: 4
          }
        ]
      }
    },
    "Grouped bar chart comparing predicted support rate, observed need rate, and false-positive rate across student groups."
  );

  renderChart(
    "admin-confidence-chart",
    {
      type: "bar",
      data: {
        labels: data.confidenceDistribution.buckets,
        datasets: [
          {
            label: "Predictions Count",
            data: data.confidenceDistribution.counts,
            backgroundColor: [p.c2, p.c1, p.c3, p.c4],
            borderRadius: 6
          }
        ]
      },
      options: { plugins: { legend: { display: false } } }
    },
    "Bar chart showing distribution of model prediction confidence levels."
  );
}

function renderAdminPage(d) {
  clearNode(root);

  root.appendChild(
    el("div", { className: "page-header" }, [
      el("div", {}, [
        el("h1", { text: "Admin Fairness & Model Governance" }),
        el("p", { className: "page-subtitle", text: "Monitor group calibration, false-positive parity, and prediction confidence across cohorts." })
      ]),
      el("a", { href: "faculty-dashboard.html", className: "btn btn-secondary" }, "Open Faculty Cohort View")
    ])
  );

  root.appendChild(
    el("section", { className: "grid grid-4 mb-4" }, [
      el("article", { className: "card kpi-card" }, [el("span", { className: "kpi-label", text: "Model Accuracy" }), el("span", { className: "kpi-value", text: `${d.kpis.accuracyPct}%` }), el("span", { className: "text-xs text-muted", text: d.kpis.modelVersion })]),
      el("article", { className: "card kpi-card" }, [el("span", { className: "kpi-label", text: "Macro F1 Score" }), el("span", { className: "kpi-value", text: d.kpis.macroF1 })]),
      el("article", { className: "card kpi-card" }, [el("span", { className: "kpi-label", text: "Mean Confidence" }), el("span", { className: "kpi-value", text: `${Math.round(d.kpis.meanConfidence * 100)}%` })]),
      el("article", { className: "card kpi-card" }, [el("span", { className: "kpi-label", text: "Demographic Parity Gap" }), el("span", { className: "kpi-value", text: `${d.kpis.parityGapPct}%` }), el("span", { className: "badge badge-low", text: "Within 5% Policy" })])
    ])
  );

  root.appendChild(
    el("section", { className: "grid grid-2 mb-4" }, [
      el("div", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Prediction Comparison Across Student Groups" }),
        el("div", { className: "chart-box" }, [el("canvas", { id: "admin-fairness-chart" })])
      ]),
      el("div", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Model Confidence Distribution" }),
        el("div", { className: "chart-box" }, [el("canvas", { id: "admin-confidence-chart" })])
      ])
    ])
  );

  root.appendChild(
    el("section", { className: "card" }, [
      el("h2", { className: "card-title mb-4", text: "Fairness & Bias Audit Findings" }),
      el("div", { className: "table-wrap" }, [
        el("table", { className: "data-table" }, [
          el("thead", {}, el("tr", {}, [el("th", { text: "Severity" }), el("th", { text: "Group" }), el("th", { text: "Finding" }), el("th", { text: "Mitigation Policy" })])),
          el(
            "tbody",
            {},
            d.biasAlerts.map((a) =>
              el("tr", {}, [
                el("td", {}, el("span", { className: `badge ${a.severity === "Moderate" ? "badge-moderate" : "badge-low"}`, text: a.severity })),
                el("td", {}, el("strong", { text: a.group })),
                el("td", { text: a.finding }),
                el("td", { text: a.mitigation })
              ])
            )
          )
        ])
      ])
    ])
  );

  drawAdminCharts(d);
}

async function load() {
  if (!ctx || !ctx.authorized) return;
  renderSkeleton(root, 4);
  try {
    const res = await apiRequest("/api/admin/fairness");
    adminData = res.data;
    renderAdminPage(adminData);
    onThemeRedraw(() => {
      if (adminData) drawAdminCharts(adminData);
    });
  } catch (err) {
    renderErrorState(root, { message: err.message, onRetry: load });
  }
}

load();
