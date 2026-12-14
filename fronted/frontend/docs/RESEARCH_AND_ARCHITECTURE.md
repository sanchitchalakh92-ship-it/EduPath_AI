# EduPath AI — UX Research, Architecture & Implementation Plan

## 1. Research-Backed UI/UX & Accessibility Recommendations

### 1.1 Cognitive Load & Student-Centered Learning Analytics
- **Nielsen Norman Group (NN/g) 10 Usability Heuristics applied to Dashboards**:
  - *Visibility of System Status*: Skeleton loaders during API fetches, explicit data-source indicators (`Demo/Fallback Mode` vs live `ml`/`llm`), upload progress indicators, and last-updated timestamps.
  - *Match Between System and the Real World*: Plain-language explanations for ML metrics (e.g., translating feature weights into *"Missed 3 consecutive lab sessions"* instead of raw SHAP feature codes).
  - *Progressive Disclosure (Heuristic #8 — Aesthetic & Minimalist Design)*: Summary KPIs appear first on the Unified Student Dashboard (4 cards); deep breakdowns, audit logs, and model outlines expand on demand.
  - *Error Prevention & Recovery (Heuristics #5 & #9)*: Unsaved-changes warnings on inline editing, file-size/type validation before upload, and recovery action buttons (`Retry`, `Reset Filters`) on empty/error states.
- **WCAG 2.2 Level AA & W3C WAI Compliance**:
  - **SC 1.4.3 / 1.4.11 Contrast**: Body text >= 4.5:1; UI borders, charts, and focus indicators >= 3:1 across both light and dark themes.
  - **SC 1.4.1 Use of Color**: Academic risk tiers and ATS/rubric indicators never rely on color alone—every indicator pairs distinct **icons + text labels + badges**.
  - **SC 2.4.7 & 2.4.11 Focus Visible & Focus Not Obscured**: Dual-ring `:focus-visible` outlines and `scroll-padding-top` prevent sticky headers from hiding keyboard-focused controls.
  - **Accessible Charts**: Every `<canvas>` Chart.js visualization includes an `aria-label`, `role="img"`, and an accompanying plain-text / screen-reader summary or structured data view.
- **Explainable & Responsible Educational AI**:
  - Supportive, growth-oriented phrasing (e.g., *"On Track"*, *"Needs Attention"*, *"Support Recommended"* instead of *"Failure"* or *"Weak Student"*).
  - Advisory disclaimers, explicit confidence percentages, and low-confidence callouts (`confidence < 0.70`).
  - Admissions Assistant enforces strict grounding: when verified data is unavailable, it displays the exact fallback message without fabricating deadlines, fees, or policies.

## 2. Frontend Architecture

- **Zero-Framework Modular ES6+**: Pure HTML5, CSS3 (design tokens + theme layers), and Vanilla JavaScript ES Modules (`type="module"`).
- **Multi-Page App with Shared App Shell**: Each view in `frontend/pages/*.html` is a standalone, bookmarkable HTML page hydrated by a shared `layout.js` / `router.js` shell (sidebar, topbar, notifications drawer, theme toggle, offline banner, confirmation modal, toast system, and floating Admissions Assistant).
- **Centralized API Client (`frontend/js/api.js`)**:
  - Single `USE_MOCK_API` flag in `config.js` (with optional live/mock toggle persisted safely for demo testing).
  - Validates the shared response envelope (`status`, `source`, `version`, `data`, `confidence`, `warnings`, `error`).
  - Handles timeouts (`AbortController`), HTTP `401` (auto-logout + redirect), `403` (access denied UI), and offline detection.
- **Strict Security Hygiene**:
  - Safe DOM construction (`textContent`, `utils.js` `el()` helper) preventing XSS from AI or user text.
  - No passwords stored in browser storage; supports `credentials: 'include'` for Flask `HttpOnly; Secure; SameSite` cookies.
  - CSV export formula-injection sanitization (`=`, `+`, `-`, `@` prefix escaping).
