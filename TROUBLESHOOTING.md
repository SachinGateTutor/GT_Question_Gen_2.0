# Troubleshooting Guide — GT Question Generator 2.0

Practical Symptom -> Root Cause -> Fix runbook covering local setup, authentication, OpenAI, diagram rendering, `.NET` / SQL Server, and Docker / EC2 deployments.

For deeper engineering root-cause analysis and code line references, see [bugs.md](bugs.md).

---

## 1. Environment & Startup Issues

### `env.template file not found` when running `setup_env.py` or `setup_windows.bat`
- **Root Cause**: `env.template` is referenced by `setup_env.py` and `setup_windows.bat` but is missing from the repository (`BUG-042`).
- **Fix**: Create `.env` manually in the project root with the required keys:
  ```env
  OPENAI_API_KEY=your_openai_api_key
  NET_BACKEND_URL=http://localhost:5125
  JWT_SECRET=your_strong_jwt_secret
  FLASK_HOST=0.0.0.0
  FLASK_PORT=5000
  FLASK_ENV=development
  ```

### App crashes immediately on import with `OPENAI_API_KEY` error
- **Root Cause**: `app/services/ai_explanation_service.py` instantiates `AIExplanationService()` (and acquires an OpenAI client) at module import time (`BUG-028`).
- **Fix**: Ensure `.env` exists in the project root with a valid `OPENAI_API_KEY` (or export `OPENAI_API_KEY` in your shell) before starting `python app\main.py`.

### `ModuleNotFoundError: No module named 'safe_io'` or `No module named 'services'`
- **Root Cause**: `app/main.py` and `app/services/openai_service.py` expect `app/` to be on `sys.path`.
- **Fix**: Run either `python app\main.py` from the project root, or `cd app` before running `python main.py` / `waitress-serve --host=0.0.0.0 --port=5000 main:app`. In Docker/systemd, set `PYTHONPATH=/app/app` and `WORKDIR /app/app`.

### `pyodbc.Error: Data source name not found` / `ODBC Driver 17 for SQL Server` missing
- **Root Cause**: `app/services/db_service.py` requires **ODBC Driver 17 for SQL Server**, which is not installed by default on Linux/Docker or fresh Windows machines.
- **Fix**:
  - **Windows**: Download and install *Microsoft ODBC Driver 17 for SQL Server*.
  - **Ubuntu / Docker**: Install Microsoft's `msodbcsql17` and `unixodbc-dev` packages before running SQL-backed endpoints.

### `UnicodeEncodeError: 'charmap' codec can't encode character` on Windows
- **Root Cause**: Legacy Windows console encoding (`cp1252`) fails when logging Unicode characters from OpenAI responses or `.NET` error bodies.
- **Fix**: `app/main.py` forces UTF-8 stdio automatically on startup (`RES-001`). If running standalone scripts, set `$env:PYTHONIOENCODING="utf-8"` in PowerShell or `chcp 65001` in Command Prompt.

---

## 2. Authentication & Frontend Connectivity

### All UI actions return `401 Unauthorized` (`Authorization token is missing`)
- **Root Cause**: Flask enforces `@token_required` (HS256 JWT) on all `/api/*` endpoints except `/api/health`, while `index.html`, `review.html`, and `admin.html` do not currently attach an `Authorization: Bearer <token>` header (`BUG-001`).
- **Fix**:
  - For API testing, call endpoints with `Authorization: Bearer <valid_HS256_token>` signed with `JWT_SECRET` (or `SECRET_KEY`), or use Swagger UI at `http://localhost:5000/api-docs` and click **Authorize**.
  - For browser UI usage, integrate token injection (`Authorization: Bearer <token>`) in frontend `fetch()` calls (tracked in `BUG-001`).

### Browser fails to connect / requests hang on `192.168.0.102`
- **Root Cause**: `config.js` hardcodes `http://192.168.0.102:5125` and `http://192.168.0.102:5000` (`BUG-041`), and `net_backend_service.py` defaults to `http://192.168.0.102:5125` if `NET_BACKEND_URL` is unset.
- **Fix**:
  - Run `python setup_network.py` to update `config.js` to your current machine's IP, or edit `config.js` directly to point to `http://localhost:5000` and your active `.NET` backend URL.
  - Ensure `NET_BACKEND_URL` is set in `.env`.

