# EduPath AI — REST API Contract (`API_CONTRACT.md`)

All endpoints return the standard response envelope:

```json
{
  "status": "success",
  "source": "ml | llm | rule_based | database | mock",
  "version": "1.0",
  "data": {},
  "confidence": null,
  "warnings": [],
  "error": null
}
```

> **Note:** When `source` is neither `"ml"` nor `"llm"`, the frontend displays a `"Demo/Fallback Mode"` indicator.

---

## 1. Authentication & Session (`auth.json`)
| Method | Endpoint | Request Body | Response `data` |
|---|---|---|---|
| `POST` | `/api/auth/login` | `{ email, password, role? }` | `{ user: { id, name, email, role, avatarInitials, department }, expiresAt, token? }` |
| `POST` | `/api/auth/register` | `{ name, email, password, department, semester }` | `{ user, expiresAt, token? }` |
| `POST` | `/api/auth/logout` | `{}` | `{ loggedOut: true }` |
| `GET` | `/api/auth/me` | — | `{ user, expiresAt }` |

## 2. Student Dashboard & Notifications (`dashboard.json`, `notifications.json`)
| Method | Endpoint | Request Body | Response `data` |
|---|---|---|---|
| `GET` | `/api/dashboard/student` | — | `{ summaryCards, academicOverview, careerSnapshot, learningProgress, deadlines, nextActions }` |
| `GET` | `/api/notifications` | — | `{ unreadCount, items: [{ id, type, title, message, timestamp, read, link }] }` |
| `PATCH` | `/api/notifications/:id/read` | `{ read: true }` | `{ id, read: true }` |
| `PATCH` | `/api/notifications/read-all` | `{}` | `{ updated: true }` |

## 3. Smart Student Management (`students.json`)
| Method | Endpoint | Request Body | Response `data` |
|---|---|---|---|
| `GET` | `/api/students/profile` | Query: `?search=&course=` | `{ profile, attendance, marks, enrollments, performanceHistory, auditTrail }` |
| `PUT` | `/api/students/profile` | `{ profile?, attendance?, marks? }` | `{ profile, updatedAt, auditEntry }` |

## 4. Student Performance Prediction (`performance.json`)
| Method | Endpoint | Request Body | Response `data` |
|---|---|---|---|
| `GET` | `/api/performance/prediction` | — | `{ riskScore, riskCategory, confidence, advisoryNote, strengths, factors, attendanceTrend, marksTrend, weeklyPerformance, simulatorDefaults }` |
| `POST` | `/api/performance/simulate` | `{ attendancePct, studyHoursPerWeek, assignmentCompletionPct }` | `{ simulatedRiskScore, simulatedCategory, delta, explanation, confidence }` |

## 5. AI Resume Analyzer (`resume.json`)
| Method | Endpoint | Request Body | Response `data` |
|---|---|---|---|
| `POST` | `/api/resume/analyze` | `FormData(file, targetRole)` or `{ resumeText, targetRole }` | `{ targetRole, extractedText, qualityScore, atsSubScores, matchedSkills, missingSkills, skillVerification, suggestions }` |

## 6. Career Recommendation Engine (`career.json`)
| Method | Endpoint | Request Body | Response `data` |
|---|---|---|---|
| `GET` | `/api/career/recommendations` | — | `{ readinessScore, readinessBreakdown, readinessTrend, recommendations, stretchRecommendation, skillGapMatrix }` |

## 7. Personalized Learning Path (`learning.json`)
| Method | Endpoint | Request Body | Response `data` |
|---|---|---|---|
| `GET` | `/api/learning/path` | — | `{ hoursPerWeek, overallProgressPct, streakWeeks, badges, weeks }` |
| `PATCH` | `/api/learning/tasks/:taskId` | `{ completed: boolean }` | `{ taskId, completed, overallProgressPct, streakWeeks }` |
| `POST` | `/api/learning/replan` | `{ hoursPerWeek }` | `{ hoursPerWeek, overallProgressPct, weeks }` |

## 8. AI Interview Preparation (`interview.json`)
| Method | Endpoint | Request Body | Response `data` |
|---|---|---|---|
| `GET` | `/api/interview/sessions` | — | `{ activePrompt, history, improvementTrend, sessionSummary }` |
| `POST` | `/api/interview/evaluate` | `{ questionId, role, answerText }` | `{ rubricScores: { clarity, structure, technicalAccuracy }, overallScore, feedback, followUpQuestion, modelAnswerOutline, improvements }` |

## 9. AI Admission Assistant (`admissions.json`)
| Method | Endpoint | Request Body | Response `data` |
|---|---|---|---|
| `GET` | `/api/admissions/starter` | — | `{ starterQuestions, contactInfo, history }` |
| `POST` | `/api/admissions/ask` | `{ question }` | `{ answer, grounded, citations: [{ title, urlOrSection }], contactFallback }` |

## 10. Faculty & Admin Dashboards (`faculty.json` / `admin.json`)
| Method | Endpoint | Request Body | Response `data` |
|---|---|---|---|
| `GET` | `/api/faculty/overview` | Query: `?course=&risk=&search=` | `{ kpis, riskDistribution, heatmap, students }` |
| `GET` | `/api/admin/fairness` | — | `{ kpis, modelMetrics, groupComparison, confidenceDistribution, biasAlerts }` |
