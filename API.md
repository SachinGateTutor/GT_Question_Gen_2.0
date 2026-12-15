# API Reference — GT Question Generator 2.0

Complete HTTP API reference for the Python Flask service (`app/main.py`).

- **Default Local Base URL**: `http://localhost:5000`
- **Interactive Swagger UI**: `http://localhost:5000/api-docs`
- **OpenAPI 2.0 JSON Spec**: `http://localhost:5000/apispec.json`

---

## Authentication

All `/api/*` endpoints **except `/api/health`** are protected by `@token_required` (`app/main.py:242-264`).

### Header Format
```http
Authorization: Bearer <HS256_JWT_TOKEN>
```
*(Raw `<HS256_JWT_TOKEN>` without the `Bearer ` prefix is also accepted by `verify_jwt_signature()`.)*

### Token Validation Details
- **Algorithm**: `HS256` (`PyJWT`).
- **Signing Secret**: `JWT_SECRET` environment variable (falls back to `SECRET_KEY`).
- **Validated Claims**: Signature and `exp` (expiration). `iss` and `aud` are not validated.
- **Claims Read by Endpoints**:
  - `sub` -> `user_id`
  - `user_type_id` / `userTypeId` / `UserTypeID` / `UserTypeId` / `usertypeid` -> `user_type_id` (used to set `.NET` `counter`)
  - `stream_id` / `streamId` / `StreamID` / `StreamId` -> fallback `stream_id`

### Auth Error Responses (`401 Unauthorized`)
```json
{
  "success": false,
  "error": "Unauthorized: Authorization token is missing."
}
```
```json
{
  "success": false,
  "error": "Unauthorized: Invalid, expired, or tampered token."
}
```

### Public (Unauthenticated) Routes
- `GET /` — Serves `index.html`.
- `GET /<path:filename>` — Serves static files (`static/images/*`, `review.html`, `admin.html`, `config.js`, etc.; blocks dotfiles and `api`/`api-docs`/`apispec.json`/`flasgger_static` prefixes).
- `GET /api/health` — Service & `.NET` backend health check.
- `GET /api-docs`, `GET /apispec.json`, `GET /flasgger_static/*` — Swagger UI and assets.

---

## Endpoint Inventory (All 27 Routes)

| # | Method(s) | Path | Auth | Backend Store |
| :---: | :--- | :--- | :---: | :--- |
| 1 | `GET` | `/` | Public | Static file |
| 2 | `GET` | `/<path:filename>` | Public | Static file |
| 3 | `POST` | `/api/generate` | JWT | Local SQL Server (`db_service`) |
| 4 | `POST` | `/api/generate_cdq` | JWT | Local SQL Server (`db_service`) |
| 5 | `POST` | `/api/generate-question` | JWT | `.NET` Backend (`net_backend_service`) |
| 6 | `POST` | `/api/analyze-topic` | JWT | `.NET` Backend + OpenAI |
| 7 | `POST` | `/api/generate-random` | JWT | `.NET` Backend (background thread) |
| 8 | `GET` | `/api/generation-progress/<generation_id>` | JWT | In-memory `active_generations` |
| 9 | `POST` | `/api/stop-generation/<generation_id>` | JWT | In-memory `active_generations` |
| 10 | `GET` | `/api/courses` | JWT | Local SQL Server |
| 11 | `GET` | `/api/streams/<int:course_id>` | JWT | Local SQL Server |
| 12 | `GET` | `/api/subjects` | JWT | Local SQL Server |
| 13 | `GET` | `/api/topics/<int:subject_id>` | JWT | Local SQL Server |
| 14 | `GET` | `/api/reference/<table_name>` | JWT | Local SQL Server |
| 15 | `GET` | `/api/questions` | JWT | Local SQL Server |
| 16 | `POST` | `/api/questions/<int:question_id>/status` | JWT | Local SQL Server |
| 17 | `POST` | `/api/explain-question` | JWT | OpenAI (`ai_explanation_service`) |
| 18 | `GET`, `POST` | `/api/admin/courses` | JWT | Local SQL Server |
| 19 | `PUT`, `DELETE` | `/api/admin/courses/<int:course_id>` | JWT | Local SQL Server |
| 20 | `GET`, `POST` | `/api/admin/streams` | JWT | Local SQL Server |
| 21 | `PUT`, `DELETE` | `/api/admin/streams/<int:stream_id>` | JWT | Local SQL Server |
| 22 | `GET`, `POST` | `/api/admin/subjects` | JWT | Local SQL Server |
| 23 | `PUT`, `DELETE` | `/api/admin/subjects/<int:subject_id>` | JWT | Local SQL Server |
| 24 | `GET`, `POST` | `/api/admin/topics` | JWT | Local SQL Server |
| 25 | `PUT`, `DELETE` | `/api/admin/topics/<int:topic_id>` | JWT | Local SQL Server |
| 26 | `GET` | `/api/health` | Public | Python + `.NET` probe |
| 27 | `GET` | `/api/generation-status/<generation_id>` | JWT | `.NET` Backend |

