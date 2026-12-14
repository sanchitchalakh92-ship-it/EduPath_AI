/**
 * EduPath AI — Smart Student Management (Profile, Attendance, Marks, Inline Editing & Audit Trail)
 */
import { apiRequest } from "../api.js";
import { initProtectedPage } from "../router.js";
import { validateRange, validateRequired, isValidEmail } from "../validators.js";
import {
  clearNode,
  el,
  formatDateTime,
  icon,
  renderEmptyState,
  renderErrorState,
  renderSkeleton,
  showConfirmDialog,
  showToast
} from "../utils.js";

const ctx = initProtectedPage({
  pageTitle: "Smart Student Management",
  allowedRoles: ["student", "faculty", "admin"]
});
const root = document.getElementById("student-mgmt-root");

let state = null;
let isEditing = false;
let isDirty = false;
let searchTerm = "";
let courseFilter = "";

window.addEventListener("beforeunload", (e) => {
  if (isDirty) {
    e.preventDefault();
    e.returnValue = "";
  }
});

function renderProfileCard() {
  const p = state.profile;
  const card = el("section", { className: "card mb-4" });

  const header = el("div", { className: "card-header" }, [
    el("div", {}, [
      el("h2", { className: "card-title", text: "Student Academic Profile" }),
      el("p", { className: "card-subtitle", text: `${p.id} • Advisor: ${p.advisor}` })
    ]),
    !isEditing
      ? el(
          "button",
          {
            type: "button",
            className: "btn btn-secondary btn-sm",
            onClick: () => {
              isEditing = true;
              renderPage();
            }
          },
          "Edit Information"
        )
      : null
  ]);
  card.appendChild(header);

  if (!isEditing) {
    const infoGrid = el("div", { className: "grid grid-3" }, [
      el("div", {}, [el("div", { className: "text-xs text-muted", text: "Full Name" }), el("strong", { text: p.name })]),
      el("div", {}, [el("div", { className: "text-xs text-muted", text: "Email" }), el("strong", { text: p.email })]),
      el("div", {}, [el("div", { className: "text-xs text-muted", text: "Phone" }), el("strong", { text: p.phone })]),
      el("div", {}, [el("div", { className: "text-xs text-muted", text: "Department" }), el("strong", { text: p.department })]),
      el("div", {}, [el("div", { className: "text-xs text-muted", text: "Semester / CGPA" }), el("strong", { text: `Sem ${p.semester} • ${p.cgpa} CGPA` })]),
      el("div", {}, [el("div", { className: "text-xs text-muted", text: "Career Goal" }), el("strong", { text: p.careerGoal })])
    ]);
    card.appendChild(infoGrid);
    return card;
  }

  // Inline Editing Form with validation & unsaved-changes tracking
  const nameIn = el("input", { className: "form-control", id: "edit-name", value: p.name, required: true });
  const emailIn = el("input", { className: "form-control", id: "edit-email", type: "email", value: p.email, required: true });
  const phoneIn = el("input", { className: "form-control", id: "edit-phone", value: p.phone, required: true });
  const hoursIn = el("input", { className: "form-control", id: "edit-hours", type: "number", min: 1, max: 60, value: p.studyHoursPerWeek });
  const goalIn = el("input", { className: "form-control", id: "edit-goal", value: p.careerGoal, required: true });
  const errBox = el("div", { className: "form-error", role: "alert" });

  [nameIn, emailIn, phoneIn, hoursIn, goalIn].forEach((input) => {
    input.addEventListener("input", () => {
      isDirty = true;
    });
  });

  const form = el("form", { novalidate: true }, [
    el("div", { className: "grid grid-2" }, [
      el("div", { className: "form-group" }, [el("label", { className: "form-label", for: "edit-name", text: "Full Name" }), nameIn]),
      el("div", { className: "form-group" }, [el("label", { className: "form-label", for: "edit-email", text: "Email" }), emailIn]),
      el("div", { className: "form-group" }, [el("label", { className: "form-label", for: "edit-phone", text: "Phone" }), phoneIn]),
      el("div", { className: "form-group" }, [el("label", { className: "form-label", for: "edit-hours", text: "Weekly Study Hours" }), hoursIn])
    ]),
    el("div", { className: "form-group" }, [el("label", { className: "form-label", for: "edit-goal", text: "Career Goal" }), goalIn]),
    errBox,
    el("div", { style: "display:flex;gap:0.75rem;margin-top:0.75rem;" }, [
      el("button", { type: "submit", className: "btn btn-primary" }, [icon("check", 16), "Save Changes"]),
      el(
        "button",
        {
          type: "button",
          className: "btn btn-secondary",
          onClick: async () => {
            if (isDirty) {
              const discard = await showConfirmDialog({
                title: "Discard unsaved changes?",
                message: "You have edited profile fields that have not been saved yet.",
                confirmLabel: "Discard Changes",
                cancelLabel: "Keep Editing",
                danger: true
              });
              if (!discard) return;
            }
            isEditing = false;
            isDirty = false;
            renderPage();
          }
        },
        "Cancel"
      )
    ])
  ]);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const errs = [
      validateRequired(nameIn.value, "Full Name"),
      isValidEmail(emailIn.value) ? "" : "Valid email is required.",
      validateRequired(phoneIn.value, "Phone"),
      validateRange(hoursIn.value, 1, 60, "Weekly Study Hours"),
      validateRequired(goalIn.value, "Career Goal")
    ].filter(Boolean);

    if (errs.length > 0) {
      errBox.textContent = errs[0];
      return;
    }

    try {
      const res = await apiRequest("/api/students/profile", {
        method: "PUT",
        body: JSON.stringify({
          profile: {
            name: nameIn.value.trim(),
            email: emailIn.value.trim(),
            phone: phoneIn.value.trim(),
            studyHoursPerWeek: Number(hoursIn.value),
            careerGoal: goalIn.value.trim()
          },
          auditField: "Student Profile",
          auditSummary: `Updated contact info & career goal (${goalIn.value.trim()})`
        })
      });
      state = res.data;
      isEditing = false;
      isDirty = false;
      showToast("Student profile saved successfully.", "success");
      renderPage();
    } catch (err) {
      errBox.textContent = err.message || "Failed to save changes.";
    }
  });

  card.appendChild(form);
  return card;
}

