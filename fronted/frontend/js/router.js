/**
 * EduPath AI — Shared Application Shell, Navigation & Role Route Guards
 */
import { CONFIG, ROLE_HOME, isMockModeEnabled } from "./config.js";
import { apiRequest, getLastApiSource } from "./api.js";
import { guardRoute, logout } from "./auth.js";
import { initTheme, toggleTheme } from "./theme.js";
import { mountNotificationsWidget } from "./notifications.js";
import { clearNode, el, icon, showToast } from "./utils.js";

const NAV_ITEMS = [
  { section: "Overview", label: "Student Dashboard", href: "student-dashboard.html", icon: "home", roles: ["student"] },
  { section: "Overview", label: "Faculty Overview", href: "faculty-dashboard.html", icon: "users", roles: ["faculty", "admin"] },
  { section: "Overview", label: "Admin & Fairness", href: "admin-dashboard.html", icon: "shield", roles: ["admin"] },
  { section: "Academics", label: "Student Management", href: "student-management.html", icon: "user", roles: ["student", "faculty", "admin"] },
  { section: "Academics", label: "Performance & Risk", href: "performance.html", icon: "chart", roles: ["student", "faculty", "admin"] },
  { section: "Career & AI", label: "AI Resume Analyzer", href: "resume-analyzer.html", icon: "file", roles: ["student"] },
  { section: "Career & AI", label: "Career Engine", href: "career-recommendations.html", icon: "briefcase", roles: ["student"] },
  { section: "Career & AI", label: "Learning Path", href: "learning-path.html", icon: "book", roles: ["student"] },
  { section: "Career & AI", label: "Interview Prep", href: "interview-preparation.html", icon: "mic", roles: ["student"] },
  { section: "Support", label: "Admissions Assistant", href: "admissions-assistant.html", icon: "chat", roles: ["student", "faculty", "admin"] }
];

function pageHref(file) {
  return new URL(`../pages/${file}`, import.meta.url).href;
}

function renderSourcePill(pillEl, source) {
  if (!pillEl) return;
  const isLiveAi = source === "ml" || source === "llm";
  clearNode(pillEl);
  pillEl.className = `source-pill ${isLiveAi ? "live" : ""}`;
  pillEl.title = isLiveAi
    ? `Connected to live AI service (${source})`
    : `Demo/Fallback Mode active (source: ${source}). Predictions shown are sample/mock outputs.`;
  pillEl.appendChild(icon(isLiveAi ? "check" : "info", 13));
  pillEl.appendChild(
    document.createTextNode(isLiveAi ? `Live AI (${source.toUpperCase()})` : "Demo/Fallback Mode")
  );
}

function mountFloatingAdmissionsWidget() {
  const currentFile = window.location.pathname.split("/").pop() || "";
  if (currentFile === "admissions-assistant.html") return;

  const fab = el(
    "button",
    {
      type: "button",
      className: "btn btn-primary floating-assistant-btn",
      id: "floating-admissions-btn",
      "aria-expanded": "false",
      "aria-controls": "floating-admissions-drawer"
    },
    [icon("chat", 16), "Admissions Help"]
  );

  const stream = el("div", {
    className: "chat-stream",
    style: "flex:1;max-height:300px;border:none;border-radius:0;"
  });
  stream.appendChild(
    el("div", {
      className: "chat-bubble assistant",
      text: "Hi! Ask me about verified admission deadlines, eligibility, or fees."
    })
  );

  const input = el("input", {
    type: "text",
    className: "form-control",
    placeholder: "Ask a verified question...",
    "aria-label": "Ask admissions assistant"
  });
  const sendBtn = el("button", { type: "submit", className: "btn btn-primary btn-sm" }, "Ask");

  const form = el(
    "form",
    {
      style: "display:flex;gap:0.5rem;padding:0.75rem;border-top:1px solid var(--border-subtle);background:var(--bg-surface);"
    },
    [input, sendBtn]
  );

  const drawer = el(
    "section",
    {
      id: "floating-admissions-drawer",
      className: "floating-assistant-drawer hidden",
      role: "dialog",
      "aria-label": "AI Admissions Assistant"
    },
    [
      el(
        "div",
        {
          style: "display:flex;align-items:center;justify-content:space-between;padding:0.75rem 1rem;border-bottom:1px solid var(--border-subtle);"
        },
        [
          el("strong", { className: "text-sm", text: "AI Admissions Assistant" }),
          el("div", { style: "display:flex;gap:0.35rem;align-items:center;" }, [
            el("a", { href: pageHref("admissions-assistant.html"), className: "btn btn-ghost btn-sm" }, "Full View"),
            el(
              "button",
              {
                type: "button",
                className: "btn btn-ghost btn-sm",
                "aria-label": "Close assistant",
                onClick: () => {
                  drawer.classList.add("hidden");
                  fab.setAttribute("aria-expanded", "false");
                }
              },
              "×"
            )
          ])
        ]
      ),
      stream,
      form
    ]
  );

  fab.addEventListener("click", () => {
    const opening = drawer.classList.contains("hidden");
    drawer.classList.toggle("hidden", !opening);
    fab.setAttribute("aria-expanded", String(opening));
    if (opening) input.focus();
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const q = input.value.trim();
    if (!q) return;
    input.value = "";
    stream.appendChild(el("div", { className: "chat-bubble user", text: q }));
    const typing = el("div", { className: "chat-bubble assistant", text: "Checking verified records..." });
    stream.appendChild(typing);
    stream.scrollTop = stream.scrollHeight;

    try {
      const res = await apiRequest("/api/admissions/ask", {
        method: "POST",
        body: JSON.stringify({ question: q })
      });
      typing.textContent = res.data.answer;
      if (res.data.citations?.length) {
        stream.appendChild(
          el("div", {
            className: "text-xs text-muted",
            text: `Source: ${res.data.citations.map((c) => c.title).join(", ")}`
          })
        );
      }
    } catch (err) {
      typing.textContent = err.message || "Unable to reach admissions service right now.";
    }
    stream.scrollTop = stream.scrollHeight;
  });

  document.body.appendChild(fab);
  document.body.appendChild(drawer);
}