---

## 1. Question Generation Endpoints

### `POST /api/generate-question` (Primary `.NET` Hybrid Endpoint)
Looks up subject, topic, and stream metadata from the `.NET` backend, generates 1 MCQ (with optional diagram), and persists the result to `.NET` (`POST /api/question-master` -> `POST /api/mcq/add`).

**Request Body (`application/json`)**:
```json
{
  "generation_id": 1001,
  "subject_id": 12,
  "topic_id": 45,
  "stream_id": 3,
  "section_id": 1,
  "question_type_id": 1,
  "bloom_level_id": 2,
  "difficulty_level_id": 2,
  "marks": 1,
  "generation_prompt": "",
  "requires_diagram": false,
  "is_aptitude": false,
  "group_id": null
}
```
- **Required fields**: `generation_id`, `subject_id`, `topic_id`.
- **Accepted camelCase aliases**: `isAptitude`, `groupId`, `sectionId`.

**Response (`200 OK`)**:
```json
{
  "success": true,
  "error_message": null,
  "data": {
    "question_id": 9876,
    "question_text": "...",
    "options": ["Option A", "Option B", "Option C", "Option D"],
    "correct_answer": "B",
    "explanation": "...",
    "diagram_image_url": "/static/images/schemdraw_a1b2c3d4.png",
    "library_used": "schemdraw"
  }
}
```
> **Contract Quirk**: If question generation succeeds but `.NET` storage fails, this endpoint currently returns HTTP `200` with `"success": false` and `"error_message"` populated (`app/main.py:2639-2646`).

---

### `POST /api/generate` (Direct SQL Server MCQ Generation)
Generates 1 or more MCQs with optional main diagram or option diagrams, performs self-healing diagram replacement if rendering fails, auto-detects Bloom level, and stores questions in SQL Server via `db_service.py`.

**Request Body (`application/json`)**:
```json
{
  "subject_id": 12,
  "topic_id": 45,
  "stream_id": 3,
  "section_id": 1,
  "isAptitude": false,
  "group_id": null,
  "question_type_id": 1,
  "bloom_level": "auto_detect",
  "bloom_level_id": 2,
  "difficulty_level": "Medium",
  "difficulty_level_id": 2,
  "requires_diagram": true,
  "requires_option_diagrams": false,
  "num_questions": 1,
  "custom_prompt": ""
}
```

**Response (`200 OK`)**:
```json
{
  "question_id": 101,
  "question_text": "...",
  "options": ["...", "...", "...", "..."],
  "correct_answer": "C",
  "explanation": "...",
  "diagram_code": "...",
  "diagram_image_url": "/static/images/matplotlib_1a2b3c4d.png",
  "library_used": "matplotlib",
  "option_images": [],
  "bloom_level": "Apply",
  "all_questions": [ "..." ],
  "total_generated": 1
}
```

---

### `POST /api/generate_cdq` (Context-Dependent Question Set)
Generates a shared context passage plus 4 linked MCQs and stores them in SQL Server via `db_service.store_cdq_question()`.

**Request Body (`application/json`)**:
```json
{
  "course_id": 1,
  "stream_id": 3,
  "subject_id": 12,
  "topic_id": 45,
  "context_type": "real_world",
  "difficulty_level_id": 2,
  "bloom_level_id": 2,
  "requires_diagram": false
}
```
- **Required fields**: `topic_id`, `subject_id`, `stream_id`, `course_id`.

**Response (`200 OK`)**:
```json
{
  "success": true,
  "passage_id": 55,
  "question_ids": [201, 202, 203, 204],
  "passage_text": "...",
  "questions": [ "..." ],
  "total_questions": 4,
  "context_type": "real_world"
}
```

