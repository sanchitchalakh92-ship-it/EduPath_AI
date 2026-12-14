/**
 * EduPath AI — AI Resume Analyzer Module
 */
import { apiRequest } from "../api.js";
import { initProtectedPage } from "../router.js";
import { validateResumeFile } from "../validators.js";
import { clearNode, el, icon, renderErrorState, renderSkeleton, showToast } from "../utils.js";

const ctx = initProtectedPage({ pageTitle: "AI Resume Analyzer", allowedRoles: ["student"] });
const root = document.getElementById("resume-root");

let analysisData = null;
let selectedFile = null;

function renderResults(container) {
  clearNode(container);
  const d = analysisData;

  container.appendChild(
    el("div", { className: "grid grid-2 mb-4" }, [
      el("section", { className: "card" }, [
        el("div", { className: "card-header" }, [
          el("div", {}, [
            el("h2", { className: "card-title", text: `Resume Quality Score (${d.targetRole})` }),
            el("p", { className: "card-subtitle", text: "Combined ATS compatibility and project clarity score" })
          ]),
          el("span", { className: `badge ${d.qualityScore >= 75 ? "badge-low" : "badge-moderate"}`, text: `${d.qualityScore}/100` })
        ]),
        el("div", { className: "progress-track mb-4" }, [
          el("div", { className: "progress-fill", style: `width:${d.qualityScore}%` })
        ]),
        el("h3", { className: "text-sm mb-4", text: "ATS Compatibility Sub-Scores" }),
        ...d.atsSubScores.map((sub) =>
          el("div", { className: "ats-subscore-row" }, [
            el("div", { style: "display:flex;justify-content:space-between;font-size:0.85rem;" }, [
              el("span", { text: sub.label }),
              el("strong", { text: `${sub.score}%` })
            ]),
            el("div", { className: "progress-track" }, [
              el("div", { className: "progress-fill", style: `width:${sub.score}%` })
            ])
          ])
        )
      ]),
      el("section", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Extracted Text Preview" }),
        el("pre", { className: "extracted-preview", text: d.extractedText }),
        el("h3", { className: "text-sm mt-4", text: "Claimed vs. Verified Skills" }),
        el(
          "div",
          { className: "action-list mt-2" },
          d.skillVerification.map((sv) =>
            el("div", { className: "action-item" }, [
              el("div", {}, [
                el("strong", { className: "text-sm", text: sv.skill }),
                el("div", { className: "text-xs text-muted", text: sv.evidence })
              ]),
              el("span", {
                className: `badge ${sv.status === "Verified" ? "badge-low" : "badge-moderate"}`,
                text: sv.status
              })
            ])
          )
        )
      ])
    ])
  );

  container.appendChild(
    el("div", { className: "grid grid-2" }, [
      el("section", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Skills Gap Breakdown" }),
        el("div", { className: "text-xs text-muted", text: "Matched Skills" }),
        el(
          "div",
          { className: "chip-list mt-2 mb-4" },
          d.matchedSkills.map((s) => el("span", { className: "badge badge-low" }, [icon("check", 12), s]))
        ),
        el("div", { className: "text-xs text-muted", text: "Missing / Recommended Skills" }),
        el(
          "div",
          { className: "chip-list mt-2" },
          d.missingSkills.map((s) => el("span", { className: "badge badge-moderate" }, [icon("info", 12), s]))
        )
      ]),
      el("section", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Resume Improvement Suggestions" }),
        el(
          "ul",
          { className: "action-list" },
          d.suggestions.map((sug) =>
            el("li", { className: "action-item" }, [icon("info", 16), el("span", { className: "text-sm", text: sug })])
          )
        )
      ])
    ])
  );
}

