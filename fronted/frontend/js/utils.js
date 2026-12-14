/**
 * EduPath AI — Safe DOM Helpers, State Renderers, Formatters & Accessibility Utilities
 */

const SVG_NS = "http://www.w3.org/2000/svg";

/**
 * Safely escape HTML entities if string formatting is ever required.
 */
export function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

/**
 * Clear all children from a DOM element safely.
 */
export function clearNode(node) {
  while (node && node.firstChild) {
    node.removeChild(node.firstChild);
  }
}

/**
 * Safe DOM element builder. Never assigns raw innerHTML.
 */
export function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);

  if (attrs) {
    for (const [key, val] of Object.entries(attrs)) {
      if (val === undefined || val === null || val === false) continue;
      if (key === "className") {
        node.className = val;
      } else if (key === "text") {
        node.textContent = String(val);
      } else if (key === "dataset" && typeof val === "object") {
        for (const [dKey, dVal] of Object.entries(val)) {
          node.dataset[dKey] = String(dVal);
        }
      } else if (key.startsWith("on") && typeof val === "function") {
        node.addEventListener(key.slice(2).toLowerCase(), val);
      } else if (key === "checked" || key === "disabled" || key === "selected" || key === "required" || key === "readOnly") {
        node[key] = Boolean(val);
      } else {
        node.setAttribute(key, val === true ? "" : String(val));
      }
    }
  }

  const list = Array.isArray(children) ? children : [children];
  for (const child of list) {
    if (child === undefined || child === null || child === false) continue;
    if (child instanceof Node) {
      node.appendChild(child);
    } else {
      node.appendChild(document.createTextNode(String(child)));
    }
  }
  return node;
}

/**
 * Create an accessible inline SVG icon by key name.
 */
export function icon(name, size = 16) {
  const paths = {
    home: ["M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"],
    user: ["M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2", "M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z"],
    chart: ["M3 3v18h18", "M7 15l4-4 4 3 5-6"],
    file: ["M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z", "M14 2v6h6"],
    briefcase: ["M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2", "M3 7h18v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"],
    book: ["M4 19.5A2.5 2.5 0 0 1 6.5 17H20", "M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"],
    mic: ["M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z", "M19 10v2a7 7 0 0 1-14 0v-2", "M12 19v4", "M8 23h8"],
    chat: ["M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"],
    shield: ["M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"],
    users: ["M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2", "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z", "M23 21v-2a4 4 0 0 0-3-3.87", "M16 3.13a4 4 0 0 1 0 7.75"],
    bell: ["M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9", "M13.73 21a2 2 0 0 1-3.46 0"],
    sun: ["M12 1v2", "M12 21v2", "M4.22 4.22l1.42 1.42", "M18.36 18.36l1.42 1.42", "M1 12h2", "M21 12h2", "M4.22 19.78l1.42-1.42", "M18.36 5.64l1.42-1.42", "M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10z"],
    moon: ["M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"],
    menu: ["M3 12h18", "M3 6h18", "M3 18h18"],
    logout: ["M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4", "M16 17l5-5-5-5", "M21 12H9"],
    check: ["M20 6L9 17l-5-5"],
    alert: ["M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z", "M12 9v4", "M12 17h.01"],
    info: ["M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z", "M12 16v-4", "M12 8h.01"],
    eye: ["M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z", "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z"],
    download: ["M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4", "M7 10l5 5 5-5", "M12 15V3"]
  };

  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add("nav-icon");

  const dList = paths[name] || paths.info;
  for (const d of dList) {
    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", d);
    svg.appendChild(path);
  }
  return svg;
}

/**
 * Accessible, non-stigmatizing risk badge (paired icon + text label, never color-only).
 */
export function riskBadge(category, score = null) {
  const norm = String(category || "").toLowerCase();
  let cls = "badge-low";
  let iconName = "check";
  let label = "On Track";

  if (norm.includes("high") || norm.includes("support") || norm.includes("priority")) {
    cls = "badge-high";
    iconName = "alert";
    label = "Support Recommended";
  } else if (norm.includes("moderate") || norm.includes("attention")) {
    cls = "badge-moderate";
    iconName = "info";
    label = "Needs Attention";
  }

  const text = score !== null && score !== undefined ? `${label} (${score}%)` : label;
  return el("span", { className: `badge ${cls}` }, [icon(iconName, 14), text]);
}

export function formatDateTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function formatRelativeTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const diffMin = Math.round((Date.now() - d.getTime()) / 60000);
  if (Number.isNaN(diffMin)) return String(iso);
  if (diffMin < 1) return "Just now";
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.round(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  return `${Math.round(diffHr / 24)}d ago`;
}

/**
 * Toast Notifications
 */