---

## 2. Topic Analysis & Async Random Batch Generation

### `POST /api/analyze-topic`
Fetches topic/subject/stream metadata from `.NET` and returns an AI-recommended question mix.

**Request Body (`application/json`)**:
```json
{
  "course_id": 1,
  "stream_id": 3,
  "subject_id": 12,
  "topic_id": 45,
  "question_type": "MCQ",
  "is_aptitude": false,
  "group_id": null,
  "section_id": 1
}
```

**Response (`200 OK`)**:
```json
{
  "success": true,
  "analysis": {
    "total_questions": 20,
    "diagram_questions": 4,
    "option_diagram_questions": 2,
    "text_only_questions": 10,
    "code_questions": 4
  },
  "topic_info": {
    "subject_name": "...",
    "topic_name": "...",
    "stream_name": "..."
  }
}
```

---

### `POST /api/generate-random`
Starts an asynchronous background worker thread to generate a batch of questions according to `question_plan` and store each one in `.NET`.

**Request Body (`application/json`)**:
```json
{
  "subject_id": 12,
  "topic_id": 45,
  "stream_id": 3,
  "section_id": 1,
  "is_aptitude": false,
  "group_id": null,
  "question_plan": {
    "total_questions": 10,
    "diagram_questions": 2,
    "option_diagram_questions": 1,
    "text_only_questions": 5,
    "code_questions": 2
  }
}
```

**Response (`200 OK`)**:
```json
{
  "success": true,
  "generation_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
}
```

---

### `GET /api/generation-progress/<generation_id>`
Polls the in-memory `active_generations` status for a running or completed random batch job.

**Response (`200 OK`)**:
```json
{
  "success": true,
  "progress": 60,
  "status": "running",
  "generated_questions": [ "..." ]
}
```
- Returns `404` if `generation_id` is unknown.

---

### `POST /api/stop-generation/<generation_id>`
Signals the background generation thread to stop cleanly.

**Response (`200 OK`)**:
```json
{
  "success": true
}
```
- Returns `404` if `generation_id` is unknown.

---

## 3. Data Retrieval, Review & AI Explanation

### `GET /api/courses`
Returns active courses from local SQL Server (`[{CourseID, CourseName, ...}]`).

### `GET /api/streams/<int:course_id>`
Returns streams belonging to `course_id` (`[{StreamID, StreamName, ...}]`).

### `GET /api/subjects`
- **Query Params**: `stream_id` (optional integer).
- Returns all subjects or subjects filtered by `stream_id` (`[{SubjectID, SubjectName, ...}]`).

### `GET /api/topics/<int:subject_id>`
Returns topics for `subject_id` (`[{TopicID, TopicName, BloomLevelID, ...}]`).

### `GET /api/reference/<table_name>`
Returns rows from an allowlisted lookup table.
- **Allowed `table_name` values**: `QuestionType`, `BloomLevel`, `DifficultyLevel`, `SectionType`.
- Returns `400 {"error": "Invalid table name"}` otherwise.

### `GET /api/questions`
Lists stored questions from local SQL Server.
- **Query Params**: `status` (default `all`), `course`, `stream`, `subject`, `topic`, `difficulty`, `bloom`, `questionType`.

### `POST /api/questions/<int:question_id>/status`
Updates review moderation status for a question in local SQL Server.
- **Request Body**: `{"status": "approved"}` or `{"status": "discarded"}`.
- **Response (`200 OK`)**: `{"success": true}` (or `400 {"error": "Invalid status"}`).

### `POST /api/explain-question` (PragyaAI Tutor)
Generates a 7-section structured AI explanation for an existing question.

**Request Body (`application/json`)**:
```json
{
  "question_id": 101,
  "question_text": "What is the time complexity of binary search?",
  "options": ["O(1)", "O(log n)", "O(n)", "O(n log n)"],
  "correct_answer": "O(log n)",
  "topic": "Searching",
  "subject": "Algorithms",
  "difficulty_level": "Easy",
  "question_type": "MCQ",
  "bloom_level": "Understand"
}
```
- **Required field**: `question_text`.

**Response (`200 OK`)**:
```json
{
  "success": true,
  "explanation": {
    "step_by_step_solution": "...",
    "why_correct": "...",
    "why_incorrect": "...",
    "key_concepts": "...",
    "learning_tips": "...",
    "similar_problems": "...",
    "difficulty_analysis": "..."
  }
}
```