function renderAnalyzer() {
  clearNode(root);

  root.appendChild(
    el("div", { className: "page-header" }, [
      el("div", {}, [
        el("h1", { text: "AI Resume Analyzer" }),
        el("p", { className: "page-subtitle", text: "Upload a resume or paste text to evaluate ATS alignment and skill verification." })
      ])
    ])
  );

  const roleSelect = el(
    "select",
    { id: "resume-role", className: "form-control" },
    analysisData.availableRoles.map((r) => el("option", { value: r, text: r, selected: r === analysisData.targetRole }))
  );

  const fileInput = el("input", {
    id: "resume-file-input",
    type: "file",
    accept: ".pdf,.doc,.docx,.txt",
    className: "sr-only"
  });
  const fileStatus = el("p", { className: "text-xs text-muted mt-2", text: "Accepted: PDF, DOC, DOCX, TXT up to 5 MB." });
  const textInput = el("textarea", {
    id: "resume-text-input",
    className: "form-control",
    rows: 5,
    placeholder: "Or paste your resume text here..."
  });
  const uploadProgressWrap = el("div", { className: "hidden mt-2" }, [
    el("div", { className: "text-xs text-muted mb-1", id: "upload-pct-label", text: "Uploading..." }),
    el("div", { className: "progress-track" }, [el("div", { className: "progress-fill", id: "upload-progress-bar", style: "width:0%" })])
  ]);
  const errorLine = el("div", { className: "form-error", role: "alert" });
  const resultsMount = el("div", { id: "resume-results-mount", className: "mt-6" });

  const dropzone = el(
    "div",
    {
      className: "dropzone",
      tabIndex: 0,
      role: "button",
      "aria-label": "Upload resume file",
      onClick: () => fileInput.click(),
      onKeydown: (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          fileInput.click();
        }
      }
    },
    [
      icon("file", 24),
      el("div", { className: "text-sm mt-2", style: "font-weight:600;", text: "Drop resume file here or click to browse" }),
      fileStatus,
      fileInput
    ]
  );

  const handleFilePick = (file) => {
    const err = validateResumeFile(file);
    if (err) {
      errorLine.textContent = err;
      selectedFile = null;
      return;
    }
    errorLine.textContent = "";
    selectedFile = file;
    fileStatus.textContent = `Selected: ${file.name} (${Math.round(file.size / 1024)} KB)`;
  };

  fileInput.addEventListener("change", () => {
    if (fileInput.files?.[0]) handleFilePick(fileInput.files[0]);
  });

  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("drag-over");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("drag-over"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("drag-over");
    if (e.dataTransfer.files?.[0]) handleFilePick(e.dataTransfer.files[0]);
  });

  const analyzeBtn = el("button", { type: "button", className: "btn btn-primary" }, "Analyze Resume");
  analyzeBtn.addEventListener("click", async () => {
    errorLine.textContent = "";
    if (!selectedFile && textInput.value.trim().length < 20) {
      errorLine.textContent = "Please select a valid resume file or paste at least 20 characters of resume text.";
      return;
    }

    uploadProgressWrap.classList.remove("hidden");
    const bar = document.getElementById("upload-progress-bar");
    const lbl = document.getElementById("upload-pct-label");
    bar.style.width = "40%";
    lbl.textContent = "Uploading and parsing resume...";
    analyzeBtn.disabled = true;

    try {
      let body;
      if (selectedFile) {
        const fd = new FormData();
        fd.append("file", selectedFile);
        fd.append("targetRole", roleSelect.value);
        body = fd;
      } else {
        body = JSON.stringify({ resumeText: textInput.value.trim(), targetRole: roleSelect.value });
      }
      const res = await apiRequest("/api/resume/analyze", { method: "POST", body });
      bar.style.width = "100%";
      lbl.textContent = "Analysis complete!";
      analysisData = res.data;
      renderResults(resultsMount);
      showToast("Resume analysis updated.", "success");
    } catch (err) {
      errorLine.textContent = err.message || "Resume analysis failed.";
    } finally {
      analyzeBtn.disabled = false;
      setTimeout(() => uploadProgressWrap.classList.add("hidden"), 700);
    }
  });

  root.appendChild(
    el("section", { className: "card" }, [
      el("div", { className: "grid grid-2" }, [
        el("div", {}, [
          el("div", { className: "form-group" }, [
            el("label", { className: "form-label", for: "resume-role", text: "Target Job Role" }),
            roleSelect
          ]),
          dropzone
        ]),
        el("div", {}, [
          el("div", { className: "form-group" }, [
            el("label", { className: "form-label", for: "resume-text-input", text: "Paste Resume Text (Optional)" }),
            textInput
          ]),
          errorLine,
          uploadProgressWrap,
          el("div", { style: "display:flex;justify-content:flex-end;margin-top:0.5rem;" }, analyzeBtn)
        ])
      ])
    ])
  );

  root.appendChild(resultsMount);
  renderResults(resultsMount);
}

async function load() {
  if (!ctx || !ctx.authorized) return;
  renderSkeleton(root, 2);
  try {
    const res = await apiRequest("/api/resume/analyze", {
      method: "POST",
      body: JSON.stringify({ targetRole: "Junior Backend Developer" })
    });
    analysisData = res.data;
    renderAnalyzer();
  } catch (err) {
    renderErrorState(root, { message: err.message, onRetry: load });
  }
}

load();