/**
 * Initialize a protected page with role guards, shared sidebar/topbar, theme, and offline handling.
 */
export function initProtectedPage({ pageTitle = "Dashboard", allowedRoles = null } = {}) {
  initTheme();
  const guard = guardRoute(allowedRoles);
  if (!guard) return null;

  const { session, authorized } = guard;
  const currentFile = window.location.pathname.split("/").pop() || "";

  document.title = `${pageTitle} — ${CONFIG.APP_NAME}`;

  // Build Shell around existing <main id="main-content">
  const mainEl = document.getElementById("main-content");
  if (!mainEl) return { session, authorized };

  const skipLink = el("a", { href: "#main-content", className: "skip-link" }, "Skip to main content");
  document.body.prepend(skipLink);

  const sidebarBackdrop = el("div", { className: "sidebar-backdrop" });
  const sidebar = el("aside", { className: "sidebar", "aria-label": "Primary navigation" });

  // Sidebar Header
  sidebar.appendChild(
    el("div", { className: "sidebar-header" }, [
      el("a", { href: pageHref(ROLE_HOME[session.user.role] || "student-dashboard.html"), className: "brand" }, [
        el("span", { className: "brand-mark" }, "EP"),
        el("span", { text: CONFIG.APP_NAME })
      ])
    ])
  );

  // Role-Filtered Navigation
  const nav = el("nav", { className: "sidebar-nav" });
  let lastSection = "";
  for (const item of NAV_ITEMS) {
    if (!item.roles.includes(session.user.role)) continue;
    if (item.section !== lastSection) {
      nav.appendChild(el("div", { className: "nav-section-label", text: item.section }));
      lastSection = item.section;
    }
    const isActive = currentFile === item.href;
    nav.appendChild(
      el(
        "a",
        {
          href: pageHref(item.href),
          className: `nav-link ${isActive ? "active" : ""}`,
          "aria-current": isActive ? "page" : null
        },
        [icon(item.icon, 18), el("span", { text: item.label })]
      )
    );
  }
  sidebar.appendChild(nav);

  // Sidebar Footer (User Info + Mock/Live Switch + Logout)
  const mockToggleBtn = el(
    "button",
    {
      type: "button",
      className: "btn btn-secondary btn-sm",
      onClick: () => {
        const next = !isMockModeEnabled();
        localStorage.setItem(CONFIG.MOCK_OVERRIDE_KEY, String(next));
        showToast(next ? "Switched to Mock Demo Mode." : "Switched to Live Flask API Mode.", "info");
        setTimeout(() => window.location.reload(), 450);
      }
    },
    isMockModeEnabled() ? "Mode: Mock JSON (Switch)" : "Mode: Live Flask (Switch)"
  );

  sidebar.appendChild(
    el("div", { className: "sidebar-footer" }, [
      el("div", { style: "display:flex;align-items:center;gap:0.65rem;" }, [
        el(
          "div",
          {
            style:
              "width:36px;height:36px;border-radius:999px;background:var(--color-primary-soft);color:var(--color-primary-text);display:grid;place-items:center;font-weight:700;font-size:0.8rem;flex-shrink:0;",
            text: session.user.avatarInitials
          }
        ),
        el("div", { style: "min-width:0;" }, [
          el("div", { className: "text-sm", style: "font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;", text: session.user.name }),
          el("div", { className: "text-xs text-muted", text: `${session.user.role.toUpperCase()} • ${session.user.id}` })
        ])
      ]),
      mockToggleBtn,
      el(
        "button",
        {
          type: "button",
          className: "btn btn-ghost btn-sm",
          style: "justify-content:flex-start;",
          onClick: () => logout()
        },
        [icon("logout", 16), "Sign Out"]
      )
    ])
  );

  // Topbar
  const menuBtn = el(
    "button",
    {
      type: "button",
      className: "icon-btn menu-toggle-btn",
      "aria-label": "Toggle navigation menu",
      "aria-expanded": "false"
    },
    icon("menu", 18)
  );

  const sourcePill = el("span", { id: "api-source-pill" });
  renderSourcePill(sourcePill, getLastApiSource());
  window.addEventListener("edupath:api-source", (e) => renderSourcePill(sourcePill, e.detail.source));

  const themeBtn = el(
    "button",
    {
      type: "button",
      className: "icon-btn",
      id: "theme-toggle-btn",
      "aria-label": "Toggle light or dark theme"
    },
    icon(document.documentElement.getAttribute("data-theme") === "dark" ? "sun" : "moon", 18)
  );
  themeBtn.addEventListener("click", () => {
    const next = toggleTheme();
    clearNode(themeBtn);
    themeBtn.appendChild(icon(next === "dark" ? "sun" : "moon", 18));
  });

  const notifMount = el("div");
  mountNotificationsWidget(notifMount);

  const topbar = el("header", { className: "topbar" }, [
    el("div", { className: "topbar-left" }, [
      menuBtn,
      el("span", { className: "text-sm", style: "font-weight:700;", text: pageTitle })
    ]),
    el("div", { className: "topbar-right" }, [
      sourcePill,
      el("span", { className: "badge badge-neutral topbar-role-label", text: session.user.role }),
      themeBtn,
      notifMount
    ])
  ]);

  const offlineBanner = el(
    "div",
    { id: "offline-banner", className: `offline-banner ${navigator.onLine ? "hidden" : ""}`, role: "alert" },
    [icon("alert", 16), "Offline Mode: Network connection unavailable. Some actions are paused."]
  );
  window.addEventListener("offline", () => offlineBanner.classList.remove("hidden"));
  window.addEventListener("online", () => offlineBanner.classList.add("hidden"));

  const closeSidebar = () => {
    sidebar.classList.remove("open");
    sidebarBackdrop.classList.remove("open");
    menuBtn.setAttribute("aria-expanded", "false");
  };

  menuBtn.addEventListener("click", () => {
    const open = !sidebar.classList.contains("open");
    sidebar.classList.toggle("open", open);
    sidebarBackdrop.classList.toggle("open", open);
    menuBtn.setAttribute("aria-expanded", String(open));
  });
  sidebarBackdrop.addEventListener("click", closeSidebar);

  const shell = el("div", { className: "app-shell" }, [
    sidebar,
    sidebarBackdrop,
    el("div", { className: "main-wrapper" }, [offlineBanner, topbar, mainEl])
  ]);
  document.body.appendChild(shell);

  if (!authorized) {
    clearNode(mainEl);
    mainEl.className = "page-container";
    mainEl.appendChild(
      el("div", { className: "card state-card", role: "alert" }, [
        icon("shield", 36),
        el("h1", { text: "403 — Access Restricted" }),
        el("p", {
          className: "text-sm text-muted",
          text: `Your account role (${session.user.role}) does not have permission to view this page.`
        }),
        el(
          "a",
          {
            href: pageHref(ROLE_HOME[session.user.role] || "student-dashboard.html"),
            className: "btn btn-primary"
          },
          "Return to My Dashboard"
        )
      ])
    );
    return { session, authorized: false };
  }

  mountFloatingAdmissionsWidget();
  return { session, authorized: true };
}
