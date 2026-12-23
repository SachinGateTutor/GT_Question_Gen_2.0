# Bug Tracker and Codebase Audit — GT Question Generator 2.0

This document maintains a living record of:
1. **Resolved Bugs & Hardening** — issues already identified and tackled in the codebase.
2. **Open Bugs & Issues** — defects, security risks, and deployment gaps found during the codebase audit that need to be resolved.
3. **Bug Entry Template** — a reusable format for logging newly discovered bugs and recording how they were fixed.

---

## Legend

### Severity
- **Critical**: Security vulnerability, remote code execution, auth bypass/breakage, data corruption, or full feature outage.
- **High**: Major functional breakage, unhandled crashes, broken CRUD endpoints, or resource leaks under normal usage.
- **Medium**: Edge-case defects, degraded behavior, inaccurate stats/UI rendering, or maintainability hazards.
- **Low**: Minor inconsistencies, missing docs, dead code, or cosmetic issues.

### Status
- `Open` — Confirmed in codebase; fix pending.
- `In Progress` — Currently being addressed.
- `Resolved` — Fixed and verified in code.
- `Deferred` — Out of scope for current production (legacy HTML UI or non-live routes).

---

## Summary Table

| Category | Resolved | Open (Critical) | Open (High) | Open (Medium) | Open (Low) | Deferred |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Security & Authentication | 5 | 1 | 0 | 0 | 0 | 2 |
| Flask API & Backend Logic | 6 | 0 | 0 | 0 | 2 | 3 |
| Services & Diagram Renderers | 9 | 0 | 2 | 1 | 0 | 1 |
| Frontend UI (`index`, `review`, `admin`) | 0 | 0 | 0 | 0 | 0 | 8 |
| Setup, Config & Deployment | 2 | 0 | 1 | 0 | 0 | 4 |
| **Total** | **22** | **1** | **3** | **1** | **2** | **18** |

> **Production context (2026-03-05):** Live stack is React Native → .NET → Flask AI service. Repo HTML pages are not the production frontend. Live Flask APIs: `/api/generate-question`, `/api/explain-question`, `/api/analyze-topic`, `/api/generate-random`.

---

## Part 1: Resolved Bugs & Hardening (Already Tackled in Code)

### `RES-001` — Windows `cp1252` `UnicodeEncodeError` on LLM/API Console Output
- **Status**: `Resolved`
- **Area**: Runtime / Logging
- **Locations**: `app/main.py:4-11, 33`, `app/safe_io.py:1-21`, `app/services/openai_service.py:11`, `app/services/net_backend_service.py:59-64`
- **Problem Found**: Windows consoles default to legacy `cp1252` encoding. Printing Unicode symbols, math characters, or non-ASCII text returned by OpenAI or HTTP error bodies raised `UnicodeEncodeError` and crashed requests.
- **How It Was Tackled**:
  - Set `PYTHONIOENCODING=utf-8` and called `reconfigure(encoding="utf-8", errors="replace")` on `sys.stdout` and `sys.stderr` at startup on `win32`.
  - Added `safe_print()` in `app/safe_io.py` to write UTF-8 bytes directly to the stream buffer with fallback replacement.
  - Added `_log_safe()` (`ascii` with `backslashreplace`) in `app/services/net_backend_service.py` for HTTP responses and entity names.

### `RES-002` — Headless Linux / EC2 Matplotlib & `tkinter` Startup Crashes
- **Status**: `Resolved`
- **Area**: Diagram Rendering / Linux Deployment
- **Locations**: `app/main.py:30-31`, `app/services/diagram_service_new.py:12-39`, `app/services/renderers/matplotlib_renderer.py:17`, `app/services/renderers/networkx_renderer.py:3`, `app/services/renderers/schemdraw_renderer.py:5`, `app/services/renderers/seaborn_renderer.py:3`
- **Problem Found**: Importing Matplotlib or `turtle` on headless Linux/EC2 servers without a display or `tkinter` crashed the Flask service on boot.
- **How It Was Tackled**:
  - Forced `MPLBACKEND=Agg` before diagram service imports in `app/main.py` and explicitly called `matplotlib.use('Agg')` in renderers.
  - Changed `turtle_renderer` to lazy on-demand import (`_get_turtle_renderer()`) with cached availability state so missing `tkinter` never prevents startup.

### `RES-003` — Image Monitor Virtualenv Crash & File-Move Race Condition
- **Status**: `Resolved`
- **Area**: Background Workers / Static Files
- **Locations**: `app/main.py:311-349`, `app/image_monitor.py:55-74`
- **Problem Found**: Recursive scanning of the entire project tree traversed `venv/` (triggering crashes in `python311.dll`), and concurrent moves collided when a renderer had already placed the PNG in `app/static/images/`.
- **How It Was Tackled**:
  - Restricted polling in `app/main.py` to non-recursive scans of `project_root` and `project_root / "app"` only.
  - Added `source_path.exists()` and `source_path.resolve() == dest_path.resolve()` checks plus atomic staging via a `.incoming` filename and `.replace()`.

### `RES-004` — Catch-All Static Route Intercepting Swagger UI & Exposing Dotfiles
- **Status**: `Resolved`
- **Area**: Security / Routing
- **Locations**: `app/main.py:389-400`
- **Problem Found**: `@app.route('/<path:filename>')` intercepted Swagger routes (`/api-docs`, `/apispec.json`, `/flasgger_static`) and risked serving hidden files such as `.env`.
- **How It Was Tackled**:
  - Explicitly excluded `api-docs`, `apispec.json`, `flasgger_static`, and `api` prefixes with `abort(404)`.
  - Blocked any path starting with `.` or containing `/.` or `\.` with `abort(404)`.

### `RES-005` — Cryptographic JWT Verification Added to Flask API Routes
- **Status**: `Resolved`
- **Area**: Security / Authentication
- **Locations**: `app/main.py:217-264`
- **Problem Found**: API routes previously lacked cryptographic verification of bearer tokens.
- **How It Was Tackled**:
  - Implemented `verify_jwt_signature()` using `PyJWT` (`HS256` signature + `exp` check) and applied `@token_required` across protected API endpoints.
  - *(Note: see `BUG-001` and `BUG-003` below for remaining frontend auth integration and fallback secret issues.)*

### `RES-006` — API Key Leakage Prevention in Debug Logs
- **Status**: `Resolved`
- **Area**: Security / Logging
- **Locations**: `app/services/openai_service.py:23-24`
- **Problem Found**: Logging OpenAI key values during initialization risked exposing credentials in log files.
- **How It Was Tackled**: Restricted logging to key length only, and only when `FLASK_DEBUG` is enabled.

