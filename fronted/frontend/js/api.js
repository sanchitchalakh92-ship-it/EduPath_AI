/**
 * EduPath AI — Centralized Flask REST API Client with Mock/Live Switching
 */
import { CONFIG, isMockModeEnabled } from "./config.js";

export class ApiError extends Error {
  constructor(status, message, details = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.details = details;
  }
}

let lastObservedSource = isMockModeEnabled() ? "mock" : "database";

export function getLastApiSource() {
  return lastObservedSource;
}

function updateSourceIndicator(source) {
  lastObservedSource = source || "mock";
  window.dispatchEvent(
    new CustomEvent("edupath:api-source", {
      detail: {
        source: lastObservedSource,
        isLiveAi: lastObservedSource === "ml" || lastObservedSource === "llm"
      }
    })
  );
}

function getStoredSessionToken() {
  try {
    const raw = sessionStorage.getItem(CONFIG.SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed?.token || null;
  } catch {
    return null;
  }
}

function resolvePageUrl(filename) {
  return new URL(`../pages/${filename}`, import.meta.url).href;
}

function validateEnvelope(payload) {
  if (!payload || typeof payload !== "object" || !("status" in payload) || !("data" in payload)) {
    throw new ApiError(500, "Invalid API response envelope.");
  }
  if (payload.status === "error") {
    const errMsg =
      typeof payload.error === "string"
        ? payload.error
        : payload.error?.message || "The server reported an error.";
    throw new ApiError(400, errMsg, payload);
  }
  return {
    status: payload.status,
    source: payload.source || "mock",
    version: payload.version || "1.0",
    data: payload.data,
    confidence: payload.confidence ?? null,
    warnings: Array.isArray(payload.warnings) ? payload.warnings : [],
    error: payload.error ?? null
  };
}

async function loadMockFile(filename) {
  const url = new URL(`../mock/${filename}`, import.meta.url).href;
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) {
    throw new ApiError(res.status, `Unable to load mock dataset: ${filename}`);
  }
  return res.json();
}

/**
 * Simulated mock REST router backed strictly by JSON files in /mock/.
 * Tagged with source: "mock" so Demo/Fallback Mode indicator is always shown.
 */