export function showToast(message, type = "info", durationMs = 4200) {
  let container = document.getElementById("toast-container");
  if (!container) {
    container = el("div", {
      id: "toast-container",
      className: "toast-container",
      role: "status",
      "aria-live": "polite"
    });
    document.body.appendChild(container);
  }

  const toast = el("div", { className: `toast toast-${type}` }, [
    el("span", { text: message }),
    el(
      "button",
      {
        type: "button",
        className: "btn btn-ghost btn-sm",
        "aria-label": "Dismiss notification",
        onClick: () => toast.remove()
      },
      "×"
    )
  ]);

  container.appendChild(toast);
  if (durationMs > 0) {
    setTimeout(() => {
      if (toast.parentNode) toast.remove();
    }, durationMs);
  }
}

/**
 * Accessible Confirmation Dialog (Promise<boolean>)
 */
export function showConfirmDialog({
  title = "Confirm Action",
  message = "Are you sure you want to continue?",
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  danger = false
} = {}) {
  return new Promise((resolve) => {
    const previouslyFocused = document.activeElement;
    const backdrop = el("div", {
      className: "modal-backdrop",
      role: "dialog",
      "aria-modal": "true",
      "aria-labelledby": "confirm-dialog-title"
    });

    const cleanup = (result) => {
      document.removeEventListener("keydown", onKeyDown);
      backdrop.remove();
      if (previouslyFocused && typeof previouslyFocused.focus === "function") {
        previouslyFocused.focus();
      }
      resolve(result);
    };

    const onKeyDown = (e) => {
      if (e.key === "Escape") cleanup(false);
    };
    document.addEventListener("keydown", onKeyDown);

    const cancelBtn = el(
      "button",
      { type: "button", className: "btn btn-secondary", onClick: () => cleanup(false) },
      cancelLabel
    );
    const confirmBtn = el(
      "button",
      {
        type: "button",
        className: `btn ${danger ? "btn-danger" : "btn-primary"}`,
        onClick: () => cleanup(true)
      },
      confirmLabel
    );

    const dialog = el("div", { className: "modal-dialog" }, [
      el("h2", { id: "confirm-dialog-title", text: title }),
      el("p", { className: "text-sm", text: message }),
      el("div", { className: "modal-actions" }, [cancelBtn, confirmBtn])
    ]);

    backdrop.appendChild(dialog);
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) cleanup(false);
    });
    document.body.appendChild(backdrop);
    confirmBtn.focus();
  });
}

/**
 * Shared Skeleton, Empty, and Error States
 */
export function renderSkeleton(container, cards = 3) {
  clearNode(container);
  const grid = el("div", { className: "grid grid-3", "aria-busy": "true", "aria-label": "Loading content" });
  for (let i = 0; i < cards; i += 1) {
    grid.appendChild(
      el("div", { className: "card" }, [
        el("div", { className: "skeleton skeleton-title" }),
        el("div", { className: "skeleton skeleton-line" }),
        el("div", { className: "skeleton skeleton-line", style: "width: 75%" }),
        el("div", { className: "skeleton skeleton-card mt-4" })
      ])
    );
  }
  container.appendChild(grid);
}

export function renderEmptyState(container, { title = "Nothing to display yet", message = "", actionLabel = "", onAction = null } = {}) {
  clearNode(container);
  const card = el("div", { className: "card state-card" }, [
    icon("info", 32),
    el("h3", { text: title }),
    message ? el("p", { className: "text-sm text-muted", text: message }) : null,
    actionLabel && onAction
      ? el("button", { type: "button", className: "btn btn-primary", onClick: onAction }, actionLabel)
      : null
  ]);
  container.appendChild(card);
}

export function renderErrorState(container, { title = "Unable to load data", message = "An unexpected error occurred.", onRetry = null } = {}) {
  clearNode(container);
  const card = el("div", { className: "card state-card", role: "alert" }, [
    icon("alert", 32),
    el("h3", { text: title }),
    el("p", { className: "text-sm text-muted", text: message }),
    onRetry
      ? el("button", { type: "button", className: "btn btn-primary", onClick: onRetry }, "Try Again")
      : null
  ]);
  container.appendChild(card);
}

/**
 * Safe CSV Export (escapes formula injection prefixes =, +, -, @)
 */
export function sanitizeCsvCell(value) {
  let str = String(value ?? "");
  if (/^[=+\-@\t\r]/.test(str)) {
    str = "'" + str;
  }
  return `"${str.replaceAll('"', '""')}"`;
}

export function downloadCsv(filename, headers, rows) {
  const lines = [
    headers.map(sanitizeCsvCell).join(","),
    ...rows.map((r) => r.map(sanitizeCsvCell).join(","))
  ];
  const blob = new Blob([lines.join("\r\n")], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = el("a", { href: url, download: filename });
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