### `RES-007` — Misleading Fallback Placeholder Diagrams & Self-Healing Replacement
- **Status**: `Resolved`
- **Area**: Diagram Generation / Quality
- **Locations**: `app/main.py:61, 616-675`, `app/services/renderers/schemdraw_renderer.py:263-264`
- **Problem Found**: Failed diagram renders previously substituted generic placeholder circuits that contradicted the question text.
- **How It Was Tackled**:
  - Removed misleading placeholder fallbacks in `app/main.py` and `schemdraw_renderer.py` (returning `None` instead).
  - Added self-healing replacement (`generate_replacement_question()`) in `/api/generate` when a required diagram fails to render.

### `RES-008` — Schemdraw Self-Healing Rewrite Corruption
- **Status**: `Resolved`
- **Area**: Diagram Rendering (`schemdraw`)
- **Locations**: `app/services/renderers/schemdraw_renderer.py`
- **Problem Found**: Repeated regex rewrites compounded syntax errors across retries, stripped valid positioning methods, and corrupted `elm.Rect` when matching `elm.R`. The later `_schemdraw_compiles()` skip was incomplete: `apply_basic_cleaning()` still ran first and removed valid `.start`/`.end`/`.in1` anchors, rewrote `d.add(...)`, and dropped `var = d += ...` node variables before the compile check.
- **How It Was Tackled**:
  - Preserved `original_source` across retries so failed rewrites do not compound.
  - Added `_schemdraw_compiles()` pre-check to skip aggressive rewrites on already valid Python.
  - Implemented `_strip_method_call()` for nested parentheses and added word-boundary `\b` regexes for element names.
  - Follow-up: cleaning now keeps Schemdraw 0.19 anchors, rewrites `d.add(...)` with balanced parentheses, and preserves node variables. See `RES-013`.

### `RES-009` — MCQ Option `A`-Position Bias, Contradictory Explanations & Silent `'A'` Default
- **Status**: `Resolved`
- **Area**: OpenAI Question Quality
- **Locations**: `app/services/openai_service.py:423-446, 2006-2158, 2466-2478`, `app/services/db_service.py:184-212`, `app/services/net_backend_service.py:161-166, 476-478`
- **Problem Found**: Generated MCQs disproportionately placed the correct answer at option `A`, occasionally contradicted their own explanation, or silently defaulted unmappable answers to `'A'`.
- **How It Was Tackled**:
  - Added model self-correction detection to trigger regeneration.
  - Added `apply_mcq_option_shuffle()` and `_rewrite_explanation_letters()` using `\x00{i}\x00` placeholder tokens so explanation letter references remain consistent after shuffling.
  - Added `check_answer_explanation_consistency()` and fail-fast handling when `correct_answer` cannot be mapped.

### `RES-010` — Misclassified Questions From Silent `"Programming"` Fallback & `.NET` Shard Routing
- **Status**: `Resolved`
- **Area**: `.NET` Backend Integration
- **Locations**: `app/main.py:2070-2191, 2489-2533`, `app/services/net_backend_service.py:17-34, 219-234, 286-300, 363, 385-386`
- **Problem Found**: Failed `.NET` lookups silently fell back to `"Programming"`, `.NET` read-back returned a default shard `streamId` (`173`), and large `generationID` values overflowed SQL Server `INT`.
- **How It Was Tackled**:
  - Aborted generation (`None` / HTTP `400`) when subject or topic metadata cannot be fetched from `.NET`.
  - Overrode the `.NET` read-back `streamId` with the request's `streamID` for Step 2 (`/api/mcq/add`).
  - Clamped `generationID` to signed 32-bit int and stored explanation inline via `htmlExplanation` on the MCQ record.

### `RES-011` — Flask Dev Auto-Reloader & Temp `.py` Reload Loops
- **Status**: `Resolved`
- **Area**: Runtime / Development Server
- **Locations**: `app/main.py:2749-2751`, `app/services/renderers/matplotlib_renderer.py:127-131`
- **Problem Found**: Writing temporary diagram `.py` files triggered Flask's file watcher reloader, spawning duplicate background threads and aborting active requests.
- **How It Was Tackled**: Disabled `use_reloader=False`, defaulted `FLASK_DEBUG` to `False`, and isolated temp files under `app/services/renderers/temp/`.

### `RES-012` — Topic Analysis Normalization & Non-Coding Subject Gating
- **Status**: `Resolved`
- **Area**: Random Generation Planning
- **Locations**: `app/services/openai_service.py:2993-3066, 3131-3172`, `app/services/ai_explanation_service.py:47, 143-184`
- **Problem Found**: LLM topic analysis returned hardcoded 20-question mixes, requested code questions for non-programming subjects, or wrapped JSON in markdown fences.
- **How It Was Tackled**:
  - Clamped recommended totals to `8-100` and forced `code_questions = 0` via `_topic_allows_code_questions()` for non-coding subjects.
  - Used `response_format={"type": "json_object"}` with fallback retry and `_parse_ai_json_object()` / `_extract_json_object()` fence stripping.

### `RES-013` — Electrical Schematic Quality: Anchors, Real Gates, White PNGs, Prompt/Regex Damage
- **Status**: `Resolved`
- **Area**: Diagram Rendering / Electrical Schematics
- **Locations**: `app/services/renderers/schemdraw_renderer.py`, `app/services/renderers/matplotlib_renderer.py`, `app/services/openai_service.py`, `tools/verify_electrical_diagrams.py`
- **Problem Found**: Generated circuit diagrams lost device anchors, drew logic gates as rectangles, retried failed RLC parts as plain lines, emitted transparent PNGs, and had analog topics lumped into digital-logic prompt rules. Matplotlib `c=`/`fc=`/`ec=` rewrites also turned `legend(loc=...)` into `locolor=`.
- **How It Was Tackled**:
  - Schemdraw cleaning now preserves `.start`/`.end`/`.in1`/`.out`, maps aliases to real `schemdraw.logic` gates, exposes `schemdraw.flow`, and composites opaque white padded PNGs.
  - Retry simplification no longer replaces resistors, capacitors, inductors, batteries, or grounds with `elm.Line()`.
  - OpenAI routing/prompts now split analog vs logic rules, keep `loc=`/`color=`, and send circuits, plots, and block diagrams to schemdraw, matplotlib, and graphviz respectively.
  - Added a narrow quality gate for empty Rect/Box callouts, inverted op-amp feedback, blank/non-white PNGs, and one label-overlap retry. Comparator/Schmitt topics skip the linear-amplifier feedback rule.