### Relative `/api/...` calls fail when double-clicking `index.html`
- **Root Cause**: Opening `index.html` via `file://` breaks relative endpoints (`/api/analyze-topic`, `/api/generate-random`, `/api/generation-progress/...`) and `admin.html` (`/api/admin/...`) (`BUG-039`).
- **Fix**: Always open the app through Flask at `http://localhost:5000`, `http://localhost:5000/review.html`, and `http://localhost:5000/admin.html`.

### Mixed-content errors on HTTPS (e.g., `https://qgen.microsage.in`)
- **Root Cause**: Browser blocks `http://` calls to `:5000` or `:5125` from an `https://` page (`BUG-041`).
- **Fix**: Serve both Flask and `.NET` endpoints over HTTPS (via Nginx reverse proxy) and update `config.js` to use HTTPS / same-origin URLs.

### `415 Unsupported Media Type` on Admin `DELETE` requests
- **Root Cause**: All 4 `/api/admin/*/<id>` `DELETE` routes call `request.get_json()` before checking `request.method == 'DELETE'` (`BUG-010`).
- **Fix**: Until fixed in code, include `-H "Content-Type: application/json" -d "{}"` on `DELETE` requests to `/api/admin/*/<id>`.

---

## 3. OpenAI & Question Generation Issues

### OpenAI returns `404` / `400` on model IDs (`gpt-6-luna`, `gpt-6.1-terra`, `gpt-6-sol`) or `reasoning_effort`
- **Root Cause**: `openai_service.py` and `ai_explanation_service.py` hardcode custom model IDs and pass `reasoning_effort="none"` (`BUG-031`).
- **Fix**: Ensure your `OPENAI_API_KEY` (and `OPENAI_BASE_URL`, if using a proxy/gateway) has access to those model IDs, or update model selection in `app/services/openai_service.py` and `app/services/ai_explanation_service.py`.

### OpenAI `429 Too Many Requests` / Quota Exceeded
- **Root Cause**: Rate limit or exhausted billing credits on the configured `OPENAI_API_KEY`.
- **Fix**: Check billing/usage on your OpenAI account. `openai_service.py` includes exponential backoff for transient rate limits, but quota exhaustion requires updating credits or rotating the key in `.env`.

### Generated question fails with answer-letter or consistency errors
- **Root Cause**: The parser rejects contradictions between `Answer:` and `Explanation:` (`RES-009`), or maps text answers starting with A–D incorrectly (`BUG-021`).
- **Fix**: Retry the request; check Flask logs for `answer` / `explanation` validation details and verify the prompt/topic wording.

---

## 4. Diagram Rendering Issues