---

## 4. Admin CRUD Endpoints (Local SQL Server)

All admin routes require a valid JWT (`@token_required`) and operate directly on SQL Server via `db_service.py`.

| Method | Path | Request Body | Response |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/admin/courses` | — | `[{CourseID, CourseName, ...}]` |
| `POST` | `/api/admin/courses` | `{"CourseName": "..."}` | `{"success": true, "message": "..."}` |
| `PUT` | `/api/admin/courses/<int:course_id>` | `{"CourseName": "..."}` | `{"success": true, "message": "..."}` |
| `DELETE` | `/api/admin/courses/<int:course_id>` | `{}` *(see note below)* | `{"success": true, "message": "..."}` |
| `GET` | `/api/admin/streams` | — | `[{StreamID, CourseID, StreamName, ...}]` |
| `POST` | `/api/admin/streams` | `{"CourseID": 1, "StreamName": "..."}` | `{"success": true, "message": "..."}` |
| `PUT` | `/api/admin/streams/<int:stream_id>` | `{"StreamName": "..."}` | `{"success": true, "message": "..."}` |
| `DELETE` | `/api/admin/streams/<int:stream_id>` | `{}` *(see note below)* | `{"success": true, "message": "..."}` |
| `GET` | `/api/admin/subjects` | — | `[{SubjectID, StreamID, SubjectName, ...}]` |
| `POST` | `/api/admin/subjects` | `{"StreamID": 1, "SubjectName": "..."}` | `{"success": true, "message": "..."}` |
| `PUT` | `/api/admin/subjects/<int:subject_id>` | `{"SubjectName": "..."}` | `{"success": true, "message": "..."}` |
| `DELETE` | `/api/admin/subjects/<int:subject_id>` | `{}` *(see note below)* | `{"success": true, "message": "..."}` |
| `GET` | `/api/admin/topics` | — | `[{TopicID, SubjectID, TopicName, BloomLevelID, ...}]` |
| `POST` | `/api/admin/topics` | `{"SubjectID": 1, "TopicName": "...", "BloomLevelID": 1}` | `{"success": true, "message": "..."}` |
| `PUT` | `/api/admin/topics/<int:topic_id>` | `{"TopicName": "...", "BloomLevelID": 1}` | `{"success": true, "message": "..."}` |
| `DELETE` | `/api/admin/topics/<int:topic_id>` | `{}` *(see note below)* | `{"success": true, "message": "..."}` |

> **Known Quirk (`BUG-010` / `BUG-019`)**:
> 1. All 4 admin `DELETE` endpoints currently call `request.get_json()` before checking `request.method == 'DELETE'`, so callers must pass `Content-Type: application/json` with `{}` until `BUG-010` is fixed.
> 2. `/api/admin/streams*`, `/api/admin/subjects*`, and `/api/admin/topics*` do not yet have Flasgger YAML docstrings and will not appear in `/api-docs`.

---

## 5. Status & Health Endpoints

### `GET /api/health` (Public)
Checks Python Flask health and probes the `.NET` backend service.

**Response (`200 OK`)**:
```json
{
  "status": "healthy",
  "python_service": "running",
  "net_backend": "connected",
  "timestamp": "2026-12-03T11:30:00"
}
```
- Returns `"status": "degraded"` with HTTP `200` if Python is running but `.NET` backend is unreachable, or HTTP `500` with `"status": "unhealthy"` on internal error.

### `GET /api/generation-status/<generation_id>`
Proxies a generation status lookup to the `.NET` backend.

**Response (`200 OK`)**:
```json
{
  "status": "completed",
  "progress": 100,
  "error_message": null,
  "started_at": "...",
  "completed_at": "...",
  "question_data": {}
}
```
- If `.NET` backend is unavailable, returns HTTP `200` with `"status": "unknown"`, `"progress": 0`, and `"error_message"`.

---

## Quick `curl` Examples

```bash
# 1. Health check (no token required)
curl http://localhost:5000/api/health

# 2. Generate a single question via .NET-integrated endpoint
curl -X POST http://localhost:5000/api/generate-question \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "generation_id": 101,
    "subject_id": 12,
    "topic_id": 45,
    "stream_id": 3,
    "difficulty_level_id": 2,
    "bloom_level_id": 2,
    "requires_diagram": false
  }'
```
