/**
 * EduPath AI — Central Frontend Configuration
 * Switch USE_MOCK_API to false when connecting to the live Python Flask REST API.
 */
export const USE_MOCK_API = false;

export const CONFIG = {
  APP_NAME: "EduPath AI",
  API_BASE_URL: "http://127.0.0.1:5000",
  REQUEST_TIMEOUT_MS: 15000,
  SESSION_KEY: "edupath_session_v1",
  THEME_KEY: "edupath_theme_v1",
  MOCK_OVERRIDE_KEY: "edupath_use_mock_override",
  MAX_RESUME_BYTES: 5 * 1024 * 1024, // 5 MB
  ALLOWED_RESUME_EXTENSIONS: [".pdf", ".doc", ".docx", ".txt"],
  LOW_CONFIDENCE_THRESHOLD: 0.7
};

export const ROLE_HOME = {
  student: "student-dashboard.html",
  faculty: "faculty-dashboard.html",
  admin: "admin-dashboard.html"
};

export const ROUTE_PERMISSIONS = {
  "student-dashboard.html": ["student"],
  "student-management.html": ["student", "faculty", "admin"],
  "performance.html": ["student", "faculty", "admin"],
  "resume-analyzer.html": ["student"],
  "career-recommendations.html": ["student"],
  "learning-path.html": ["student"],
  "interview-preparation.html": ["student"],
  "admissions-assistant.html": ["student", "faculty", "admin"],
  "faculty-dashboard.html": ["faculty", "admin"],
  "admin-dashboard.html": ["admin"]
};

export function isMockModeEnabled() {
  try {
    const override = localStorage.getItem(CONFIG.MOCK_OVERRIDE_KEY);
    if (override === "true") return true;
    if (override === "false") return false;
  } catch {
    // Ignore storage access errors
  }
  return USE_MOCK_API;
}