- **Verification**: `python tools/verify_electrical_diagrams.py` rendered inverting/non-inverting op-amps, RLC/Thevenin, BJT/diode, logic gates, and a Matplotlib `legend(loc='upper right')` plot as opaque white non-blank PNGs.

---

## Part 2: Open Bugs & Issues to Solve

### Security & Authentication

#### `BUG-001` — Complete JWT Auth Mismatch Between Frontend UI and Flask API
- **Severity**: `Critical` | **Status**: `Deferred` (legacy HTML only; production uses React Native → .NET with JWT)
- **Locations**: `app/main.py:242-265`, `index.html`, `review.html`, `admin.html:304-308, 368-372, 441-445, 514-518`
- **Symptom / Root Cause**: `@token_required` enforces a valid HS256 JWT in the `Authorization` header on all Flask API routes except `/api/health`, but `index.html`, `review.html`, and `admin.html` never attach an `Authorization` header and have no login/token UI. Every UI call to Flask fails with `401 Unauthorized`, and `admin.html` crashes with `data.forEach is not a function` because it does not check `res.ok`.
- **Recommended Fix**: Implement an authentication flow (login or shared `.NET` token storage in `sessionStorage`/cookie), attach `Authorization: Bearer <token>` on all frontend `fetch()` calls, and check `res.ok` before iterating JSON responses.

#### `BUG-002` — Unauthenticated Source Code & Config File Disclosure via Catch-All Static Route
- **Severity**: `Critical` | **Status**: `Resolved`
- **Locations**: `app/main.py` `serve_static`
- **Symptom / Root Cause**: `serve_static()` calls `send_from_directory('..', filename)`, serving any non-dotfile from the entire repository root. Unauthenticated users can download `/app/main.py`, `/app/services/db_service.py`, `/docker-compose.yml` (contains DB password), `/logs/...`, or `/config.env`.
- **How It Was Tackled**: Allowlisted only `index.html`, `review.html`, `admin.html`, `config.js`, and `static/images/*.png`; all other paths return 404.

#### `BUG-003` — Hardcoded Fallback JWT Secret & Empty-Secret Edge Case
- **Severity**: `Critical` | **Status**: `Resolved`
- **Locations**: `app/main.py` `_require_jwt_secret` / `verify_jwt_signature`
- **Symptom / Root Cause**: `os.getenv('JWT_SECRET') or os.getenv('SECRET_KEY', 'your_secret_key_here_change_this_in_production')` allows trivial HS256 token forgery when neither env var is set, and accepts an empty string `""` if `SECRET_KEY=""`.
- **How It Was Tackled**: Startup now fails closed unless `JWT_SECRET` or `SECRET_KEY` is a strong non-empty non-placeholder value.

#### `BUG-004` — Unsandboxed Remote Code Execution (RCE) of LLM-Generated Python in All 8 Renderers
- **Severity**: `Critical` | **Status**: `Open`
- **Locations**: `app/services/renderers/matplotlib_renderer.py:219`, `graphviz_renderer.py:77`, `networkx_renderer.py:74`, `plotly_renderer.py:36`, `schemdraw_renderer.py:196`, `seaborn_renderer.py:151`, `pillow_renderer.py:29`, `turtle_renderer.py:17`, `app/services/openai_service.py:1221, 1739, 1837, 3185`
- **Symptom / Root Cause**: All 8 renderers execute LLM-generated Python in-process via `exec()` or `runpy.run_path()` with unrestricted `__builtins__` and no timeout (`graphviz_renderer` and `networkx_renderer` even inject `os` into `exec_globals`). User-supplied `custom_prompt` is interpolated verbatim into prompts, creating a prompt-injection-to-RCE vector and an infinite-loop DoS risk.
- **Recommended Fix**: Execute diagram code in an isolated, unprivileged subprocess (or container) with strict wall-clock/CPU/memory limits, an AST import/attribute allowlist, restricted builtins, and no sensitive environment variables (`OPENAI_API_KEY`, `JWT_SECRET`, DB credentials).

#### `BUG-005` — SQL Injection in `get_reference_data()`
- **Severity**: `Critical` | **Status**: `Resolved`
- **Locations**: `app/services/db_service.py` `ALLOWED_REFERENCE_TABLES` / `get_reference_data`
- **Symptom / Root Cause**: Executes `cursor.execute(f"SELECT * FROM {table_name}")` without validating `table_name` inside `db_service.py`. Although `app/main.py` currently filters the HTTP route, any internal caller passing untrusted input is vulnerable.
- **How It Was Tackled**: Enforced `ALLOWED_REFERENCE_TABLES` allowlist inside `get_reference_data()` and quoted the identifier.

#### `BUG-006` — Missing Admin Authorization (RBAC) & Generation Session IDOR
- **Severity**: `High` | **Status**: `Resolved`
- **Locations**: `app/main.py` `@admin_required`, progress/stop ownership
- **Symptom / Root Cause**: All 8 `/api/admin/*` routes only verify `@token_required` (any regular user token can create/edit/delete master data). `/api/generation-progress/<generation_id>` and `/api/stop-generation/<generation_id>` do not check `session['user_id'] == request.user_id`.
- **How It Was Tackled**: Progress/stop enforce owner `user_id`. Admin routes use `@admin_required` (`ADMIN_USER_TYPE_IDS` env + `role`/`is_admin` claims). DELETE no longer requires a JSON body.

#### `BUG-007` — XSS / Inline Event Handler Injection Across All Three HTML Pages
- **Severity**: `High` | **Status**: `Deferred` (legacy HTML; production UI is React Native)
- **Locations**: `admin.html:310-314, 374-378, 447-451, 520-524`, `review.html:1448-1545, 1745`, `index.html:2057, 2376, 3240, 3263, 3282`
- **Symptom / Root Cause**: API strings are interpolated directly into `innerHTML` and single-quoted `onclick="..."` handlers without HTML escaping (also breaks UI actions whenever a course/subject/topic name contains an apostrophe `'`).
- **Recommended Fix**: Use `textContent` / DOM creation or a sanitizer (e.g., DOMPurify for intentional rich HTML), and bind click handlers via `addEventListener` with `data-*` attributes instead of inline `onclick`.

#### `BUG-008` — Wildcard CORS & Unverified JWT Parsing in `.NET` Storage Service
- **Severity**: `Medium` | **Status**: `Resolved`
- **Locations**: `app/main.py`, `app/services/net_backend_service.py`
- **Symptom / Root Cause**: `CORS(app)` allows requests from all origins globally. Separately, `_extract_user_type_id_from_token()` decodes JWT claims without verifying the signature to compute `counter`.
- **How It Was Tackled**: CORS uses `ALLOWED_ORIGINS` allowlist (no wildcard when unset). `@token_required` injects verified claims; extract helpers and `.NET` user_type lookup verify JWT with the shared secret.

