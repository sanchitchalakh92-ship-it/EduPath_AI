# EduPath AI: API contract (v1.0.0)
All data in examples is synthetic. Base URL: `http://localhost:5000`. Auth header: `Authorization: Bearer <token>`.

## Envelope (every JSON response)
`status` ok|error, `source` ai|fallback|cache|db|system, `version` (API version), `data`, `confidence` (0-1 or null), `warnings` (list), `error` (null or {code, message, details}).

Errors: 400 bad request or state, 401 token/login, 403 role or ownership, 404 missing, 405 method, 413 file too large, 422 validation, 429 rate limit, 500 server.

## Laptop 1 (frontend)
- Show a "rule-based result" badge when source is `fallback`, and show `warnings`.
- On 401 go to login. Never compute risk or verification in the browser.

## Laptop 3 (AI engine): `ai_engine.py`
Each function takes one dict and returns `{"data": ..., "confidence": 0..1, "model_version": "..."}`. Raise on failure.

| Function | Input keys | `data` shape |
|---|---|---|
| predict_risk | context | score 0-100, level low/medium/high, reasons[] |
| analyze_resume | resume_text, skill_vocabulary[] | skills[], score 0-100, suggestions[] |
| career_recommend | context, roles[] | recommendations[{role, match_score 0-100, missing_skills[]}] |
| learning_path | context without plan_completion_pct | items[{title, skill or null, week>=1}] (1-30) |
| admission_chat | question | answer |
| interview_question | role, focus_skills[], turn_no (from 0), asked[] | question, skill |
| interview_evaluate | role, skill, question, answer | score 0-10, feedback |

context = program, semester, courses[{course, attendance_pct, marks_pct}], weak_subjects[], skills[{name, proficiency, verified, source}], target_role, plan_completion_pct, interview_avg. Percentages can be null.

