/**
 * EduPath AI — Faculty Dashboard (Risk Heatmap, Advising List, Search/Filter & CSV Export)
 */
import { apiRequest } from "../api.js";
import { initProtectedPage } from "../router.js";
import { getChartPalette, onThemeRedraw, renderChart } from "../charts.js";
import {
  clearNode,
  downloadCsv,
  el,
  icon,
  renderEmptyState,
  renderErrorState,
  renderSkeleton,
  riskBadge,
  showToast
} from "../utils.js";

const ctx = initProtectedPage({ pageTitle: "Faculty Overview", allowedRoles: ["faculty", "admin"] });
const root = document.getElementById("faculty-root");

let facultyData = null;
let filterCourse = "";
let filterRisk = "";
let filterSearch = "";

function drawFacultyChart(dist) {
  const p = getChartPalette();
  renderChart(
    "faculty-risk-dist-chart",
    {
      type: "bar",
      data: {
        labels: dist.labels,
        datasets: [
          {
            label: "Students",
            data: dist.counts,
            backgroundColor: [p.c2, p.c3, p.c4],
            borderRadius: 6
          }
        ]
      },
      options: { plugins: { legend: { display: false } } }
    },
    "Bar chart showing distribution of students across On Track, Needs Attention, and Support Recommended tiers."
  );
}

function openStudentOverviewModal(student) {
  const backdrop = el("div", {
    className: "modal-backdrop",
    role: "dialog",
    "aria-modal": "true",
    "aria-labelledby": "stu-modal-title"
  });
  const close = () => backdrop.remove();
  const dialog = el("div", { className: "modal-dialog" }, [
    el("h2", { id: "stu-modal-title", text: `${student.name} (${student.id})` }),
    el("p", { className: "text-sm text-muted", text: `Course: ${student.course}` }),
    el("div", { className: "mb-4" }, riskBadge(student.riskCategory, student.riskScore)),
    el("p", { className: "text-sm", text: `Attendance: ${student.attendancePct}% • Average Marks: ${student.avgMarksPct}%` }),
    el("div", { className: "callout callout-info" }, [
      icon("info", 16),
      el("div", {}, [el("strong", { text: "Recommended Advising Action: " }), el("span", { text: student.recommendedAction })])
    ]),
    el("div", { className: "modal-actions" }, [
      el("a", { href: "student-management.html", className: "btn btn-secondary" }, "Open Full Record"),
      el("button", { type: "button", className: "btn btn-primary", onClick: close }, "Close")
    ])
  ]);
  backdrop.appendChild(dialog);
  backdrop.addEventListener("click", (e) => {
    if (e.target === backdrop) close();
  });
  document.body.appendChild(backdrop);
}