---

### Flask API & Backend Logic (`app/main.py`)

#### `BUG-009` — Misaligned `else:` Branch Causes Silent Storage Failures & `UnboundLocalError`
- **Severity**: `Critical` | **Status**: `Resolved`
- **Locations**: `app/main.py` `generate_questions_background`
- **Symptom / Root Cause**: In `generate_questions_background()`, the `else:` at line 2037 is aligned with `if question_data:` (line 2008) instead of `if storage_result.get('success'):` (line 2021). When `.NET` storage fails, the error is silently dropped; if `question_data` is falsy (e.g., `{}`), line 2038 raises `UnboundLocalError` on `storage_result` or reuses a stale `storage_result` from the previous iteration. Furthermore, error dicts (`{'error': '...'}`) are truthy and get sent to `store_question()`.
- **How It Was Tackled**: Skip store when `question_data` is missing/`error`; nest success/failure under `storage_result.get('success')` and record storage errors in progress.

#### `BUG-010` — All 4 Admin `DELETE` Endpoints Fail With HTTP `415 Unsupported Media Type`
- **Severity**: `High` | **Status**: `Resolved` (fixed while adding admin RBAC; admin routes still not in RN live set)
- **Locations**: `app/main.py:1468, 1492, 1516, 1541`
- **Symptom / Root Cause**: `admin_course_modify`, `admin_stream_modify`, `admin_subject_modify`, and `admin_topic_modify` call `request.get_json()` unconditionally before branching on `request.method == 'DELETE'`. Standard `DELETE` requests without a JSON body or `Content-Type: application/json` fail with HTTP `415`.
- **Recommended Fix**: Move `data = request.get_json(silent=True) or {}` inside the `if request.method == 'PUT':` branch and return `400` if required fields are missing.

#### `BUG-011` — `UnboundLocalError` and Multi-Question Field Mismatch in `/api/generate`
- **Severity**: `High` | **Status**: `Deferred` (`/api/generate` not in live API set)
- **Locations**: `app/main.py:718-788`
- **Symptom / Root Cause**: `detected_bloom_level` and `bloom_level_id` are only assigned inside `if result.get('question_text'):`; when falsy, line 785 raises `UnboundLocalError`. When `num_questions > 1`, line 776 returns `all_questions[0]` mixed with `question_id` and `bloom_level` from the last loop iteration, and items in `all_questions` omit `question_id`/`bloom_level`.
- **Recommended Fix**: Initialize `detected_bloom_level = None` and `bloom_level_id = None` before the loop, store `question_id` and `bloom_level` on each item in `all_questions`, and populate top-level fields consistently from `all_questions[0]`.

#### `BUG-012` — Missing JSON Body & Type Validation Causes `500` Instead of `400`
- **Severity**: `High` | **Status**: `Resolved` (live APIs + admin; legacy `/api/generate` still deferred)
- **Locations**: `app/main.py` live generate/explain/analyze/random + admin routes
- **Symptom / Root Cause**: Multiple routes dereference `request.get_json()` / `request.json` without checking for `None`/non-dict payloads, index `question_plan['total_questions']` directly without key checks, call `int(stream_id)` without catching `ValueError` (line 1127), and omit `try/except` on DB routes (returning HTML 500s instead of JSON).
- **How It Was Tackled**: Added `require_json_object()`; validated live endpoint fields/types; admin PUT/POST validate JSON; DELETE skips body parse.

#### `BUG-013` — `/api/generate` Parameter & Replacement-Diagram Bugs
- **Severity**: `Medium` | **Status**: `Deferred` (`/api/generate` not in live API set)
- **Locations**: `app/main.py:534-552, 648-655, 720-745`
- **Symptom / Root Cause**:
  - Lines 720-745 ignore `data.get('bloom_level_id')` (even though documented in Swagger), saving `bloom_level_id=None`.
  - Line 552 reads only `isAptitude`, ignoring snake_case `is_aptitude`.
  - Lines 535 and 541 compare `subj['SubjectID'] == subject_id` without int coercion.
  - Lines 648-655 render replacement diagrams using the original `library_used` instead of `replacement_data.get('library_used', library_used)`.
- **Recommended Fix**: Honor `bloom_level_id`, use `get_request_flag_and_group(data)`, coerce IDs to `int`, and pass `replacement_data.get('library_used', library_used)` to `render_diagram()`.

#### `BUG-014` — `/api/generate_cdq` Reports `success: true` When Zero Questions Are Stored
- **Severity**: `Medium` | **Status**: `Deferred` (`/api/generate_cdq` not in live API set)
- **Locations**: `app/main.py:999-1010`
- **Symptom / Root Cause**: `return jsonify({'success': True, ...})` executes outside `if stored_questions:`, returning HTTP `200` with `total_questions: 0` when all inserts fail.
- **Recommended Fix**: Return HTTP `500` with `{'success': False, 'error': '...'}` when `not stored_questions`.

#### `BUG-015` — Unbounded Memory Leak, Token Retention & Missing Locking on `active_generations`
- **Severity**: `Medium` | **Status**: `Resolved`
- **Locations**: `app/main.py` `active_generations_lock` / `_cleanup_stale_generations`
- **Symptom / Root Cause**: Completed/stopped sessions are never evicted from `active_generations`, retaining full question lists and plaintext JWT `auth_token` strings indefinitely without a `threading.Lock`. Multi-worker deployments also lose session state across processes.
- **How It Was Tackled**: Added `threading.Lock`, TTL eviction (`ACTIVE_GENERATION_TTL_SECONDS`), and clear `auth_token` on completion/stop/error. Finished sessions stay pollable until TTL so `/api/generation-progress` can return the final payload instead of 404. Multi-worker Redis still optional.

#### `BUG-016` — `generate_single_question` Option-Diagram Order & Code Flag Leak
- **Severity**: `Medium` | **Status**: `Resolved`
- **Locations**: `app/main.py` `generate_single_question`
- **Symptom / Root Cause**: Iterating `option_diagram_codes.items()` does not guarantee `['A', 'B', 'C', 'D']` ordering, and the `elif question_type == 'code':` branch fails to reset `requires_diagram = False` and `requires_option_diagrams = False`.
- **How It Was Tackled**: Iterate `['A','B','C','D']` explicitly; reset diagram flags in the `'code'` branch.

