/**
 * EduPath AI — Reusable Accessible Chart.js Helper
 */

const chartRegistry = new Map();

function readCssVar(name, fallback) {
  const val = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return val || fallback;
}

export function getChartPalette() {
  return {
    grid: readCssVar("--chart-grid", "rgba(100,116,139,0.2)"),
    tick: readCssVar("--chart-tick", "#475569"),
    c1: readCssVar("--chart-1", "#3b5bdb"),
    c2: readCssVar("--chart-2", "#0f766e"),
    c3: readCssVar("--chart-3", "#d97706"),
    c4: readCssVar("--chart-4", "#be185d"),
    c5: readCssVar("--chart-5", "#7c3aed")
  };
}

export function destroyChart(canvasId) {
  const existing = chartRegistry.get(canvasId);
  if (existing) {
    existing.destroy();
    chartRegistry.delete(canvasId);
  }
}

/**
 * Render or re-render a Chart.js chart safely, handling empty data and accessibility attributes.
 */
export function renderChart(canvasId, config, accessibleSummary = "") {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return null;

  if (typeof window.Chart === "undefined") {
    const parent = canvas.parentElement;
    if (parent && !parent.querySelector(".chart-fallback-note")) {
      const note = document.createElement("p");
      note.className = "text-xs text-muted chart-fallback-note";
      note.textContent = accessibleSummary || "Chart visualization requires Chart.js CDN access.";
      parent.appendChild(note);
    }
    return null;
  }

  destroyChart(canvasId);

  if (accessibleSummary) {
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", accessibleSummary);
  }

  const palette = getChartPalette();
  const mergedOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        labels: { color: palette.tick, usePointStyle: true, padding: 14 },
        ...(config.options?.plugins?.legend || {})
      },
      tooltip: {
        enabled: true,
        ...(config.options?.plugins?.tooltip || {})
      }
    },
    ...(config.options || {})
  };

  if (config.type === "line" || config.type === "bar") {
    mergedOptions.scales = {
      x: {
        grid: { color: palette.grid },
        ticks: { color: palette.tick },
        ...(config.options?.scales?.x || {})
      },
      y: {
        grid: { color: palette.grid },
        ticks: { color: palette.tick },
        beginAtZero: config.options?.scales?.y?.beginAtZero ?? true,
        ...(config.options?.scales?.y || {})
      }
    };
  }

  const instance = new window.Chart(canvas.getContext("2d"), {
    ...config,
    options: mergedOptions
  });

  chartRegistry.set(canvasId, instance);
  return instance;
}

/**
 * Re-render hook when light/dark theme changes.
 */
export function onThemeRedraw(callback) {
  window.addEventListener("edupath:theme-change", callback);
}