async function handleMockRequest(endpoint, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const body = options.body && !(options.body instanceof FormData) ? JSON.parse(options.body) : options.body;
  const [pathOnly, queryStr] = endpoint.split("?");
  const params = new URLSearchParams(queryStr || "");

  // Simulate slight network latency for realistic skeleton testing
  await new Promise((r) => setTimeout(r, 140));

  let payload;

  if (pathOnly === "/api/auth/login" && method === "POST") {
    const authJson = await loadMockFile("auth.json");
    const users = authJson.data.users || [];
    const email = String(body?.email || "").trim().toLowerCase();
    const roleHint = body?.role;
    const matched =
      users.find((u) => u.email.toLowerCase() === email) ||
      users.find((u) => u.role === roleHint) ||
      users[0];
    if (!matched) {
      throw new ApiError(401, "Invalid credentials.");
    }
    const expiresAt = new Date(Date.now() + 2 * 60 * 60 * 1000).toISOString();
    payload = {
      ...authJson,
      data: { user: matched, expiresAt, token: `mock-jwt-${matched.role}-${Date.now()}` }
    };
  } else if (pathOnly === "/api/auth/register" && method === "POST") {
    const authJson = await loadMockFile("auth.json");
    const expiresAt = new Date(Date.now() + 2 * 60 * 60 * 1000).toISOString();
    const newUser = {
      id: `STU-${Math.floor(1000 + Math.random() * 9000)}`,
      name: body?.name || "New Student",
      email: body?.email || "student@edupath.edu",
      role: "student",
      department: body?.department || "Computer Science",
      semester: Number(body?.semester || 4),
      avatarInitials: String(body?.name || "NS")
        .split(" ")
        .map((p) => p[0])
        .join("")
        .slice(0, 2)
        .toUpperCase()
    };
    payload = {
      ...authJson,
      data: { user: newUser, expiresAt, token: `mock-jwt-student-${Date.now()}` }
    };
  } else if (pathOnly === "/api/auth/logout") {
    payload = { status: "success", source: "mock", version: "1.0", data: { loggedOut: true }, confidence: null, warnings: [], error: null };
  } else if (pathOnly === "/api/dashboard/student") {
    payload = await loadMockFile("dashboard.json");
  } else if (pathOnly === "/api/notifications") {
    payload = await loadMockFile("notifications.json");
  } else if (pathOnly.startsWith("/api/notifications/") && method === "PATCH") {
    const notifJson = await loadMockFile("notifications.json");
    payload = { ...notifJson, data: { updated: true } };
  } else if (pathOnly === "/api/students/profile") {
    const studentsJson = await loadMockFile("students.json");
    if (method === "PUT") {
      const updated = {
        ...studentsJson.data,
        profile: { ...studentsJson.data.profile, ...(body?.profile || {}) },
        auditTrail: [
          {
            timestamp: new Date().toISOString(),
            actor: "Student / Advisor (Demo)",
            field: body?.auditField || "Profile & Academic Records",
            summary: body?.auditSummary || "Updated record fields"
          },
          ...studentsJson.data.auditTrail
        ]
      };
      payload = { ...studentsJson, data: updated };
    } else {
      payload = studentsJson;
    }
  } else if (pathOnly === "/api/performance/prediction") {
    payload = await loadMockFile("performance.json");
  } else if (pathOnly === "/api/performance/simulate" && method === "POST") {
    const perfJson = await loadMockFile("performance.json");
    const att = Number(body?.attendancePct ?? 82);
    const hrs = Number(body?.studyHoursPerWeek ?? 14);
    const assign = Number(body?.assignmentCompletionPct ?? 85);
    const scenarios = perfJson.data.mockSimulations || [];
    // Lookup closest precomputed mock scenario from JSON (no ML model in frontend)
    const composite = att * 0.4 + assign * 0.4 + Math.min(hrs, 30) * 0.67;
    let tier = scenarios[1] || { simulatedRiskScore: 34, simulatedCategory: "Moderate", explanation: "Demo scenario response." };
    if (composite >= 82) tier = scenarios[0] || tier;
    else if (composite < 62) tier = scenarios[2] || tier;
    payload = {
      ...perfJson,
      data: {
        simulatedRiskScore: tier.simulatedRiskScore,
        simulatedCategory: tier.simulatedCategory,
        delta: tier.simulatedRiskScore - perfJson.data.riskScore,
        explanation: `${tier.explanation} (Inputs: ${att}% attendance, ${hrs} hrs/wk study, ${assign}% assignments)`,
        confidence: perfJson.confidence
      }
    };
  } else if (pathOnly === "/api/resume/analyze" && method === "POST") {
    const resumeJson = await loadMockFile("resume.json");
    const targetRole = body instanceof FormData ? body.get("targetRole") : body?.targetRole;
    const rawText = body instanceof FormData ? "" : body?.resumeText;
    const roleVariant = resumeJson.data.rolePresets?.[targetRole] || null;
    payload = {
      ...resumeJson,
      data: {
        ...resumeJson.data,
        targetRole: targetRole || resumeJson.data.targetRole,
        extractedText: rawText && rawText.trim().length > 20 ? rawText.trim() : resumeJson.data.extractedText,
        ...(roleVariant || {})
      }
    };
  } else if (pathOnly === "/api/career/recommendations") {
    payload = await loadMockFile("career.json");
  } else if (pathOnly === "/api/learning/path") {
    payload = await loadMockFile("learning.json");
  } else if (pathOnly.startsWith("/api/learning/tasks/") && method === "PATCH") {
    const learningJson = await loadMockFile("learning.json");
    payload = { ...learningJson, data: { updated: true, completed: Boolean(body?.completed) } };
  } else if (pathOnly === "/api/learning/replan" && method === "POST") {
    const learningJson = await loadMockFile("learning.json");
    const hours = Number(body?.hoursPerWeek || 8);
    payload = {
      ...learningJson,
      data: {
        ...learningJson.data,
        hoursPerWeek: hours,
        replannedNote: `Schedule balanced for ${hours} hours/week (Mock preview).`
      }
    };
  } else if (pathOnly === "/api/interview/sessions") {
    payload = await loadMockFile("interview.json");
  } else if (pathOnly === "/api/interview/evaluate" && method === "POST") {
    const intJson = await loadMockFile("interview.json");
    const lengthScore = Math.min(92, Math.max(58, Math.round(55 + String(body?.answerText || "").trim().length / 8)));
    payload = {
      ...intJson,
      data: {
        ...intJson.data.sampleEvaluation,
        overallScore: lengthScore,
        rubricScores: {
          clarity: Math.min(95, lengthScore + 3),
          structure: Math.max(55, lengthScore - 2),
          technicalAccuracy: lengthScore
        }
      }
    };
  } else if (pathOnly === "/api/admissions/starter") {
    payload = await loadMockFile("admissions.json");
  } else if (pathOnly === "/api/admissions/ask" && method === "POST") {
    const admJson = await loadMockFile("admissions.json");
    const q = String(body?.question || "").toLowerCase();
    const faq = (admJson.data.knowledgeBase || []).find((entry) =>
      entry.keywords.some((kw) => q.includes(kw.toLowerCase()))
    );
    if (faq) {
      payload = {
        ...admJson,
        data: {
          answer: faq.answer,
          grounded: true,
          citations: faq.citations,
          contactFallback: admJson.data.contactInfo
        }
      };
    } else {
      payload = {
        ...admJson,
        data: {
          answer: "I don't have enough verified information to answer this question. Please contact the admissions office.",
          grounded: false,
          citations: [],
          contactFallback: admJson.data.contactInfo
        }
      };
    }
  } else if (pathOnly === "/api/faculty/overview") {
    const studentsJson = await loadMockFile("students.json");
    const facultyData = studentsJson.data.facultyOverview;
    const courseFilter = params.get("course") || "";
    const riskFilter = params.get("risk") || "";
    const search = (params.get("search") || "").toLowerCase();
    const filtered = facultyData.students.filter((s) => {
      const okCourse = !courseFilter || s.course === courseFilter;
      const okRisk = !riskFilter || s.riskCategory.toLowerCase() === riskFilter.toLowerCase();
      const okSearch = !search || s.name.toLowerCase().includes(search) || s.id.toLowerCase().includes(search);
      return okCourse && okRisk && okSearch;
    });
    payload = { ...studentsJson, data: { ...facultyData, students: filtered } };
  } else if (pathOnly === "/api/admin/fairness") {
    const studentsJson = await loadMockFile("students.json");
    payload = { ...studentsJson, data: studentsJson.data.adminFairness };
  } else {
    throw new ApiError(404, `Mock endpoint not implemented: ${method} ${pathOnly}`);
  }

  const envelope = validateEnvelope(payload);
  updateSourceIndicator(envelope.source);
  return envelope;
}