#### `BUG-017` — Image Monitor Startup Race & Multi-Worker Collision
- **Severity**: `Low` | **Status**: `Open`
- **Locations**: `app/main.py:287-381`, `app/image_monitor.py:42, 81`
- **Symptom / Root Cause**: `image_monitor_running = True` is set inside the worker thread rather than before `.start()`, and `initialize_app()` runs at module import time (multiple WSGI workers race on `.incoming` moves). In `app/image_monitor.py`, relative default paths (`app`, `app/static/images`) break if launched from inside `app/`.
- **Recommended Fix**: Protect startup with a lock, set the running flag before `.start()`, and have renderers write directly to `UPLOAD_FOLDER` using unique atomic temp files so polling is unnecessary.

#### `BUG-018` — `/api/generation-status/<generation_id>` Omits Caller JWT
- **Severity**: `Low` | **Status**: `Resolved`
- **Locations**: `app/main.py` / `net_backend_service.get_generation_status`
- **Symptom / Root Cause**: Calls `net_backend_service.get_generation_status(generation_id)` without forwarding the incoming `Authorization` token.
- **How It Was Tackled**: Forwards caller JWT via `auth_token=` into `.NET` status requests.

#### `BUG-019` — Missing Swagger Docs on 6 Admin Endpoints & Redundant In-Function Imports
- **Severity**: `Low` | **Status**: `Open`
- **Locations**: `app/main.py:1478-1549` (Swagger), `app/main.py:555, 1628, 1965, 2090-2710` (imports)
- **Symptom / Root Cause**: `/api/admin/streams*`, `/api/admin/subjects*`, and `/api/admin/topics*` lack Flasgger YAML docstrings and are invisible in `/api-docs`. Multiple hot paths repeatedly import `os`, `traceback`, and `net_backend_service`.
- **Recommended Fix**: Add Flasgger docstrings for all admin routes and hoist standard module imports to the top of `app/main.py`.

---

### Services & Diagram Renderers (`app/services/`)

#### `BUG-020` — Wrong Diagram Output Path & Missing Auth Token in `random_generation_service.py`
- **Severity**: `High` | **Status**: `Deferred` (unwired; prod batch lives inline in `main.py`)
- **Locations**: `app/services/random_generation_service.py:83, 197, 203, 219, 223`
- **Symptom / Root Cause**:
  - Uses `os.path.join(os.path.dirname(__file__), 'static', 'images')`, saving images to `app/services/static/images/` instead of `app/static/images/` while returning URL `/static/images/<file>` (404).
  - Line 83 calls `self.net_backend.store_question(question_data)` without `auth_token`, `user_id`, or `user_type_id`.
- **Recommended Fix**: Resolve `static/images` relative to `app/` (`Path(__file__).resolve().parent.parent / 'static' / 'images'`) and forward `auth_token`, `user_id`, and `user_type_id` into `store_question()`.

#### `BUG-021` — Answer-Letter Mapping Corrupts Text Answers (e.g., `"Binary Search"` -> `'B'`)
- **Severity**: `High` | **Status**: `Resolved`
- **Locations**: `app/services/openai_service.py` `resolve_correct_option_index`, `net_backend_service.py`, `db_service.py`
- **Symptom / Root Cause**: Checking `clean[0] in "ABCD"` maps any answer text starting with A–D (`"Array"`, `"Binary Search"`, `"Constant"`, `"Dynamic Programming"`) to that letter instead of matching against the options list. Additionally, `net_backend_service.py:456, 464, 471` compares uppercased `clean_answer` to non-uppercased `option.strip()`, breaking fallback text matching, and `db_service.py:199` uses `re.search(r'([A-D])', ...)` which matches the first A–D anywhere in a word (e.g., `"Stack"` -> `'A'`).
- **How It Was Tackled**: Shared `resolve_correct_option_index()` only accepts standalone letters / Option X, then exact/unique containment option-text match; wired into `.NET` and SQL insert paths.

