/**
 * EduPath AI — Authentication, Session Expiry & Role-Based Route Guards
 */
import { CONFIG, ROLE_HOME, ROUTE_PERMISSIONS } from "./config.js";
import { apiRequest } from "./api.js";
import { showConfirmDialog, showToast } from "./utils.js";

let expiryTimerId = null;

function pageUrl(page) {
  return new URL(`../pages/${page}`, import.meta.url).href;
}

export function getSession() {
  try {
    const raw = sessionStorage.getItem(CONFIG.SESSION_KEY);
    if (!raw) return null;
    const session = JSON.parse(raw);
    if (!session || !session.user || !session.expiresAt) return null;
    return session;
  } catch {
    return null;
  }
}

export function saveSession(sessionData) {
  // Never store passwords; only non-sensitive profile & expiry metadata.
  const sanitized = {
    user: {
      id: sessionData.user.id,
      name: sessionData.user.name,
      email: sessionData.user.email,
      role: sessionData.user.role,
      department: sessionData.user.department || "",
      semester: sessionData.user.semester || null,
      avatarInitials: sessionData.user.avatarInitials || "EP"
    },
    expiresAt: sessionData.expiresAt,
    token: sessionData.token || null
  };
  sessionStorage.setItem(CONFIG.SESSION_KEY, JSON.stringify(sanitized));
  return sanitized;
}

export function clearSession() {
  sessionStorage.removeItem(CONFIG.SESSION_KEY);
}

export function isSessionExpired(session = getSession()) {
  if (!session || !session.expiresAt) return true;
  return Date.now() >= new Date(session.expiresAt).getTime();
}

export async function login({ email, password, role }) {
  const res = await apiRequest("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password, role })
  });
  return saveSession(res.data);
}

export async function registerStudent({ name, email, password, department, semester }) {
  const res = await apiRequest("/api/auth/register", {
    method: "POST",
    body: JSON.stringify({ name, email, password, department, semester })
  });
  return saveSession(res.data);
}

export async function logout({ skipConfirm = false, reason = "" } = {}) {
  if (!skipConfirm) {
    const confirmed = await showConfirmDialog({
      title: "Sign out of EduPath AI?",
      message: "Any unsaved changes on this page will be discarded.",
      confirmLabel: "Sign Out",
      cancelLabel: "Stay Signed In",
      danger: false
    });
    if (!confirmed) return false;
  }

  try {
    await apiRequest("/api/auth/logout", { method: "POST", body: JSON.stringify({}) });
  } catch {
    // Proceed with local session cleanup even if backend is unreachable
  }
  clearSession();
  const suffix = reason ? `?reason=${encodeURIComponent(reason)}` : "";
  window.location.href = `${pageUrl("login.html")}${suffix}`;
  return true;
}

/**
 * Enforce role-based access control on protected pages.
 */
export function guardRoute(allowedRoles = null) {
  const session = getSession();
  if (!session || isSessionExpired(session)) {
    clearSession();
    window.location.href = `${pageUrl("login.html")}?reason=expired`;
    return null;
  }

  const currentFile = window.location.pathname.split("/").pop() || "";
  const routeRoles = allowedRoles || ROUTE_PERMISSIONS[currentFile];
  if (Array.isArray(routeRoles) && !routeRoles.includes(session.user.role)) {
    return { session, authorized: false };
  }

  startExpiryMonitor();
  return { session, authorized: true };
}

export function startExpiryMonitor() {
  if (expiryTimerId) clearInterval(expiryTimerId);
  expiryTimerId = setInterval(() => {
    const session = getSession();
    if (!session || isSessionExpired(session)) {
      clearInterval(expiryTimerId);
      showToast("Your session has expired. Redirecting to sign in.", "warning", 2500);
      setTimeout(() => {
        clearSession();
        window.location.href = `${pageUrl("login.html")}?reason=expired`;
      }, 900);
    }
  }, 15000);
}

export function redirectToRoleHome(role) {
  const target = ROLE_HOME[role] || "student-dashboard.html";
  window.location.href = pageUrl(target);
}