/**
 * Centralized API request function.
 */
export async function apiRequest(endpoint, options = {}) {
  if (!navigator.onLine) {
    throw new ApiError(0, "You appear to be offline. Reconnect to the network and try again.");
  }

  if (isMockModeEnabled()) {
    return handleMockRequest(endpoint, options);
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), options.timeoutMs || CONFIG.REQUEST_TIMEOUT_MS);

  const isFormData = options.body instanceof FormData;
  const headers = new Headers(options.headers || {});
  if (!isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const token = getStoredSessionToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  try {
    const res = await fetch(`${CONFIG.API_BASE_URL}${endpoint}`, {
      method: options.method || "GET",
      headers,
      body: options.body,
      credentials: "include",
      signal: controller.signal
    });

    if (res.status === 401) {
      sessionStorage.removeItem(CONFIG.SESSION_KEY);
      if (!window.location.pathname.endsWith("login.html")) {
        window.location.href = `${resolvePageUrl("login.html")}?reason=expired`;
      }
      throw new ApiError(401, "Your session has expired. Please sign in again.");
    }

    if (res.status === 403) {
      throw new ApiError(403, "You do not have permission to access this resource.");
    }

    const json = await res.json().catch(() => null);
    if (!res.ok) {
      const errMsg =
        typeof json?.error === "string"
          ? json.error
          : json?.error?.message || `Request failed with status ${res.status}`;
      throw new ApiError(res.status, errMsg, json);
    }

    const envelope = validateEnvelope(json);
    updateSourceIndicator(envelope.source);
    return envelope;
  } catch (err) {
    if (err.name === "AbortError") {
      throw new ApiError(408, "The request timed out. Please verify the Flask backend is running.");
    }
    if (err instanceof ApiError) throw err;
    throw new ApiError(0, err.message || "Network error while contacting the backend.");
  } finally {
    clearTimeout(timeout);
  }
}
