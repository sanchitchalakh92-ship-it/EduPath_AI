/**
 * EduPath AI — Notifications Bell, Dropdown Panel & Read State
 */
import { apiRequest } from "./api.js";
import { clearNode, el, formatRelativeTime, icon, showToast } from "./utils.js";

let cachedNotifications = [];

function resolveLink(page) {
  return new URL(`../pages/${page}`, import.meta.url).href;
}

export function mountNotificationsWidget(container) {
  if (!container) return;

  const wrapper = el("div", { className: "notif-wrapper" });
  const badge = el("span", { className: "notif-count hidden", id: "notif-badge" }, "0");
  const bellBtn = el(
    "button",
    {
      type: "button",
      className: "icon-btn",
      id: "notif-toggle-btn",
      "aria-label": "Notifications",
      "aria-expanded": "false",
      "aria-haspopup": "true"
    },
    [icon("bell", 18), badge]
  );

  const panel = el("div", {
    className: "notif-panel hidden",
    id: "notif-panel",
    role: "region",
    "aria-label": "Notifications list"
  });

  wrapper.appendChild(bellBtn);
  wrapper.appendChild(panel);
  container.appendChild(wrapper);

  const renderPanel = () => {
    clearNode(panel);
    const unread = cachedNotifications.filter((n) => !n.read).length;
    badge.textContent = String(unread);
    badge.classList.toggle("hidden", unread === 0);

    const header = el(
      "div",
      {
        style: "display:flex;justify-content:space-between;align-items:center;padding:0.25rem 0.4rem 0.6rem;border-bottom:1px solid var(--border-subtle);margin-bottom:0.4rem;"
      },
      [
        el("strong", { className: "text-sm", text: `Notifications (${unread} unread)` }),
        unread > 0
          ? el(
              "button",
              {
                type: "button",
                className: "btn btn-ghost btn-sm",
                onClick: async () => {
                  cachedNotifications = cachedNotifications.map((n) => ({ ...n, read: true }));
                  renderPanel();
                  try {
                    await apiRequest("/api/notifications/read-all", { method: "PATCH", body: JSON.stringify({}) });
                  } catch {
                    showToast("Marked read locally.", "info");
                  }
                }
              },
              "Mark all read"
            )
          : null
      ]
    );
    panel.appendChild(header);

    if (cachedNotifications.length === 0) {
      panel.appendChild(el("p", { className: "text-xs text-muted", style: "padding:0.75rem;", text: "No notifications yet." }));
      return;
    }

    for (const item of cachedNotifications) {
      const row = el(
        "a",
        {
          href: resolveLink(item.link || "student-dashboard.html"),
          className: `notif-item ${item.read ? "" : "unread"}`,
          onClick: async () => {
            item.read = true;
            renderPanel();
            try {
              await apiRequest(`/api/notifications/${item.id}/read`, {
                method: "PATCH",
                body: JSON.stringify({ read: true })
              });
            } catch {
              // Non-blocking
            }
          }
        },
        [
          el("div", { style: "display:flex;justify-content:space-between;gap:0.5rem;" }, [
            el("strong", { className: "text-xs", text: item.title }),
            el("span", { className: "text-xs text-muted", text: formatRelativeTime(item.timestamp) })
          ]),
          el("div", { className: "text-xs text-muted mt-2", text: item.message })
        ]
      );
      panel.appendChild(row);
    }
  };

  bellBtn.addEventListener("click", () => {
    const isOpen = !panel.classList.contains("hidden");
    panel.classList.toggle("hidden", isOpen);
    bellBtn.setAttribute("aria-expanded", String(!isOpen));
  });

  document.addEventListener("click", (e) => {
    if (!wrapper.contains(e.target)) {
      panel.classList.add("hidden");
      bellBtn.setAttribute("aria-expanded", "false");
    }
  });

  apiRequest("/api/notifications")
    .then((res) => {
      const raw = Array.isArray(res.data) ? res.data : (res.data?.items || []);
      cachedNotifications = raw.map((n) => ({
        id: n.id,
        title: n.title || "Notification",
        message: n.message || "",
        read: Boolean(n.read ?? n.is_read),
        timestamp: n.timestamp || n.created_at || new Date().toISOString(),
        link: n.link || "student-dashboard.html"
      }));
      renderPanel();
    })
    .catch(() => {
      cachedNotifications = [];
      renderPanel();
    });
}