### Graphviz fails with `ExecutableNotFound: failed to execute PosixPath('dot')`
- **Root Cause**: Python package `graphviz` is installed, but the OS-level Graphviz `dot` binary is missing or not on `PATH`.
- **Fix**:
  - **Windows**: Install Graphviz from [graphviz.org/download](https://graphviz.org/download/) and add `C:\Program Files\Graphviz\bin` to System `PATH`, then restart your terminal.
  - **Ubuntu / Debian**: `sudo apt-get install -y graphviz` (already included in `Dockerfile`).
  - Verify with `dot -V`.

### Plotly fails when exporting static PNGs (`kaleido` / Chromium error)
- **Root Cause**: `plotly_renderer.py` uses `kaleido==1.5.0`, which requires a compatible Chrome/Chromium binary.
- **Fix**: Install Chrome/Chromium on the host (or run Kaleido's Chromium download helper if applicable) and ensure `scikit-learn`, `numpy`, and `pandas` from `requirements.txt` are installed.

### `tkinter` / `TclError: no display name` on Linux or EC2
- **Root Cause**: `turtle_renderer.py` requires `tkinter` and an X11 GUI display.
- **Fix**: `app/main.py` already forces `MPLBACKEND=Agg` and `diagram_service_new.py` lazily imports `turtle_renderer` so startup succeeds (`RES-002`). Avoid selecting `turtle` on headless servers; use `matplotlib`, `graphviz`, `networkx`, or `schemdraw` instead.

### Diagram URL returns `404 Not Found` (`/static/images/*.png`)
- **Root Cause**:
  - `app/static/images` directory does not exist, OR
  - Random generation via `app/services/random_generation_service.py` writes to `app/services/static/images/` instead of `app/static/images/` (`BUG-020`), OR
  - Diagram rendering failed (the app intentionally sets `diagram_image_url: null` instead of showing a fake placeholder — `RES-007`).
- **Fix**: Ensure `app/static/images` exists and is writable by the Flask process user; check Flask logs for renderer errors or `BUG-020` path mismatches.

### Seaborn or Pillow produces a blank white or `"Pillow Diagram"` placeholder image
- **Root Cause**: `seaborn_renderer.py` closes the figure before `plt.savefig(output_path)`, and `pillow_renderer.py` does not expose `buffer`/`output_path` to generated code (`BUG-024`).
- **Fix**: See `BUG-024` in [bugs.md](bugs.md) for the required renderer fix.

---

## 5. `.NET` Backend & SQL Server Issues

### `/api/health` returns `"status": "degraded"` / `"net_backend": "disconnected"`
- **Root Cause**: The `.NET` backend service on port `5125` is not running, unreachable over the network, or `NET_BACKEND_URL` in `.env` points to the wrong IP/port.
- **Fix**:
  1. Verify the `.NET` backend is running and listening on port `5125`.
  2. Test connectivity from the Flask host: `curl http://<NET_HOST>:5125/api/question-master/ai-service-status`.
  3. Update `NET_BACKEND_URL` in `.env` and ensure Windows Firewall / EC2 Security Groups allow port `5125`.

### `CK_QM_QType` / SQL `CHECK constraint` error when storing a question in `.NET`
- **Root Cause**: The `question_type_id` sent to `/api/question-master` does not match an allowed value in the SQL Server `CHECK` constraint on `QuestionMaster`.
- **Fix**: Confirm valid `question_type_id` values from the `.NET` `/api/Types/question` endpoint before calling `/api/generate-question`.

### Questions stored under wrong stream / shard
- **Root Cause**: The `.NET` backend may return a default shard `streamId` (`173`) on Step 1. `net_backend_service.py` overrides this with the request's `stream_id` (`RES-010`).
- **Fix**: Always pass an explicit, valid positive integer `stream_id` in the request payload (or JWT claim).

---

## 6. Docker & EC2 Deployment Issues

### `docker-compose up` fails on Nginx mount (`./nginx.conf` is a directory)
- **Root Cause**: `docker-compose.yml` mounts `./nginx.conf`, `./ssl`, and `./database`, which do not exist in the repository (`BUG-043`).
- **Fix**: Create `./database`, `./ssl`, and a valid `./nginx.conf` (you can adapt `deploy/ec2/nginx-qgen.microsage.in.conf.example`) before running `docker-compose up`, or start only the Flask service (`docker-compose up app`).

### Requests time out (`504 Gateway Timeout`) during slow batch or diagram generation
- **Root Cause**: Default Waitress thread pool is 4 threads (`BUG-044`), which can fill up when slow OpenAI/diagram calls run alongside 1-second progress polling, or reverse proxy read timeouts are too short.
- **Fix**:
  - Increase Waitress threads (e.g., `waitress-serve --host=127.0.0.1 --port=5000 --threads=16 main:app`).
  - Keep Nginx `proxy_read_timeout 300s;` as shown in `deploy/ec2/nginx-qgen.microsage.in.conf.example`.

### EC2 `systemd` service fails to start (`gt-question-gen.service`)
- **Root Cause**: Path mismatch (service assumes `/opt/GT_Question_Gen_2.0`), missing `.env`, or wrong permissions for `ubuntu:ubuntu`.
- **Fix**: Inspect logs with:
  ```bash
  sudo journalctl -u gt-question-gen -n 100 --no-pager
  ```
  Verify `/opt/GT_Question_Gen_2.0/.env`, `/opt/GT_Question_Gen_2.0/venv/bin/waitress-serve`, and ownership of `app/static/images` and `logs/`.
