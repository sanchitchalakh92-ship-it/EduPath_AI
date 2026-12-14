/**
 * EduPath AI — AI Interview Preparation Assistant
 */
import { apiRequest } from "../api.js";
import { initProtectedPage } from "../router.js";
import { getChartPalette, onThemeRedraw, renderChart } from "../charts.js";
import { clearNode, el, icon, renderErrorState, renderSkeleton, showToast } from "../utils.js";

const ctx = initProtectedPage({ pageTitle: "AI Interview Preparation", allowedRoles: ["student"] });
const root = document.getElementById("interview-root");

let interviewData = null;
let latestEval = null;
let chatMessages = [];

function drawInterviewChart(trend) {
  const p = getChartPalette();
  renderChart(
    "interview-improvement-chart",
    {
      type: "line",
      data: {
        labels: trend.labels,
        datasets: [
          {
            label: "Interview Score",
            data: trend.scores,
            borderColor: p.c2,
            backgroundColor: p.c2,
            tension: 0.3
          }
        ]
      },
      options: { scales: { y: { min: 40, max: 100 } } }
    },
    "Line chart of mock interview scores improving across sessions."
  );
}

function renderFeedbackCard(container, evalData) {
  clearNode(container);
  if (!evalData) return;

  const outlinePanel = el(
    "ul",
    { className: "text-sm hidden", id: "model-outline-list", style: "margin-top:0.5rem;" },
    evalData.modelAnswerOutline.map((line) => el("li", { text: line }))
  );
  const outlineBtn = el(
    "button",
    {
      type: "button",
      className: "btn btn-secondary btn-sm mt-2",
      "aria-expanded": "false",
      onClick: () => {
        const open = outlineBtn.getAttribute("aria-expanded") === "true";
        outlineBtn.setAttribute("aria-expanded", String(!open));
        outlinePanel.classList.toggle("hidden", open);
        outlineBtn.textContent = open ? "Show Model Answer Outline" : "Hide Model Answer Outline";
      }
    },
    "Show Model Answer Outline"
  );

  container.appendChild(
    el("section", { className: "card mt-4" }, [
      el("div", { className: "card-header" }, [
        el("div", {}, [
          el("h2", { className: "card-title", text: "AI Feedback & Rubric Breakdown" }),
          el("p", { className: "card-subtitle", text: "Structured evaluation across communication and technical accuracy" })
        ]),
        el("span", { className: "badge badge-low", text: `Overall: ${evalData.overallScore}/100` })
      ]),
      el("div", { className: "rubric-grid mb-4" }, [
        el("div", { className: "rubric-box" }, [el("div", { className: "text-xs text-muted", text: "Clarity" }), el("strong", { className: "text-xl", text: `${evalData.rubricScores.clarity}%` })]),
        el("div", { className: "rubric-box" }, [el("div", { className: "text-xs text-muted", text: "Answer Structure" }), el("strong", { className: "text-xl", text: `${evalData.rubricScores.structure}%` })]),
        el("div", { className: "rubric-box" }, [el("div", { className: "text-xs text-muted", text: "Technical Accuracy" }), el("strong", { className: "text-xl", text: `${evalData.rubricScores.technicalAccuracy}%` })])
      ]),
      el("p", { className: "text-sm", text: evalData.feedback }),
      el("div", { className: "callout callout-info mt-2 mb-4" }, [
        icon("chat", 16),
        el("div", {}, [el("strong", { text: "Follow-Up Question: " }), el("span", { text: evalData.followUpQuestion })])
      ]),
      el("h3", { className: "text-sm", text: "Improvement Recommendations" }),
      el("ul", { className: "text-sm mt-2" }, evalData.improvements.map((imp) => el("li", { text: imp }))),
      outlineBtn,
      outlinePanel
    ])
  );
}