#### `BUG-022` — Broken `PythonCode:` Fence Extraction in `openai_service.py`
- **Severity**: `High` | **Status**: `Resolved`
- **Locations**: `app/services/openai_service.py` `parse_openai_response`
- **Symptom / Root Cause**: The parser sets `python_code_end` on the very first ```` ``` ```` line after `PythonCode:` (which is the opening ```` ```python ```` fence), always yielding an empty slice and falling back to grabbing the first ```` ```python ```` block anywhere in the response (which may be programming question code or `OptionACode`).
- **How It Was Tackled**: Tracks opening vs closing fences after `PythonCode:` and extracts only the inner block.

#### `BUG-023` — Destructive Regex Rewrites Corrupt Valid Python in Renderers & `openai_service.py`
- **Severity**: `High` | **Status**: `Open` (partial: electrical/schemdraw/matplotlib `c=`/`fc=`/`ec=`/`D=`/`Q=`/`clk=` word-boundary fixes applied; seaborn/plotly/pillow and remaining AST rewrite still open)
- **Locations**: `app/services/openai_service.py` matplotlib/schemdraw repair branches, `app/services/renderers/matplotlib_renderer.py`, `seaborn_renderer.py`, `plotly_renderer.py`, `pillow_renderer.py`
- **Symptom / Root Cause**: Unanchored regex replacements (`c=`, `p=`, `f=`, `fc=`, `ec=`, `D=`, `Q=`, `clk=`) corrupt legitimate kwargs (`loc=` -> `locolor=`, `cmap=` -> `cmapalette=`, `ID=`), strip keyword names creating `SyntaxError`, corrupt `sns.lineplot(data=df, ...)`, break indented `plt.savefig(...)`, and truncate nested `d.add(...)` calls in Schemdraw.
- **How It Was Tackled / Remaining**: Matplotlib `c=`/`fc=`/`ec=` and schemdraw `clk=`/`D=`/`Q=` are now word-bounded; schemdraw `d.add(...)` uses a balanced-paren rewrite; matplotlib repair no longer strips `color=`/`facecolor=`/`edgecolor=`. Remaining open items are seaborn/plotly/pillow regexes, indented `plt.savefig` preservation, and a broader AST-based rewrite.
- **Recommended Fix**: Add word boundaries (`(?<![\w])`) on all remaining parameter regexes, preserve leading indentation when rewriting `plt.savefig`, and prefer AST-based transforms or AI repair over blind regex stripping.

#### `BUG-024` — Blank or Hardcoded Placeholder Output in `seaborn`, `pillow`, and `turtle` Renderers
- **Severity**: `High` | **Status**: `Resolved`
- **Locations**: `app/services/renderers/seaborn_renderer.py`, `pillow_renderer.py`, `turtle_renderer.py`, `diagram_service_new.py`
- **Symptom / Root Cause**:
  - `seaborn_renderer` rewrites `buffer` to a filename and lets LLM code run `plt.close()`, causing its subsequent `plt.savefig(output_path)` to save a blank white image.
  - `pillow_renderer` does not provide `buffer` or `output_path` in `exec_globals`, causing `NameError` or a fake `"Pillow Diagram"` placeholder.
  - `turtle_renderer` always overwrites `output_path` with a hardcoded `"Turtle Diagram"` placeholder and crashes on headless/worker threads.
  - `diagram_service_new.py` falls back to `schemdraw_renderer` for unavailable `turtle` and unhandled `'plantuml'` code, and crashes if `output_folder=None`.
- **How It Was Tackled**: Seaborn saves open figures / applies real fallbacks; pillow provides `buffer`/`output_path` and returns `None` instead of placeholders; turtle fails fast (optional PS capture); plantuml/`output_folder=None` fail fast.

#### `BUG-025` — SQL Server Connection Leaks & Non-Atomic Multi-Table Writes
- **Severity**: `High` | **Status**: `Open` (partial: context manager + reference/topic helpers + bloom; full CRUD migration & Step2 atomicity still open)
- **Locations**: `app/services/db_service.py`, `app/services/bloom_detector.py`, `app/services/net_backend_service.py`
- **Symptom / Root Cause**: `db_service.py` (25+ functions) and `bloom_detector.py` close cursors/connections only inside `try`, leaking connections on SQL errors or early returns (and lines 914-1014 can raise `UnboundLocalError` in `finally`). `store_generated_question()` and `store_cdq_question()` commit across separate connections without a transaction; `net_backend_service.store_question()` leaves orphaned `QuestionMaster` rows if Step 2 (`/api/mcq/add`) fails.
- **How It Was Tackled / Remaining**: `db_connection()` + allowlisted `get_reference_data`; topic/subject/stream name helpers and bloom updater always close; remaining admin CRUD insert paths and `.NET` compensating cleanup still open.

#### `BUG-026` — Concurrent PNG File-Stealing & Figure/Temp File Leaks in Renderers
- **Severity**: `Medium` | **Status**: `Open`
- **Locations**: `app/services/renderers/matplotlib_renderer.py:131-253`, `graphviz_renderer.py:37-133`, `networkx_renderer.py:35-197`, `plotly_renderer.py:36-39, 116`
- **Symptom / Root Cause**: Diffing/scanning shared CWD and `output_dir` for `*.png` can steal another concurrent request's diagram (and `matplotlib_renderer.py:248-253` strips directory paths via `os.path.basename()`, causing `FileNotFoundError`). `matplotlib_renderer` and `networkx_renderer` never call `plt.close('all')` (memory leak), and temp `.py` files leak on exceptions.
- **Recommended Fix**: Render each job inside a per-request `tempfile.TemporaryDirectory()`, call `plt.close('all')` in `finally`, and write directly to `output_path`.

#### `BUG-027` — Contradictory Prompt & `Library: None` for Option-Only Diagrams
- **Severity**: `Medium` | **Status**: `Resolved`
- **Locations**: `app/services/openai_service.py` / `app/main.py` `/api/generate-question`
- **Symptom / Root Cause**: When `requires_diagram=False` and `requires_option_diagrams=True`, `determine_best_library()` receives `requires_diagram=False`, returns `None`, and emits `Library: None`. Lines 1698-1729 also unconditionally append `MANDATORY: include PythonCode` for a single main diagram, contradicting option-diagram instructions.
- **How It Was Tackled**: Pass `requires_diagram or requires_option_diagrams` into library selection; branch prompt footer for option-only diagrams; wire `requires_option_diagrams` / `is_programming_question` from `/api/generate-question`.

#### `BUG-028` — Import-Time Crashes (`OPENAI_API_KEY`, `scikit-learn`, `safe_io`)
- **Severity**: `Medium` | **Status**: `Resolved`
- **Locations**: `app/services/ai_explanation_service.py`, `app/services/renderers/plotly_renderer.py`
- **Symptom / Root Cause**: `ai_explanation_service` instantiates the OpenAI client at module import time (crashing startup/tests if `OPENAI_API_KEY` is missing). `plotly_renderer.py:8` eagerly imports `sklearn.metrics` at top level (making its `try/except ImportError` dead code). `openai_service.py:11` requires `app/` on `sys.path`.
- **How It Was Tackled**: Lazy OpenAI client property on `AIExplanationService`; sklearn imported lazily inside plotly render.

#### `BUG-029` — Error Handling, Retry & Parsing Edge Cases in `openai_service.py` & `networkx_renderer.py`
- **Severity**: `Medium` | **Status**: `Resolved` (CDQ/`networkx` compile gate still open as lower priority)
- **Locations**: `app/services/openai_service.py`
- **Symptom / Root Cause**:
  - `bloom_level >= 5` raises `TypeError` when `'bloom_level_id': None` is present in `data`.
  - Lines 584-585 immediately return `parsed_result` containing `'error'` instead of continuing the retry loop.
  - Line 556 passes retry code to `ast.parse()` without stripping markdown fences.
  - `parse_cdq_response()` truncates multi-line explanations and raises `KeyError` on leading non-empty text.
  - `networkx_renderer.is_python_code()` rejects syntax errors via `compile()` before self-healing retries can run.
- **How It Was Tackled**: Coalesce None bloom IDs; raise on consistency errors to retry; strip markdown fences before `ast.parse` on syntax retry.

#### `BUG-030` — `.NET` Service Timestamps, Type Coercion, Unsafe Logging & Shared Session
- **Severity**: `Medium` | **Status**: `Resolved`
- **Locations**: `app/services/net_backend_service.py`
- **Symptom / Root Cause**: Appends `'Z'` to naive local `datetime.now().isoformat()` (incorrect UTC timestamps); compares raw `item_id == subject_id`/`topic_id` without int coercion; logs raw payloads without `_log_safe()`; shares one `requests.Session()` across threads without synchronization.
- **How It Was Tackled**: UTC `createdDate`; coerce ID compares; thread-local `requests.Session`; verified JWT for user_type extraction.

#### `BUG-031` — Hardcoded Custom OpenAI Model IDs & Dead Complexity Scoring
- **Severity**: `Low` | **Status**: `Resolved` (env model IDs done; complexity_score still log-only)
- **Locations**: `app/services/openai_service.py`, `app/services/ai_explanation_service.py`
- **Symptom / Root Cause**: Model IDs (`gpt-6-luna`, `gpt-6.1-terra`, `gpt-6-sol`) and `reasoning_effort="none"` are hardcoded and will fail on standard OpenAI endpoints unless configured via a compatible gateway (`OPENAI_BASE_URL`). `complexity_score` is computed and logged but never used to choose the model.
- **How It Was Tackled**: Model tiers now read `OPENAI_MODEL_FAST` / `OPENAI_MODEL_STANDARD` / `OPENAI_MODEL_HARD` with existing IDs as defaults.

#### `BUG-032` — Global RNG Mutation in Prompt Generators
- **Severity**: `Low` | **Status**: `Resolved`
- **Locations**: `app/services/openai_service.py`
- **Symptom / Root Cause**: Calling `random.seed(time.time())` inside request handlers mutates global RNG state across concurrent threads.
- **How It Was Tackled**: Prompt generators use local `random.Random(...)`; option shuffle uses a fresh local RNG.

---

### Frontend UI (`index.html`, `review.html`, `admin.html`)

#### `BUG-033` — Hardcoded `section/1` & Broken Stats Calculation in `review.html`
- **Severity**: `High` | **Status**: `Deferred` (legacy HTML; production UI is React Native)
- **Locations**: `review.html:1187, 1218, 1736-1741`
- **Symptom / Root Cause**:
  - `loadSubjectsForStream()` fetches `/api/SubjectNew/section/1` (ignoring the selected stream), and `loadTopicsForSubject()` hardcodes `sectionId=1`.
  - `calculateStats()` checks PascalCase `q.IsEnable` / `q.IsDeleted` on camelCase `.NET` objects (`q.isEnable` / `q.isDeleted`), so Approved and Discarded counters always display `0`.
- **Recommended Fix**: Load sections for the selected stream dynamically (as in `index.html`) and normalize `isEnable`/`IsEnable` and `isDeleted`/`IsDeleted` in `calculateStats()`.

#### `BUG-034` — Debug Timer Passes Stream ID as Section ID in `index.html`
- **Severity**: `High` | **Status**: `Deferred` (legacy HTML; production UI is React Native)
- **Locations**: `index.html:1736-1749`
- **Symptom / Root Cause**: A 3-second `setTimeout` debug block calls `loadSubjects(streamSelect.value)`, passing a **stream ID** to a function expecting a **section ID**, which corrupts the Subjects dropdown.
- **Recommended Fix**: Remove the debug `setTimeout` block or pass the selected `sectionId`.

#### `BUG-035` — Broken LaTeX Regex Escapes in `index.html`
- **Severity**: `Medium` | **Status**: `Deferred` (legacy HTML; production UI is React Native)
- **Locations**: `index.html:2202-2205`
- **Symptom / Root Cause**: `cleanLatex()` uses `/\frac\{\}/g` and `/\sqrt\{\}/g`, which match form-feed `\f` and whitespace `\s` instead of literal `\frac` and `\sqrt`.
- **Recommended Fix**: Double-escape backslashes: `/\\frac\{\}/g` and `/\\sqrt\{\}/g`.

#### `BUG-036` — Duplicate Course Loads, Disabled Dropdown Guard & Enter-Key Random Mode Bypass in `index.html`
- **Severity**: `Medium` | **Status**: `Deferred` (legacy HTML; production UI is React Native)
- **Locations**: `index.html:1341, 1349, 1670-1671, 1693-1696, 1798, 2419`
- **Symptom / Root Cause**: `loadCourses()` fires twice on startup; `isPopulatingDropdown` is commented out on `stream` change; and `toggleRandomMode()` binds `generateBtn.onclick` without updating the form `submit` listener, so pressing Enter submits normal generation instead of random generation.
- **Recommended Fix**: Deduplicate initial `loadCourses()`, restore the `isPopulatingDropdown` guard, and route form `submit` cleanly based on current mode.

#### `BUG-037` — Implicit Global `event`, Dropped Option `E` & Hardcoded Library Label in `review.html`
- **Severity**: `Medium` | **Status**: `Deferred` (legacy HTML; production UI is React Native)
- **Locations**: `review.html:1367, 1374, 1459, 1476-1537, 1580, 1851-1856, 2016`
- **Symptom / Root Cause**:
  - `updateQuestionStatus()` and `showAITab()` rely on deprecated global `event.target` (clicking a child `<span>` inside a tab button applies `.active` to the `<span>` instead of the `<button>`).
  - Option `E` is mapped from the API response but omitted from rendering and `askPragyaAI()`.
  - Line 1459 always displays `Diagram generated using: schemdraw` regardless of actual library used.
- **Recommended Fix**: Pass the event explicitly and use `event.currentTarget`, render Option `E` when present, and read the actual library field from question metadata.

#### `BUG-038` — Bloom-Level-Only Topic Edits Silently Ignored & Redundant Fetches in `admin.html`
- **Severity**: `Medium` | **Status**: `Deferred` (legacy HTML; production UI is React Native)
- **Locations**: `admin.html:324, 394, 557, 583-584`
- **Symptom / Root Cause**: `editTopic()` checks `if (newName && newName !== name)`, so updating only `BloomLevelID` without renaming the topic never sends a `PUT` request. On load, `/api/admin/courses` is fetched 3 times while `courseCache`/`streamCache`/`subjectCache` are not refreshed by `load*()`.
- **Recommended Fix**: Trigger `PUT` when `newName !== name || String(newBloom) !== String(bloomId)`, deduplicate startup calls, and keep caches synced.

#### `BUG-039` — Mixed Relative vs Absolute URLs Break `file://` Opening & Non-Root Hosting
- **Severity**: `Medium` | **Status**: `Deferred` (legacy HTML; production UI is React Native)
- **Locations**: `index.html:2618, 2713, 2817, 2897, 3001, 3084`, `admin.html:300`, `setup_windows.bat:76`, `setup_network.py:162`
- **Symptom / Root Cause**: Setup scripts instruct users to "Open index.html in your browser", but opening via `file://` fails on all relative `/api/...` calls in `index.html` and `admin.html`.
- **Recommended Fix**: Always access the UI via `http://localhost:5000` (served by Flask), and standardize frontend API base URL resolution through `config.js`.

