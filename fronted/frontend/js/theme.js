/**
 * EduPath AI — Light / Dark Theme Manager
 */
import { CONFIG } from "./config.js";

export function getPreferredTheme() {
  try {
    const saved = localStorage.getItem(CONFIG.THEME_KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // Ignore storage read error
  }
  if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
    return "dark";
  }
  return "light";
}

export function applyTheme(theme) {
  const normalized = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", normalized);
  try {
    localStorage.setItem(CONFIG.THEME_KEY, normalized);
  } catch {
    // Ignore storage write error
  }
  window.dispatchEvent(new CustomEvent("edupath:theme-change", { detail: { theme: normalized } }));
  return normalized;
}

export function toggleTheme() {
  const current = document.documentElement.getAttribute("data-theme") || getPreferredTheme();
  return applyTheme(current === "dark" ? "light" : "dark");
}

export function initTheme() {
  return applyTheme(getPreferredTheme());
}