function renderPage() {
  clearNode(root);

  root.appendChild(
    el("div", { className: "page-header" }, [
      el("div", {}, [
        el("h1", { text: "Smart Student Management" }),
        el("p", { className: "page-subtitle", text: "Manage profile records, course attendance, internal marks, and audit history." })
      ])
    ])
  );

  root.appendChild(renderProfileCard());

  // Search & Filter Bar
  const courses = [...new Set(state.enrollments.map((c) => c.courseCode))];
  const searchInput = el("input", {
    type: "search",
    className: "form-control",
    placeholder: "Search by course code or title...",
    value: searchTerm,
    "aria-label": "Search courses and records"
  });
  const courseSelect = el(
    "select",
    { className: "form-control", "aria-label": "Filter by course" },
    [
      el("option", { value: "", text: "All Enrolled Courses" }),
      ...courses.map((c) => el("option", { value: c, text: c, selected: courseFilter === c }))
    ]
  );

  searchInput.addEventListener("input", () => {
    searchTerm = searchInput.value;
    renderFilteredTables();
  });
  courseSelect.addEventListener("change", () => {
    courseFilter = courseSelect.value;
    renderFilteredTables();
  });

  root.appendChild(
    el("section", { className: "card mb-4" }, [
      el("div", { className: "grid grid-2" }, [
        el("div", { className: "form-group", style: "margin-bottom:0;" }, [
          el("label", { className: "form-label", text: "Search Courses & Records" }),
          searchInput
        ]),
        el("div", { className: "form-group", style: "margin-bottom:0;" }, [
          el("label", { className: "form-label", text: "Course Filter" }),
          courseSelect
        ])
      ])
    ])
  );

  const tablesMount = el("div", { id: "filtered-tables-mount" });
  root.appendChild(tablesMount);

  const renderFilteredTables = () => {
    clearNode(tablesMount);
    const match = (row) => {
      const q = searchTerm.trim().toLowerCase();
      const okCourse = !courseFilter || row.courseCode === courseFilter;
      const okSearch =
        !q ||
        row.courseCode.toLowerCase().includes(q) ||
        (row.courseName || row.title || "").toLowerCase().includes(q);
      return okCourse && okSearch;
    };

    const attRows = state.attendance.filter(match);
    const marksRows = state.marks.filter(match);
    const enrollRows = state.enrollments.filter(match);

    if (attRows.length === 0 && marksRows.length === 0 && enrollRows.length === 0) {
      renderEmptyState(tablesMount, {
        title: "No matching course records",
        message: "Try clearing the search query or selecting All Enrolled Courses.",
        actionLabel: "Reset Filters",
        onAction: () => {
          searchTerm = "";
          courseFilter = "";
          renderPage();
        }
      });
      return;
    }

    // Attendance & Internal Marks Grid
    const grid = el("div", { className: "grid grid-2 mb-4" }, [
      el("section", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Attendance Records" }),
        el("div", { className: "table-wrap" }, [
          el("table", { className: "data-table" }, [
            el("thead", {}, el("tr", {}, [el("th", { text: "Course" }), el("th", { text: "Attended" }), el("th", { text: "Rate" })])),
            el(
              "tbody",
              {},
              attRows.map((a) =>
                el("tr", {}, [
                  el("td", {}, `${a.courseCode} — ${a.courseName}`),
                  el("td", {}, `${a.attended}/${a.total}`),
                  el("td", {}, el("span", { className: `badge ${a.percentage >= 80 ? "badge-low" : "badge-moderate"}`, text: `${a.percentage}%` }))
                ])
              )
            )
          ])
        ])
      ]),
      el("section", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Internal Examination Marks" }),
        el("div", { className: "table-wrap" }, [
          el("table", { className: "data-table" }, [
            el("thead", {}, el("tr", {}, [el("th", { text: "Course" }), el("th", { text: "Int 1 / 2" }), el("th", { text: "Total" })])),
            el(
              "tbody",
              {},
              marksRows.map((m) =>
                el("tr", {}, [
                  el("td", {}, m.courseCode),
                  el("td", {}, `${m.internal1} / ${m.internal2}`),
                  el("td", {}, el("strong", { text: `${m.obtained}/${m.maxTotal}` }))
                ])
              )
            )
          ])
        ])
      ])
    ]);
    tablesMount.appendChild(grid);

    // Course Enrollment & Performance History
    tablesMount.appendChild(
      el("div", { className: "grid grid-2 mb-4" }, [
        el("section", { className: "card" }, [
          el("h2", { className: "card-title mb-4", text: "Course Enrollment" }),
          el("div", { className: "table-wrap" }, [
            el("table", { className: "data-table" }, [
              el("thead", {}, el("tr", {}, [el("th", { text: "Code" }), el("th", { text: "Title" }), el("th", { text: "Credits" }), el("th", { text: "Status" })])),
              el(
                "tbody",
                {},
                enrollRows.map((e) =>
                  el("tr", {}, [
                    el("td", { text: e.courseCode }),
                    el("td", { text: e.title }),
                    el("td", { text: e.credits }),
                    el("td", {}, el("span", { className: "badge badge-low", text: e.status }))
                  ])
                )
              )
            ])
          ])
        ]),
        el("section", { className: "card" }, [
          el("h2", { className: "card-title mb-4", text: "Academic Performance History" }),
          el("div", { className: "table-wrap" }, [
            el("table", { className: "data-table" }, [
              el("thead", {}, el("tr", {}, [el("th", { text: "Term" }), el("th", { text: "SGPA" }), el("th", { text: "Attendance" })])),
              el(
                "tbody",
                {},
                state.performanceHistory.map((h) =>
                  el("tr", {}, [el("td", { text: h.term }), el("td", { text: h.sgpa }), el("td", { text: `${h.attendancePct}%` })])
                )
              )
            ])
          ])
        ])
      ])
    );
  };

  renderFilteredTables();

  // Audit Trail
  root.appendChild(
    el("section", { className: "card" }, [
      el("h2", { className: "card-title mb-4", text: "Change History & Audit Trail" }),
      el("div", { className: "table-wrap" }, [
        el("table", { className: "data-table" }, [
          el("thead", {}, el("tr", {}, [el("th", { text: "Timestamp" }), el("th", { text: "Actor" }), el("th", { text: "Field" }), el("th", { text: "Summary" })])),
          el(
            "tbody",
            {},
            state.auditTrail.map((entry) =>
              el("tr", {}, [
                el("td", { className: "text-xs", text: formatDateTime(entry.timestamp) }),
                el("td", { text: entry.actor }),
                el("td", { text: entry.field }),
                el("td", { text: entry.summary })
              ])
            )
          )
        ])
      ])
    ])
  );
}

async function load() {
  if (!ctx || !ctx.authorized) return;
  renderSkeleton(root, 3);
  try {
    const res = await apiRequest("/api/students/profile");
    state = res.data;
    renderPage();
  } catch (err) {
    renderErrorState(root, { message: err.message, onRetry: load });
  }
}

load();