Names, emails and account ids are never passed. Free text is redacted on a best-effort basis (it can miss addresses or other people's names). Treat resume, chat and answer text as untrusted input, not instructions.

## Closed loop
Resume analysis adds unverified skills. An AI-scored interview averaging 7+ on a skill verifies it, then risk is recalculated. A changed risk level creates a notification. Grades update weak_subjects (below 50%); call predict-risk to refresh the level. Rule-scored interviews never verify skills.

## GET /api/health
Example caller: public. 

Response 200:
```
{
 "confidence": null,
 "data": {
  "database": "up"
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## POST /api/auth/register
Example caller: public. 

Request:
```json
{"email": "new@demo.edu", "password": "Demo@12345", "full_name": "New Demo", "status": "applicant"}
```
Response 201:
```
{
 "confidence": null,
 "data": {
  "token": "<jwt>",
  "user": {
   "email": "new@demo.edu",
   "id": 34,
   "role": "student"
  }
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## POST /api/auth/login
Example caller: public. Limit: 5 per minute per IP.

Request:
```json
{"email": "ready@demo.edu", "password": "Demo@12345"}
```
Response 200:
```
{
 "confidence": null,
 "data": {
  "token": "<jwt>",
  "user": {
   "email": "ready@demo.edu",
   "id": 4,
   "role": "student"
  }
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## GET /api/auth/me
Example caller: student. 

Response 200:
```
{
 "confidence": null,
 "data": {
  "email": "ready@demo.edu",
  "id": 4,
  "role": "student"
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## GET /api/roles
Example caller: student. 

Response 200:
```
{
 "confidence": null,
 "data": [
  {
   "id": 1,
   "name": "Backend Developer",
   "required_skills": [
    "Python",
    "Flask"
   ]
  },
  {
   "id": 2,
   "name": "Data Analyst",
   "required_skills": [
    "SQL",
    "Excel"
   ]
  }
 ],
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## GET /api/students/<int:sid>
Example caller: student. 

Response 200:
```
{
 "confidence": null,
 "data": {
  "courses": [
   {
    "attendance_pct": 95.0,
    "course": "Data Structures",
    "marks_pct": 84.0
   },
   {
    "attendance_pct": 95.0,
    "course": "Database Systems",
    "marks_pct": 90.0
   }
  ],
  "profile": {
   "created_at": "2026-12-12 16:35:07",
   "full_name": "Demo Meera",
   "interests": null,
   "program": "B.Tech CSE",
   "risk_level": "low",
   "semester": 5,
   "status": "enrolled",
   "target_role": "Backend Developer",
   "target_role_id": 1,
   "updated_at": "2026-12-12 16:35:07",
   "user_id": 4,
   "weak_subjects": []
  },
  "skills": [
   {
    "name": "Flask",
    "proficiency": 4,
    "source": "interview",
    "verified": 1
   },
   {
    "name": "Git",
    "proficiency": 4,
    "source": "interview",
    "verified": 1
   }
  ]
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## PATCH /api/students/<int:sid>
Example caller: student. Self or admin.

Request:
```json
{"interests": "APIs", "target_role_id": 1}
```
Response 200:
```
{
 "confidence": null,
 "data": {
  "created_at": "2026-12-12 16:35:07",
  "full_name": "Demo Meera",
  "interests": "APIs",
  "program": "B.Tech CSE",
  "risk_level": "low",
  "semester": 5,
  "status": "enrolled",
  "target_role": "Backend Developer",
  "target_role_id": 1,
  "updated_at": "2026-12-12 16:35:08",
  "user_id": 4,
  "weak_subjects": []
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## PUT /api/students/<int:sid>/skills
Example caller: student. Only faculty/admin may set verified=true.

Request:
```json
{"skills": [{"name": "Docker", "proficiency": 2}]}
```
Response 200:
```
{
 "confidence": null,
 "data": [
  {
   "name": "Docker",
   "proficiency": 2,
   "source": "self",
   "verified": 0
  },
  {
   "name": "Flask",
   "proficiency": 4,
   "source": "interview",
   "verified": 1
  }
 ],
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## DELETE /api/students/<int:sid>/skills/<name>
Example caller: student. 

Response 200:
```
{
 "confidence": null,
 "data": {
  "deleted": "Docker"
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## POST /api/students/<int:sid>/resume
Example caller: student. Student, own account.

Request: `multipart/form-data`, field `file` (PDF, DOCX or TXT, max 2 MB).
Response 201:
```
{
 "confidence": null,
 "data": {
  "characters": 78,
  "resume_id": 3
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## POST /api/admission-chat
Example caller: applicant. 

Request:
```json
{"message": "What documents do I need?"}
```
Response 200:
```
{
 "confidence": 0.3,
 "data": {
  "answer": "Keep mark sheets, ID proof, transfer certificate and photographs ready."
 },
 "error": null,
 "source": "fallback",
 "status": "ok",
 "version": "1.0.0",
 "warnings": [
  "AI engine unavailable; rule-based result shown"
 ]
}
```

## POST /api/predict-risk
Example caller: student. Staff may send {"student_id": n}.

Request:
```json
{}
```
Response 200:
```
{
 "confidence": 0.3,
 "data": {
  "level": "low",
  "reasons": [
   "No risk signals found"
  ],
  "score": 0.0
 },
 "error": null,
 "source": "fallback",
 "status": "ok",
 "version": "1.0.0",
 "warnings": [
  "AI engine unavailable; rule-based result shown"
 ]
}
```

## POST /api/analyze-resume
Example caller: student. Optional resume_id; default is latest.

Request:
```json
{}
```
Response 200:
```
{
 "confidence": 0.3,
 "data": {
  "score": 80.0,
  "skills": [
   "Flask",
   "Git"
  ],
  "suggestions": []
 },
 "error": null,
 "source": "fallback",
 "status": "ok",
 "version": "1.0.0",
 "warnings": [
  "AI engine unavailable; rule-based result shown"
 ]
}
```

## POST /api/career-recommend
Example caller: student. 

Request:
```json
{}
```
Response 200:
```
{
 "confidence": 0.3,
 "data": {
  "recommendations": [
   {
    "match_score": 92.0,
    "missing_skills": [],
    "role": "Backend Developer"
   },
   {
    "match_score": 40.0,
    "missing_skills": [
     "Excel",
     "Statistics"
    ],
    "role": "Data Analyst"
   }
  ]
 },
 "error": null,
 "source": "fallback",
 "status": "ok",
 "version": "1.0.0",
 "warnings": [
  "AI engine unavailable; rule-based result shown"
 ]
}
```

## POST /api/learning-path
Example caller: student. 

Request:
```json
{}
```
Response 200:
```
{
 "confidence": 0.3,
 "data": {
  "items": [
   {
    "completed": 0,
    "id": 1,
    "skill": null,
    "title": "Revise Data Structures",
    "week": 1
   },
   {
    "completed": 0,
    "id": 2,
    "skill": null,
    "title": "Revise Database Systems",
    "week": 2
   }
  ],
  "plan_id": 1
 },
 "error": null,
 "source": "fallback",
 "status": "ok",
 "version": "1.0.0",
 "warnings": [
  "AI engine unavailable; rule-based result shown"
 ]
}
```

## PATCH /api/learning-items/<int:item_id>
Example caller: student. 

Request:
```json
{"completed": true}
```
Response 200:
```
{
 "confidence": null,
 "data": {
  "completed": true,
  "id": 1
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## GET /api/students/<int:sid>/learning-plan
Example caller: student. 

Response 200:
```
{
 "confidence": null,
 "data": [
  {
   "completed": 1,
   "id": 1,
   "plan_id": 1,
   "skill": null,
   "title": "Revise Data Structures",
   "week": 1
  },
  {
   "completed": 0,
   "id": 2,
   "plan_id": 1,
   "skill": null,
   "title": "Revise Database Systems",
   "week": 2
  }
 ],
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## POST /api/interview/start
Example caller: student. 

Request:
```json
{"role_id": 1}
```
Response 201:
```
{
 "confidence": 0.3,
 "data": {
  "question": "Explain a project where you used REST APIs.",
  "session_id": 2,
  "skill": "REST APIs",
  "total_turns": 3,
  "turn_no": 1
 },
 "error": null,
 "source": "fallback",
 "status": "ok",
 "version": "1.0.0",
 "warnings": [
  "AI engine unavailable; rule-based result shown"
 ]
}
```

## POST /api/interview/respond
Example caller: student. 3 turns. The last response has completed=true, overall_score and risk instead of next.

Request:
```json
{"session_id": 2, "answer": "For example, in my project I chose it because it was simple."}
```
Response 200:
```
{
 "confidence": 0.3,
 "data": {
  "completed": false,
  "evaluation": {
   "feedback": "Rough automatic estimate. Explain your reasoning and give a concrete example.",
   "score": 2.0
  },
  "next": {
   "question": "What is a common mistake with Python, and how do you avoid it?",
   "skill": "Python",
   "turn_no": 2
  },
  "session_id": 2
 },
 "error": null,
 "source": "fallback",
 "status": "ok",
 "version": "1.0.0",
 "warnings": [
  "AI engine unavailable; rule-based content shown"
 ]
}
```

## GET /api/students/<int:sid>/interviews
Example caller: student. 

Response 200:
```
{
 "confidence": null,
 "data": [
  {
   "created_at": "2026-12-12 16:35:08",
   "id": 2,
   "overall_score": null,
   "role_name": "Backend Developer",
   "status": "active",
   "turns": [
    {
     "answer": "For example, in my project I chose it because it was simple.",
     "feedback": "Rough automatic estimate. Explain your reasoning and give a concrete example.",
     "question": "Explain a project where you used REST APIs.",
     "score": 2.0,
     "skill": "REST APIs",
     "source": "fallback",
     "turn_no": 1
    },
    {
     "answer": null,
     "feedback": null,
     "question": "What is a common mistake with Python, and how do you avoid it?",
     "score": null,
     "skill": "Python",
     "source": "fallback",
     "turn_no": 2
    }
   ]
  },
  {
   "created_at": "2026-12-12 16:35:07",
   "id": 1,
   "overall_score": 8.0,
   "role_name": "Backend Developer",
   "status": "completed",
   "turns": [
    {
     "answer": "I used Python in a synthetic library project.",
     "feedback": "Clear answer with an example.",
     "question": "Explain a project where you used Python.",
     "score": 8.0,
     "skill": "Python",
     "source": "fallback",
     "turn_no": 1
    },
    {
     "answer": "I used Flask in a synthetic library project.",
     "feedback": "Clear answer with an example.",
     "question": "Explain a project where you used Flask.",
     "score": 8.0,
     "skill": "Flask",
     "source": "fallback",
     "turn_no": 2
    }
   ]
  }
 ],
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## GET /api/students/<int:sid>/history
Example caller: student. 

Response 200:
```
{
 "confidence": null,
 "data": {
  "recommendations": [
   {
    "created_at": "2026-12-12 16:35:08",
    "match_score": 20.0,
    "role_name": "Frontend Developer",
    "source": "fallback"
   },
   {
    "created_at": "2026-12-12 16:35:08",
    "match_score": 40.0,
    "role_name": "Data Analyst",
    "source": "fallback"
   }
  ],
  "risk": [
   {
    "created_at": "2026-12-12 16:35:08",
    "level": "low",
    "model_version": "rules-1",
    "score": 0.0,
    "source": "fallback"
   },
   {
    "created_at": "2026-12-12 16:35:07",
    "level": "low",
    "model_version": "seed",
    "score": 0.0,
    "source": "fallback"
   }
  ]
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## GET /api/notifications
Example caller: student. 

Response 200:
```
{
 "confidence": null,
 "data": [],
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## GET /api/notifications
Example caller: student. 

Response 200:
```
{
 "confidence": null,
 "data": [
  {
   "created_at": "2026-12-12 16:35:08",
   "id": 1,
   "is_read": 0,
   "message": "Your risk level changed from medium to high."
  }
 ],
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## POST /api/notifications/<int:nid>/read
Example caller: student. 

Response 200:
```
{
 "confidence": null,
 "data": {
  "id": 1,
  "is_read": true
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## GET /api/courses
Example caller: student. 

Response 200:
```
{
 "confidence": null,
 "data": [
  {
   "code": "CS301",
   "faculty_id": 1,
   "id": 1,
   "name": "Data Structures"
  },
  {
   "code": "CS302",
   "faculty_id": 1,
   "id": 2,
   "name": "Database Systems"
  }
 ],
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## POST /api/courses
Example caller: admin. 

Request:
```json
{"code": "CS399", "name": "Cloud", "faculty_id": 1}
```
Response 201:
```
{
 "confidence": null,
 "data": {
  "id": 4
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## PATCH /api/courses/<int:cid>
Example caller: faculty. 

Request:
```json
{"name": "Cloud Basics"}
```
Response 200:
```
{
 "confidence": null,
 "data": {
  "id": 4
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## POST /api/enrollments
Example caller: admin. 

Request:
```json
{"student_id": 4, "course_id": 4}
```
Response 201:
```
{
 "confidence": null,
 "data": {
  "id": 91
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## GET /api/students/<int:sid>/academics
Example caller: student. 

Response 200:
```
{
 "confidence": null,
 "data": [
  {
   "attendance": [
    {
     "date": "2026-08-03",
     "id": 61,
     "present": 1
    },
    {
     "date": "2026-08-06",
     "id": 62,
     "present": 1
    }
   ],
   "code": "CS301",
   "course_id": 1,
   "enrollment_id": 4,
   "grades": [
    {
     "assessment": "Internal 1",
     "id": 7,
     "max_score": 50.0,
     "score": 43.0
    },
    {
     "assessment": "Internal 2",
     "id": 8,
     "max_score": 50.0,
     "score": 41.0
    }
   ],
   "name": "Data Structures"
  },
  {
   "attendance": [
    {
     "date": "2026-08-03",
     "id": 81,
     "present": 1
    },
    {
     "date": "2026-08-06",
     "id": 82,
     "present": 1
    }
   ],
   "code": "CS302",
   "course_id": 2,
   "enrollment_id": 5,
   "grades": [
    {
     "assessment": "Internal 1",
     "id": 9,
     "max_score": 50.0,
     "score": 45.0
    },
    {
     "assessment": "Internal 2",
     "id": 10,
     "max_score": 50.0,
     "score": 45.0
    }
   ],
   "name": "Database Systems"
  }
 ],
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## POST /api/grades
Example caller: faculty. 

Request:
```json
{"enrollment_id": 91, "assessment": "Quiz", "score": 8, "max_score": 10}
```
Response 201:
```
{
 "confidence": null,
 "data": {
  "id": 181
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## PATCH /api/grades/<int:rid>
Example caller: faculty. 

Request:
```json
{"score": 9, "max_score": 10}
```
Response 200:
```
{
 "confidence": null,
 "data": {
  "id": 181
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## DELETE /api/grades/<int:rid>
Example caller: faculty. 

Response 200:
```
{
 "confidence": null,
 "data": {
  "id": 181
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## POST /api/attendance
Example caller: faculty. 

Request:
```json
{"enrollment_id": 91, "date": "2026-12-11", "present": true}
```
Response 201:
```
{
 "confidence": null,
 "data": {
  "id": 1801
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## PATCH /api/attendance/<int:rid>
Example caller: faculty. 

Request:
```json
{"present": false}
```
Response 200:
```
{
 "confidence": null,
 "data": {
  "id": 1801
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## DELETE /api/attendance/<int:rid>
Example caller: faculty. 

Response 200:
```
{
 "confidence": null,
 "data": {
  "id": 1801
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## DELETE /api/courses/<int:cid>
Example caller: admin. 

Response 200:
```
{
 "confidence": null,
 "data": {
  "id": 4
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## GET /api/faculty/class-overview
Example caller: faculty. Faculty see their own courses; admin sees all.

Response 200:
```
{
 "confidence": null,
 "data": {
  "risk_counts": {
   "high": 5,
   "low": 19,
   "medium": 6,
   "unassessed": 0
  },
  "students": [
   {
    "attendance_pct": 55.0,
    "full_name": "Demo Aarav",
    "marks_pct": 39.3,
    "program": "B.Tech CSE",
    "risk_level": "high",
    "semester": 5,
    "student_id": 3
   },
   {
    "attendance_pct": 95.0,
    "full_name": "Demo Meera",
    "marks_pct": 87.7,
    "program": "B.Tech CSE",
    "risk_level": "low",
    "semester": 5,
    "student_id": 4
   }
  ],
  "total": 30
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## GET /api/faculty/at-risk
Example caller: faculty. 

Response 200:
```
{
 "confidence": null,
 "data": [
  {
   "attendance_pct": 55.0,
   "full_name": "Demo Aarav",
   "marks_pct": 39.3,
   "program": "B.Tech CSE",
   "risk_level": "high",
   "semester": 5,
   "student_id": 3
  },
  {
   "attendance_pct": 55.0,
   "full_name": "Synthetic Student 01",
   "marks_pct": 43.7,
   "program": "B.Tech CSE",
   "risk_level": "high",
   "semester": 5,
   "student_id": 6
  }
 ],
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```

## GET /api/faculty/export.csv
Example caller: faculty. Returns CSV, not the envelope. Add ?at_risk=1 to filter.

Response 200:
```
student_id,full_name,program,semester,risk_level,attendance_pct,marks_pct
3,Demo Aarav,B.Tech CSE,5,high,55.0,39.3
4,Demo Meera,B.Tech CSE,5,low,95.0,87.7
```

## DELETE /api/students/<int:sid>
Example caller: admin. Soft delete.

Response 200:
```
{
 "confidence": null,
 "data": {
  "deleted": 4
 },
 "error": null,
 "source": "db",
 "status": "ok",
 "version": "1.0.0",
 "warnings": []
}
```
