# EduPath AI — Frontend Application

**EduPath AI** is an AI-powered Education & Career Intelligence Platform built with **HTML5, CSS3 (design tokens + light/dark themes), Vanilla JavaScript ES Modules, and Chart.js**, designed to integrate cleanly with a Python **Flask REST API**.

---

## 1. Folder Structure

```text
frontend/
├── index.html                        # Entry point & active-session redirector
├── README.md                         # Project documentation & testing checklist
├── API_CONTRACT.md                   # Canonical Flask REST API contract
├── docs/
│   └── RESEARCH_AND_ARCHITECTURE.md  # UX/Accessibility research & architecture notes
├── pages/
│   ├── login.html                    # Multi-role sign-in & quick demo login
│   ├── register.html                 # Student registration
│   ├── student-dashboard.html        # Unified student dashboard (progressive disclosure)
│   ├── faculty-dashboard.html        # Faculty cohort heatmap, roster & CSV export
│   ├── admin-dashboard.html          # Admin fairness, bias & model confidence dashboard
│   ├── student-management.html       # Profile, attendance, marks, inline edit & audit trail
│   ├── performance.html              # Explainable risk gauge & What-If habit simulator
│   ├── resume-analyzer.html          # Resume upload/paste, ATS sub-scores & verification
│   ├── career-recommendations.html   # Career matches, readiness breakdown & stretch role
│   ├── learning-path.html            # Week-by-week roadmap, streaks, badges & re-plan
│   ├── interview-preparation.html    # Mock interview chat, rubric scoring & trend chart
│   └── admissions-assistant.html     # Grounded admissions Q&A with citations & fallback
├── css/
│   ├── variables.css                 # Spacing, typography, radii & z-index tokens
│   ├── themes.css                    # Light/dark WCAG-AA & color-blind-safe palettes
│   ├── global.css                    # Base resets, skip link & WCAG 2.2 focus rings
│   ├── layout.css                    # Sidebar, sticky topbar, grids & auth shell
│   ├── components.css                # Cards, badges, progress bars, skeletons, modals, toasts
│   ├── responsive.css                # Breakpoints for 360px, 768px, 1024px, 1440px+
│   └── modules/                      # Module-specific styles
├── js/
│   ├── config.js                     # USE_MOCK_API flag, API base URL & role permissions
│   ├── api.js                        # Centralized Flask HTTP client & mock router
│   ├── auth.js                       # Session storage, expiry watcher & route guards
│   ├── router.js                     # Shared app shell, navigation & floating assistant
│   ├── charts.js                     # Reusable Chart.js wrapper & theme redraw hook
│   ├── theme.js                      # Light/dark theme persistence
│   ├── notifications.js              # Notification bell, unread count & panel
│   ├── utils.js                      # Safe DOM builder (no innerHTML), CSV export, modals
│   ├── validators.js                 # Email, password, range & resume file validation
│   └── modules/                      # Page controllers for every module
└── mock/                             # Standard-envelope JSON datasets
```

---

## 2. How to Run Locally

Because the frontend uses **ES Modules (`type="module"`)** and `fetch()` for mock JSON loading, serve the `frontend/` directory over HTTP (do not open via `file://`):

```bash
cd frontend
python -m http.server 8000
```

Then open `http://localhost:8000` in your browser.

---

## 3. API Configuration & Mock / Live Switching

1. Open [`js/config.js`](js/config.js):
   - Set `export const USE_MOCK_API = true;` for standalone hackathon demos backed by [`mock/*.json`](mock/auth.json).
   - Set `export const USE_MOCK_API = false;` and update `CONFIG.API_BASE_URL` (default `http://127.0.0.1:5000`) to connect to your live Python Flask server.