function renderFacultyPage() {
  clearNode(root);
  const d = facultyData;

  root.appendChild(
    el("div", { className: "page-header" }, [
      el("div", {}, [
        el("h1", { text: "Faculty Academic Risk Dashboard" }),
        el("p", { className: "page-subtitle", text: "Class-wide academic risk heatmap, advising priorities, and CSV reporting." })
      ]),
      el(
        "button",
        {
          type: "button",
          className: "btn btn-primary",
          onClick: () => {
            const rows = d.students.map((s) => [
              s.id,
              s.name,
              s.course,
              `${s.attendancePct}%`,
              `${s.avgMarksPct}%`,
              s.riskScore,
              s.riskCategory,
              s.recommendedAction
            ]);
            downloadCsv(
              "edupath-faculty-student-risk.csv",
              ["ID", "Name", "Course", "Attendance", "Avg Marks", "Risk Score", "Category", "Recommended Action"],
              rows
            );
            showToast(`Exported ${rows.length} student records to CSV.`, "success");
          }
        },
        [icon("download", 16), "Export CSV"]
      )
    ])
  );

  // KPIs
  root.appendChild(
    el("section", { className: "grid grid-4 mb-4" }, [
      el("article", { className: "card kpi-card" }, [el("span", { className: "kpi-label", text: "Monitored Students" }), el("span", { className: "kpi-value", text: d.kpis.totalStudents })]),
      el("article", { className: "card kpi-card" }, [el("span", { className: "kpi-label", text: "On Track" }), el("span", { className: "kpi-value", text: d.kpis.onTrackCount })]),
      el("article", { className: "card kpi-card" }, [el("span", { className: "kpi-label", text: "Needs Attention" }), el("span", { className: "kpi-value", text: d.kpis.needsAttentionCount })]),
      el("article", { className: "card kpi-card" }, [el("span", { className: "kpi-label", text: "Support Recommended" }), el("span", { className: "kpi-value", text: d.kpis.supportRecommendedCount })])
    ])
  );

  // Heatmap + Distribution Chart
  root.appendChild(
    el("section", { className: "grid grid-2 mb-4" }, [
      el("div", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Class-Wide Risk Heatmap" }),
        el(
          "div",
          { className: "heatmap-grid" },
          d.heatmap.map((cell) => {
            const tierCls = `tier-${cell.tier.toLowerCase()}`;
            return el("div", { className: `heatmap-cell ${tierCls}` }, [
              el("strong", { className: "text-sm", text: cell.cohort }),
              el("div", {}, riskBadge(cell.tier, cell.avgRisk)),
              el("span", { className: "text-xs text-muted", text: `Avg Attendance: ${cell.attendance}%` })
            ]);
          })
        )
      ]),
      el("div", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Cohort Risk Distribution" }),
        el("div", { className: "chart-box" }, [el("canvas", { id: "faculty-risk-dist-chart" })])
      ])
    ])
  );

  // Search & Filter Controls
  const searchIn = el("input", {
    type: "search",
    className: "form-control",
    placeholder: "Search by student name or ID...",
    value: filterSearch,
    "aria-label": "Search students"
  });
  const courseSel = el(
    "select",
    { className: "form-control", "aria-label": "Filter by course" },
    ["", "CS301", "CS302", "CS304", "MA301"].map((c) =>
      el("option", { value: c, text: c || "All Courses", selected: filterCourse === c })
    )
  );
  const riskSel = el(
    "select",
    { className: "form-control", "aria-label": "Filter by risk tier" },
    [
      { val: "", label: "All Priority Tiers" },
      { val: "High", label: "Support Recommended (High)" },
      { val: "Moderate", label: "Needs Attention (Moderate)" },
      { val: "Low", label: "On Track (Low)" }
    ].map((opt) => el("option", { value: opt.val, text: opt.label, selected: filterRisk === opt.val }))
  );

  const applyFilters = async () => {
    filterSearch = searchIn.value;
    filterCourse = courseSel.value;
    filterRisk = riskSel.value;
    await fetchAndRenderTable();
  };

  searchIn.addEventListener("input", applyFilters);
  courseSel.addEventListener("change", applyFilters);
  riskSel.addEventListener("change", applyFilters);

  const tableMount = el("div", { id: "faculty-table-mount" });

  const renderTableRows = (list) => {
    facultyData.students = list;
    clearNode(tableMount);

    if (list.length === 0) {
      renderEmptyState(tableMount, {
        title: "No students match these filters",
        message: "Reset filters to view the full advising roster.",
        actionLabel: "Reset Filters",
        onAction: () => {
          filterSearch = "";
          filterCourse = "";
          filterRisk = "";
          load();
        }
      });
      return;
    }

    tableMount.appendChild(
      el("div", { className: "table-wrap" }, [
        el("table", { className: "data-table" }, [
          el("thead", {}, el("tr", {}, [
            el("th", { text: "Student" }),
            el("th", { text: "Course" }),
            el("th", { text: "Attendance" }),
            el("th", { text: "Avg Marks" }),
            el("th", { text: "Standing" }),
            el("th", { text: "Recommended Action" }),
            el("th", { text: "Details" })
          ])),
          el(
            "tbody",
            {},
            list.map((s) =>
              el("tr", {}, [
                el("td", {}, [el("strong", { text: s.name }), el("div", { className: "text-xs text-muted", text: s.id })]),
                el("td", { text: s.course }),
                el("td", { text: `${s.attendancePct}%` }),
                el("td", { text: `${s.avgMarksPct}%` }),
                el("td", {}, riskBadge(s.riskCategory, s.riskScore)),
                el("td", { className: "text-xs", text: s.recommendedAction }),
                el("td", {}, el("button", { type: "button", className: "btn btn-secondary btn-sm", onClick: () => openStudentOverviewModal(s) }, "Inspect"))
              ])
            )
          )
        ])
      ])
    );
  };

  const fetchAndRenderTable = async () => {
    const query = new URLSearchParams({
      course: filterCourse,
      risk: filterRisk,
      search: filterSearch
    }).toString();
    const res = await apiRequest(`/api/faculty/overview?${query}`);
    renderTableRows(res.data.students);
  };

  root.appendChild(
    el("section", { className: "card" }, [
      el("h2", { className: "card-title mb-4", text: "Student Advising Roster" }),
      el("div", { className: "grid grid-3 mb-4" }, [searchIn, courseSel, riskSel]),
      tableMount
    ])
  );

  drawFacultyChart(d.riskDistribution);
  renderTableRows(d.students);
}

async function load() {
  if (!ctx || !ctx.authorized) return;
  renderSkeleton(root, 4);
  try {
    const res = await apiRequest("/api/faculty/overview");
    facultyData = res.data;
    renderFacultyPage();
    onThemeRedraw(() => {
      if (facultyData) drawFacultyChart(facultyData.riskDistribution);
    });
  } catch (err) {
    renderErrorState(root, { message: err.message, onRetry: load });
  }
}

load();