#### `BUG-040` — Stubbed Statistics Action in `index.html`
- **Severity**: `Low` | **Status**: `Deferred` (legacy HTML; production UI is React Native)
- **Locations**: `index.html:2312-2314`
- **Symptom / Root Cause**: `showStats()` only invokes `alert('Statistics page will be implemented next!')`.
- **Recommended Fix**: Implement the statistics view or hide/disable the placeholder link until ready.

---

### Setup, Configuration & Deployment

#### `BUG-041` — Hardcoded Private LAN IP (`192.168.0.102`) Breaks EC2/HTTPS & Other Machines
- **Severity**: `High` | **Status**: `Deferred` (legacy `config.js` HTML clients; confirm `.NET` URL via env separately)
- **Locations**: `config.js:7-33`, `app/services/net_backend_service.py:90`
- **Symptom / Root Cause**: `config.js` hardcodes `http://192.168.0.102:5125` and `http://192.168.0.102:5000`. On EC2 (`https://qgen.microsage.in`) or any other machine, browser requests fail due to unreachable private IPs or HTTPS-to-HTTP mixed-content blocking.
- **Recommended Fix**: Default Flask URLs in `config.js` to `window.location.origin` (relative paths) and make `.NET` backend URL configurable per environment (or reverse-proxied through Nginx).

