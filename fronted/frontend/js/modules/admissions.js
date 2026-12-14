/**
 * EduPath AI — AI Admission Assistant (Verified Citations & Grounded Fallback)
 */
import { apiRequest } from "../api.js";
import { initProtectedPage } from "../router.js";
import { clearNode, el, icon, renderErrorState, renderSkeleton } from "../utils.js";

const ctx = initProtectedPage({
  pageTitle: "AI Admission Assistant",
  allowedRoles: ["student", "faculty", "admin"]
});
const root = document.getElementById("admissions-root");

let starterData = null;
let qaLog = [];

function renderAdmissions() {
  clearNode(root);
  const d = starterData;

  if (qaLog.length === 0 && Array.isArray(d.history)) {
    qaLog = d.history.map((h) => ({ ...h }));
  }

  root.appendChild(
    el("div", { className: "page-header" }, [
      el("div", {}, [
        el("h1", { text: "AI Admission Assistant" }),
        el("p", { className: "page-subtitle", text: "Answers strictly from verified institutional documents with citations." })
      ])
    ])
  );

  const chatStream = el("div", { className: "chat-stream", id: "admissions-chat-stream", "aria-live": "polite" });

  const renderMessages = (isTyping = false) => {
    clearNode(chatStream);
    for (const item of qaLog) {
      if (item.question) {
        chatStream.appendChild(el("div", { className: "chat-bubble user", text: item.question }));
      }
      const assistantBubble = el("div", { className: "chat-bubble assistant" }, [
        el("div", { text: item.answer }),
        item.citations?.length
          ? el(
              "div",
              { className: "text-xs text-muted mt-2" },
              `Sources: ${item.citations.map((c) => c.title).join(" • ")}`
            )
          : null,
        !item.grounded
          ? el("div", { className: "text-xs mt-2", style: "font-weight:600;" }, `Admissions Office: ${d.contactInfo.email} • ${d.contactInfo.phone}`)
          : null
      ]);
      chatStream.appendChild(assistantBubble);
    }

    if (isTyping) {
      chatStream.appendChild(
        el("div", { className: "chat-bubble assistant", "aria-label": "Assistant is typing" }, [
          el("div", { className: "typing-dots" }, [el("span"), el("span"), el("span")])
        ])
      );
    }
    chatStream.scrollTop = chatStream.scrollHeight;
  };

  const qInput = el("input", {
    id: "admissions-question-input",
    type: "text",
    className: "form-control",
    placeholder: "Ask about eligibility, deadlines, scholarships, or transfer credits..."
  });
  const errText = el("div", { className: "form-error", role: "alert" });
  const askBtn = el("button", { type: "submit", className: "btn btn-primary" }, "Ask");

  const askQuestion = async (questionText) => {
    const q = questionText.trim();
    if (!q) {
      errText.textContent = "Please enter an admissions question.";
      return;
    }
    errText.textContent = "";
    qInput.value = "";
    askBtn.disabled = true;
    qaLog.push({ question: q, answer: "", grounded: true, citations: [] });
    const pendingIndex = qaLog.length - 1;
    // Show user message + typing indicator
    qaLog.pop();
    renderMessages(true);
    chatStream.insertBefore(el("div", { className: "chat-bubble user", text: q }), chatStream.lastChild);

    try {
      const res = await apiRequest("/api/admissions/ask", {
        method: "POST",
        body: JSON.stringify({ question: q })
      });
      qaLog.splice(pendingIndex, 0, {
        question: q,
        answer: res.data.answer,
        grounded: res.data.grounded,
        citations: res.data.citations || []
      });
      renderMessages(false);
    } catch (err) {
      errText.textContent = err.message || "Unable to fetch verified admissions information.";
      renderMessages(false);
    } finally {
      askBtn.disabled = false;
    }
  };

  const form = el("form", { className: "mt-4", style: "display:flex;gap:0.75rem;", novalidate: true }, [qInput, askBtn]);
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    askQuestion(qInput.value);
  });

  root.appendChild(
    el("div", { className: "grid grid-2-1" }, [
      el("section", { className: "card" }, [
        el("h2", { className: "card-title mb-4", text: "Verified Q&A Assistant" }),
        chatStream,
        errText,
        form
      ]),
      el("div", {}, [
        el("section", { className: "card mb-4" }, [
          el("h2", { className: "card-title mb-4", text: "Suggested Starter Questions" }),
          el(
            "div",
            { style: "display:flex;flex-direction:column;gap:0.5rem;" },
            d.starterQuestions.map((sq) =>
              el(
                "button",
                {
                  type: "button",
                  className: "btn btn-secondary btn-sm",
                  style: "justify-content:flex-start;text-align:left;height:auto;padding:0.55rem 0.75rem;",
                  onClick: () => askQuestion(sq)
                },
                sq
              )
            )
          )
        ]),
        el("section", { className: "card" }, [
          el("h2", { className: "card-title mb-4", text: "Official Admissions Contact" }),
          el("div", { className: "callout callout-info" }, [
            icon("info", 18),
            el("div", { className: "text-xs" }, [
              el("strong", { text: d.contactInfo.office }),
              el("div", { text: `Email: ${d.contactInfo.email}` }),
              el("div", { text: `Phone: ${d.contactInfo.phone}` }),
              el("div", { text: `Hours: ${d.contactInfo.hours}` })
            ])
          ])
        ])
      ])
    ])
  );

  renderMessages(false);
}

async function load() {
  if (!ctx || !ctx.authorized) return;
  renderSkeleton(root, 2);
  try {
    const res = await apiRequest("/api/admissions/starter");
    starterData = res.data;
    renderAdmissions();
  } catch (err) {
    renderErrorState(root, { message: err.message, onRetry: load });
  }
}

load();