function renderInterviewPage() {
  clearNode(root);
  const d = interviewData;

  if (chatMessages.length === 0) {
    chatMessages.push({
      sender: "assistant",
      text: `[${d.activePrompt.role} • ${d.activePrompt.topic}] ${d.activePrompt.question}`
    });
  }

  root.appendChild(
    el("div", { className: "page-header" }, [
      el("div", {}, [
        el("h1", { text: "AI Interview Preparation Assistant" }),
        el("p", { className: "page-subtitle", text: "Practice role-specific responses and receive rubric-based feedback." })
      ])
    ])
  );

  const chatStream = el("div", { className: "chat-stream", id: "interview-chat-stream", "aria-live": "polite" });
  const renderChat = () => {
    clearNode(chatStream);
    for (const msg of chatMessages) {
      chatStream.appendChild(el("div", { className: `chat-bubble ${msg.sender}`, text: msg.text }));
    }
    chatStream.scrollTop = chatStream.scrollHeight;
  };
  renderChat();

  const answerInput = el("textarea", {
    id: "interview-answer-input",
    className: "form-control",
    rows: 4,
    placeholder: "Write your structured interview answer here (e.g., explain auth checks, pagination strategy, SQL safety)..."
  });
  const answerErr = el("div", { className: "form-error", role: "alert" });
  const submitBtn = el("button", { type: "submit", className: "btn btn-primary" }, "Submit Answer for Evaluation");
  const feedbackMount = el("div", { id: "interview-feedback-mount" });

  const form = el("form", { className: "mt-4", novalidate: true }, [
    el("div", { className: "form-group" }, [
      el("label", { className: "form-label", for: "interview-answer-input", text: "Your Response" }),
      answerInput,
      answerErr
    ]),
    submitBtn
  ]);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const ans = answerInput.value.trim();
    if (ans.length < 15) {
      answerErr.textContent = "Please write at least 15 characters so the evaluator can give meaningful feedback.";
      return;
    }
    answerErr.textContent = "";
    chatMessages.push({ sender: "user", text: ans });
    renderChat();
    answerInput.value = "";
    submitBtn.disabled = true;
    submitBtn.textContent = "Evaluating...";

    try {
      const res = await apiRequest("/api/interview/evaluate", {
        method: "POST",
        body: JSON.stringify({
          questionId: d.activePrompt.questionId,
          role: d.activePrompt.role,
          answerText: ans
        })
      });
      latestEval = res.data;
      chatMessages.push({
        sender: "assistant",
        text: `Score: ${latestEval.overallScore}/100. ${latestEval.feedback} Follow-up: ${latestEval.followUpQuestion}`
      });
      renderChat();
      renderFeedbackCard(feedbackMount, latestEval);
      showToast("Interview evaluation ready!", "success");
    } catch (err) {
      answerErr.textContent = err.message || "Could not evaluate answer.";
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Submit Answer for Evaluation";
    }
  });

  // Main 2-col layout: Chat + Feedback | Chart + Session Summary + History
  root.appendChild(
    el("div", { className: "grid grid-2-1" }, [
      el("div", {}, [
        el("section", { className: "card" }, [
          el("h2", { className: "card-title mb-4", text: "Mock Interview Session" }),
          chatStream,
          form
        ]),
        feedbackMount
      ]),
      el("div", {}, [
        el("section", { className: "card mb-4" }, [
          el("h2", { className: "card-title mb-4", text: "Interview Improvement Trend" }),
          el("div", { className: "chart-box compact" }, [el("canvas", { id: "interview-improvement-chart" })])
        ]),
        el("section", { className: "card mb-4" }, [
          el("h2", { className: "card-title mb-4", text: "Session Summary" }),
          el("p", { className: "text-sm", text: `Completed Sessions: ${d.sessionSummary.totalSessions} • Average Score: ${d.sessionSummary.averageScore}/100` }),
          el("p", { className: "text-sm", text: `Top Strength: ${d.sessionSummary.topStrength}` }),
          el("p", { className: "text-sm text-muted", text: `Next Focus: ${d.sessionSummary.nextFocus}` })
        ]),
        el("section", { className: "card" }, [
          el("h2", { className: "card-title mb-4", text: "Previous Sessions" }),
          el(
            "ul",
            { className: "action-list" },
            d.history.map((h) =>
              el("li", { className: "action-item" }, [
                el("div", {}, [
                  el("div", { className: "text-sm", style: "font-weight:600;", text: h.topic }),
                  el("div", { className: "text-xs text-muted", text: `${h.role} • ${h.date}` })
                ]),
                el("span", { className: "badge badge-info", text: `${h.score}/100` })
              ])
            )
          )
        ])
      ])
    ])
  );

  renderFeedbackCard(feedbackMount, latestEval || d.sampleEvaluation);
  drawInterviewChart(d.improvementTrend);
}

async function load() {
  if (!ctx || !ctx.authorized) return;
  renderSkeleton(root, 3);
  try {
    const res = await apiRequest("/api/interview/sessions");
    interviewData = res.data;
    renderInterviewPage();
    onThemeRedraw(() => {
      if (interviewData) drawInterviewChart(interviewData.improvementTrend);
    });
  } catch (err) {
    renderErrorState(root, { message: err.message, onRetry: load });
  }
}

load();