2. You can also toggle between **Mock JSON** and **Live Flask** at runtime using the **Mode** button in the sidebar footer (stored under `edupath_use_mock_override` in `localStorage`).
3. Every response is validated against the shared envelope documented in [`API_CONTRACT.md`](API_CONTRACT.md). Whenever `source` is neither `"ml"` nor `"llm"`, the topbar displays a **Demo/Fallback Mode** indicator.

### Required Flask Backend Endpoints
See [`API_CONTRACT.md`](API_CONTRACT.md) for full request/response schemas:
- `POST /api/auth/login`, `POST /api/auth/register`, `POST /api/auth/logout`
- `GET /api/dashboard/student`, `GET /api/notifications`, `PATCH /api/notifications/:id/read`, `PATCH /api/notifications/read-all`
- `GET /api/students/profile`, `PUT /api/students/profile`
- `GET /api/performance/prediction`, `POST /api/performance/simulate`
- `POST /api/resume/analyze`
- `GET /api/career/recommendations`
- `GET /api/learning/path`, `PATCH /api/learning/tasks/:taskId`, `POST /api/learning/replan`
- `GET /api/interview/sessions`, `POST /api/interview/evaluate`
- `GET /api/admissions/starter`, `POST /api/admissions/ask`
- `GET /api/faculty/overview`, `GET /api/admin/fairness`

---

## 4. Testing Checklist

- **Authentication & Role Guards**
  - [ ] Sign in as Student, Faculty, and Admin via `pages/login.html` (or quick demo buttons).
  - [ ] Verify Student cannot access `faculty-dashboard.html` or `admin-dashboard.html` (shows `403 — Access Restricted`).
  - [ ] Verify Faculty can access `faculty-dashboard.html` but not `admin-dashboard.html`.
  - [ ] Verify logout confirmation modal works and clears session storage.
  - [ ] Verify expired session redirects cleanly to `login.html?reason=expired`.
- **Module Functional Checks**
  - [ ] **Dashboard**: 4 KPI cards render; progressive disclosure sections expand/collapse and draw overview chart.
  - [ ] **Student Management**: Inline edit validates email/hours, prompts on unsaved cancel, saves with toast, and appends to audit trail.
  - [ ] **Performance**: Risk gauge + 3 trend charts render; What-If sliders dynamically update risk score & explanation.
  - [ ] **Resume Analyzer**: Rejects invalid extensions or >5 MB files; analyzes pasted text or uploaded file and displays ATS sub-scores & claimed vs. verified tags.
  - [ ] **Career Engine**: Shows 4-pillar readiness score, trend/skill-gap charts, role rationale, and stretch career card.
  - [ ] **Learning Path**: Checkboxes recalculate progress; hours-per-week re-plan triggers API update.
  - [ ] **Interview Prep**: Submitting short (<15 char) text shows validation; valid response appends chat & updates rubric scores.
  - [ ] **Admissions Assistant**: Verified questions return citations; unknown questions return the exact unverified fallback message + admissions office contact info.
  - [ ] **Faculty & Admin**: Course/risk/search filters update roster; CSV export downloads sanitized file; Admin fairness & confidence charts render.
- **Responsive, Theme & Accessibility**
  - [ ] Test layouts at `360px`, `768px`, `1024px`, and `1440px` viewports.
  - [ ] Toggle Light / Dark mode and confirm charts redraw with updated contrast.
  - [ ] Navigate entire UI with `Tab` / `Shift+Tab` / `Enter` / `Escape` and verify dual-ring focus indicators are never obscured.
  - [ ] Toggle browser DevTools Offline mode to verify the offline banner and error recovery states.

---

## 5. Known Limitations

- In Mock Mode (`USE_MOCK_API = true`), state mutations (profile edits, completed learning tasks, notifications read status) persist in browser memory for the current page session rather than a backend database.
- Chart.js (`4.4.6`) is loaded via jsDelivr CDN; when completely offline without browser cache, charts display an accessible text summary fallback instead of failing.
- Frontend route guards protect UI navigation only; production deployments must enforce authorization on every Flask endpoint.