#### `BUG-042` — Missing Setup & Documentation-Referenced Files (`env.template`, `start_server.bat`/`.sh`)
- **Severity**: `High` | **Status**: `Deferred` (local setup docs; does not affect live EC2 APIs)
- **Locations**: `setup_windows.bat:54`, `setup_env.py:15-20`, `NETWORK_SETUP.md:11, 16`, `README.md:51`, `ENVIRONMENT_SETUP.md:9`
- **Symptom / Root Cause**: `setup_env.py` exits with `[ERROR] env.template file not found`, `setup_windows.bat` fails silently copying `env.template`, and `NETWORK_SETUP.md` references non-existent `start_server.bat` and `start_server.sh`.
- **Recommended Fix**: Commit a sanitized `env.template` (with placeholder values only), check `%errorLevel%` in `setup_windows.bat`, and either add `start_server.bat`/`.sh` or update `NETWORK_SETUP.md`.

#### `BUG-043` — Broken Docker / Docker Compose Setup & Committed DB Password
- **Severity**: `High` | **Status**: `Open`
- **Locations**: `Dockerfile:7-17`, `docker-compose.yml:1, 9, 15, 24-38, 50-51`
- **Symptom / Root Cause**:
  - `docker-compose.yml` bind-mounts `./database`, `./nginx.conf`, and `./ssl`, none of which exist in the repository (missing `./nginx.conf` creates a directory and crashes Nginx).
  - Hardcoded `SA_PASSWORD` / `DB_PASSWORD` (`YourStrong@Passw0rd`) is committed in `docker-compose.yml`.
  - `Dockerfile` omits `unixodbc-dev` and `msodbcsql17` required by `pyodbc` / `db_service.py`.
  - Missing `.dockerignore` causes `COPY . .` to bake local `.env`, `.git/`, `venv/`, `logs/`, and `app/images.zip` into images.
  - `docker-compose.yml` omits `NET_BACKEND_URL`, `JWT_SECRET`, and a `sqlserver` healthcheck condition.
- **Recommended Fix**: Add `.dockerignore`, install ODBC Driver 17 in `Dockerfile`, move secrets to `.env` substitution, add `sqlserver` healthcheck, and provide sample `./nginx.conf` / `./database` directories or mark `nginx` optional via Compose profiles.

#### `BUG-044` — EC2 Waitress Binds `0.0.0.0` Publicly & Uses Default 4-Thread Pool
- **Severity**: `Medium` | **Status**: `Resolved`
- **Locations**: `deploy/ec2/gt-question-gen.service`
- **Symptom / Root Cause**: `gt-question-gen.service` binds `--host=0.0.0.0` despite Nginx proxying `127.0.0.1:5000` and warning not to expose port 5000. Waitress defaults to 4 threads, which can saturate quickly during slow OpenAI/diagram calls (Nginx timeout is `300s`) combined with 1-second progress polling.
- **How It Was Tackled**: EC2 unit now uses `--host=127.0.0.1 --threads=16`. Dockerfile still binds `0.0.0.0` for container networking (intentional).

#### `BUG-045` — `setup_network.py` Uses Deprecated `ifconfig` & Overwrites Git-Tracked `config.js`
- **Severity**: `Medium` | **Status**: `Deferred` (local HTML networking setup; not used by RN/.NET production)
- **Locations**: `setup_network.py:39, 114-116`
- **Symptom / Root Cause**: `ifconfig` is not installed by default on modern Ubuntu EC2 images (`ip addr` is standard), and running `setup_network.py` dirties the tracked `config.js` with developer-specific LAN IPs.
- **Recommended Fix**: Add `ip addr` fallback on Linux and generate an untracked `config.local.js` (or inject runtime config from Flask).

#### `BUG-046` — `.gitignore` Gaps & Tracked Binary Artifact (`app/images.zip`)
- **Severity**: `Medium` | **Status**: `Resolved` (ignore rules added; untrack `app/images.zip` from git index on next commit if still tracked)
- **Locations**: `.gitignore`
- **Symptom / Root Cause**: `.gitignore` ignores `*.log` but not `logs/`, `config.env`, `.env.*`, `*.pem`/`*.crt`, or `app/images.zip` (currently committed).
- **How It Was Tackled**: Added `logs/`, `config.env`, `.env.*`, `*.pem`, `*.crt`, and `app/images.zip` to `.gitignore`.

#### `BUG-047` — `setup_windows.bat` Ignores Command Failures
- **Severity**: `Low` | **Status**: `Deferred` (local Windows setup script; not on live path)
- **Locations**: `setup_windows.bat:44, 54, 63`
- **Symptom / Root Cause**: Does not check `%errorLevel%` after `pip install`, `copy env.template .env`, or `python setup_network.py`, always printing "Hybrid setup completed successfully!".
- **Recommended Fix**: Check `if %errorLevel% neq 0` after each critical step and exit with a clear error message.

---

## Part 3: Template for Logging New Bugs

Copy and paste the block below when tracking a new bug or documenting a fix:

```markdown
#### `BUG-XXX` — Short Descriptive Title
- **Severity**: `Critical | High | Medium | Low` | **Status**: `Open | In Progress | Resolved`
- **Reported Date**: YYYY-MM-DD | **Resolved Date**: YYYY-MM-DD (if resolved)
- **Locations**: `path/to/file.py:line-range`
- **Symptom / Root Cause**:
  - What happened and why (include exact error message, HTTP status, or reproduction steps).
- **How It Was Tackled / Recommended Fix**:
  - Concrete change made (or planned) to resolve the bug.
- **Verification**:
  - How the fix was tested (endpoint call, UI flow, unit test, or log check).
```
