# Architecture Guide — GT Question Generator 2.0

GT Question Generator 2.0 uses a **hybrid architecture** combining a static HTML/JS frontend, a **Python Flask** service for AI question generation and dynamic diagram rendering, a **.NET Backend** for primary data storage and master-data retrieval, and **SQL Server** for persistence.

---

## 1. High-Level System Architecture

```mermaid
flowchart LR
    subgraph browser [Browser Frontend]
        indexUI["index.html (Generator)"]
        reviewUI["review.html (Review & PragyaAI)"]
        adminUI["admin.html (Master Data CRUD)"]
        cfgJS["config.js"]
    end

    subgraph flaskApp [Python Flask Service :5000]
        mainPy["app/main.py (Routes, JWT, Swagger)"]
        openaiSvc["openai_service.py"]
        explainSvc["ai_explanation_service.py"]
        diagramSvc["diagram_service_new.py + 8 Renderers"]
        randomSvc["random_generation_service.py"]
        bloomSvc["bloom_detector.py"]
        netSvc["net_backend_service.py"]
        dbSvc["db_service.py (Legacy SQL)"]
        imgMon["Image Monitor Thread"]
    end

    subgraph external [External Services & Persistence]
        openaiAPI["OpenAI API"]
        dotnetAPI[".NET Backend API :5125"]
        sqlDB["SQL Server (GTQuestionDB)"]
        staticImgs["app/static/images/*.png"]
    end

    cfgJS --> indexUI
    cfgJS --> reviewUI

    indexUI --> mainPy
    indexUI --> dotnetAPI
    reviewUI --> mainPy
    reviewUI --> dotnetAPI
    adminUI --> mainPy

    mainPy --> openaiSvc
    mainPy --> explainSvc
    mainPy --> diagramSvc
    mainPy --> randomSvc
    mainPy --> bloomSvc
    mainPy --> netSvc
    mainPy --> dbSvc
    mainPy --> imgMon

    openaiSvc --> openaiAPI
    explainSvc --> openaiAPI
    bloomSvc --> openaiAPI
    diagramSvc --> staticImgs
    imgMon --> staticImgs

    netSvc --> dotnetAPI
    dotnetAPI --> sqlDB
    dbSvc --> sqlDB
```

### Responsibilities by Tier
- **Frontend (`index.html`, `review.html`, `admin.html`, `config.js`)**:
  - Served directly by Flask (`/` and `/<path:filename>`).
  - `index.html` fetches reference dropdowns (courses, streams, sections, subjects, topics, difficulty/Bloom levels) and saved questions from the **.NET Backend (`:5125`)**, while calling **Python Flask (`:5000`)** for single question generation, CDQ generation, topic analysis, and random batch generation (polling progress every 1 second).
  - `review.html` fetches/filters AI-generated questions and approves/discards them via **.NET Backend (`:5125`)**, and calls **Flask** (`/api/explain-question`) for "Ask PragyaAI" explanations.
  - `admin.html` manages courses, streams, subjects, and topics via Flask `/api/admin/*` endpoints backed by legacy direct SQL Server access (`db_service.py`).
- **Python Flask Service (`app/main.py`, port `5000`)**:
  - Hosts 27 HTTP routes plus Swagger UI (`/api-docs`, `/apispec.json`).
  - Enforces HS256 JWT authentication via `@token_required` on all API routes except `/api/health`.
  - Runs AI orchestration (OpenAI), dynamic diagram rendering (8 Python libraries), Bloom taxonomy detection, background random batch generation, and PNG file monitoring.
- **.NET Backend Service (port `5125`)**:
  - Primary source of truth for courses, streams, sections, subjects, topics, and generated questions.
  - Handles multi-shard/stream storage (`POST /api/question-master` followed by `POST /api/mcq/add`) and Entity Framework database management.
- **SQL Server (`GTQuestionDB`)**:
  - Stores master tables (`CourseMaster`, `StreamMaster`, `SubjectMaster`, `TopicMaster`), lookup tables (`QuestionType`, `BloomLevel`, `DifficultyLevel`, `SectionType`), and question tables (`QuestionMaster`, `MCQQuestion`, `QuestionExplanation`, CDQ passages/questions).

---

## 2. Core Request Flows

### Single / .NET-Integrated Question Generation (`/api/generate-question`)

```mermaid
sequenceDiagram
    participant Client as Client / .NET / UI
    participant Flask as app/main.py
    participant Net as .NET Backend :5125
    participant OpenAI as openai_service.py
    participant Render as diagram_service_new.py

    Client->>Flask: POST /api/generate-question (Bearer JWT)
    Flask->>Net: Lookup subject, topic, stream metadata
    Net-->>Flask: Metadata + optional topic_summary
    Flask->>OpenAI: Stage 1: Select best diagram library (if diagram required)
    OpenAI-->>Flask: Library name + reason
    Flask->>OpenAI: Stage 2: Generate MCQ + explanation + diagram Python code
    OpenAI-->>Flask: Parsed, shuffled, consistency-checked MCQ
    opt Diagram or Option Diagrams Required
        Flask->>Render: render_diagram(code, library, app/static/images)
        Render-->>Flask: /static/images/<lib>_<uuid>.png (with self-healing retries)
    end
    Flask->>Net: Step 1: POST /api/question-master
    Net-->>Flask: questionId, jkuh
    Flask->>Net: Step 2: POST /api/mcq/add (options, images, htmlExplanation)
    Net-->>Flask: Stored confirmation
    Flask-->>Client: 200 JSON (question data + image URLs + question_id)
```

### Async Random Batch Generation (`/api/analyze-topic` -> `/api/generate-random`)
1. `POST /api/analyze-topic`: Fetches topic metadata from `.NET` and calls `ai_analyze_topic()` to recommend a question mix (`total_questions`, `diagram_questions`, `option_diagram_questions`, `text_only_questions`, `code_questions`), normalized to `8-100` questions with non-coding subjects gated to `0` code questions.
2. `POST /api/generate-random`: Creates an entry in the in-memory `active_generations` dictionary and spawns a background daemon thread (`generate_questions_background`) that allocates weighted `(difficulty_level_id, bloom_level_id)` pairs via `difficulty_prompts.build_question_level_plan()`, generates each question, renders diagrams, and stores each question in `.NET`.
3. `GET /api/generation-progress/<generation_id>`: Polled every 1 second by `index.html` to display live progress and generated items (no SSE/WebSocket is used).
4. `POST /api/stop-generation/<generation_id>`: Sets a stop flag on the active session so the worker thread terminates cleanly after its current item.

### Context-Dependent Questions (`/api/generate_cdq`)
- Calls `openai_service.generate_cdq_complete()` to generate a shared reading/scenario passage followed by 4 linked MCQs (`generate_cdq_passage()` -> `generate_cdq_questions()` -> `parse_cdq_response()`), then stores the passage and questions in SQL Server via `db_service.store_cdq_question()`.

---

## 3. Codebase & Service Layer Breakdown

| File | Responsibility |
| :--- | :--- |
| `app/main.py` | Flask app initialization, UTF-8 stdio guard, `MPLBACKEND=Agg`, CORS, Flasgger Swagger UI, `@token_required` JWT auth, 27 API/static routes, and background image monitor thread. |
| `app/safe_io.py` | `safe_print()` helper that writes UTF-8 bytes directly to `stdout`/`stderr` buffers to avoid Windows `cp1252` `UnicodeEncodeError`. |
| `app/image_monitor.py` | Watchdog-based file monitor class (`ImageMonitor`) for moving generated `.png` diagrams safely into `app/static/images/` using `.incoming` staging. |
| `app/services/openai_service.py` | OpenAI client wrapper, multi-tier model routing (`gpt-6-luna`, `gpt-6.1-terra`, `gpt-6-sol` with `reasoning_effort="none"`), prompt builders (programming, diagram, regular, CDQ), response parser, option shuffler + explanation letter rewriter, answer-explanation consistency checker, topic analyzer, and AI diagram code repair/replacement. |
| `app/services/diagram_service_new.py` | Facade that auto-detects diagram libraries when unspecified, lazily imports `turtle_renderer` (headless safety), generates `{library}_{uuid8}.png` filenames, and dispatches to the 8 renderers. |
| `app/services/ai_explanation_service.py` | "PragyaAI" tutoring service generating 7 structured JSON fields (`step_by_step_solution`, `why_correct`, `why_incorrect`, `key_concepts`, `learning_tips`, `similar_problems`, `difficulty_analysis`) plus difficulty/tips helpers. |
| `app/services/bloom_detector.py` | Standalone Bloom's Taxonomy classifier (Levels 1–6) and direct SQL Server updater (`QuestionMaster.BloomLevelID`). |
| `app/services/net_backend_service.py` | Production HTTP client (`requests.Session`) communicating with the `.NET` backend for two-step question storage, unified subject/topic/stream lookups (aptitude, section, and standard routes), health checks, and generation status. |
| `app/services/db_service.py` | Legacy direct SQL Server data-access layer via `pyodbc` (`ODBC Driver 17 for SQL Server`) supporting admin CRUD, reference lookups, review status updates, and MCQ/CDQ inserts. |
| `app/services/random_generation_service.py` | Standalone `RandomGenerationService` helper for background bulk generation with weighted difficulty/Bloom planning. |
| `app/services/difficulty_prompts.py` | Lookup dictionaries for Difficulty (1–3) and Bloom (1–6), GATE-style distribution weights (`30/40/30`), largest-remainder allocator (`allocate_weighted_counts`), and level prompt blocks. |

---

## 4. Diagram Rendering Subsystem (`app/services/renderers/`)

All 8 renderers accept generated Python code and a target output `.png` path. Six renderers include self-healing retry loops that call `openai_service.ai_correct_diagram_code()` upon syntax or runtime errors.

| Renderer | Primary Use Cases | Execution & Capture | External / System Requirements |
| :--- | :--- | :--- | :--- |
| `schemdraw_renderer.py` | Electronic circuits, logic gates, block diagrams | In-process `exec()` -> `io.BytesIO` buffer -> `.png` (3 retries + progressive element fallbacks) | `schemdraw==0.19`, `matplotlib` (`Agg`) |
| `matplotlib_renderer.py` | Math plots, waveforms, 2D charts, geometry | Temp `.py` in `renderers/temp/` via `runpy.run_path()` -> `plt.savefig` (2 retries) | `matplotlib` (`Agg`), `Pillow` |
| `graphviz_renderer.py` | Flowcharts, state machines, trees, DAGs, ER diagrams | In-process `exec()` + PNG file discovery (2 retries) | `graphviz` Python pkg + OS **`dot`** binary on `PATH` |
| `networkx_renderer.py` | Graphs, topologies, routing networks, social graphs | In-process `exec()` + PNG file discovery (2 retries) | `networkx`, `matplotlib` (`Agg`) |
| `plotly_renderer.py` | Interactive/3D/statistical plots exported as static PNG | In-process `exec()` -> `pio.write_image(fig, output_path)` (2 retries) | `plotly`, **`kaleido`** (Chromium), `numpy`, `pandas`, `scikit-learn` |
| `seaborn_renderer.py` | Statistical distributions, heatmaps, correlation plots | In-process `exec()` -> `plt.savefig` (2 retries) | `seaborn`, `matplotlib` (`Agg`), `pandas`, `numpy` |
| `pillow_renderer.py` | Simple geometric figures and raster shapes | In-process `exec()` (no AI retry) | `Pillow` (`PIL`) |
| `turtle_renderer.py` | Simple educational drawings (stubbed PNG fallback) | Lazily imported; in-process `exec()` | `tkinter` + GUI display (unavailable on headless Linux/EC2) |

> **Security Note**: Currently, all renderers execute LLM-generated Python in-process without subprocess isolation or timeouts. See `BUG-004` in [bugs.md](bugs.md) for remediation guidance.

---

## 5. Authentication & Startup Lifecycle

1. **Startup Sequence (`app/main.py`)**:
   - Configures UTF-8 stdio on Windows (`sys.platform == "win32"`).
   - Loads `.env` via `load_dotenv()` and sets `MPLBACKEND=Agg`.
   - Initializes Flask, `CORS(app)`, `UPLOAD_FOLDER = app/static/images`, and Flasgger Swagger UI (`/api-docs`).
   - Runs `initialize_app()` on import to ensure `app/static/images` exists and start the background PNG monitor daemon thread (polls `project_root` and `project_root/app` every 2 seconds).
2. **JWT Authentication (`@token_required`)**:
   - Reads `Authorization` header (accepts `Bearer <token>` or raw `<token>`).
   - Verifies HS256 signature and `exp` via `PyJWT` using `JWT_SECRET` (fallback `SECRET_KEY`).
   - Unauthenticated routes: `/`, `/<path:filename>`, `/api/health`, `/api-docs`, `/apispec.json`, `/flasgger_static/*`.

---

## 6. Deployment Topologies

### Local Development (Windows)
- Setup via `setup_windows.bat` or manual `python -m venv venv && pip install -r requirements.txt`.
- Run `.NET` backend on port `5125` and Flask via `python app\main.py` (or `waitress-serve --host=0.0.0.0 --port=5000 main:app` from `app/`) on port `5000`.
- See [start.md](start.md) for step-by-step commands.

### Docker / Docker Compose
- `Dockerfile` uses `python:3.13-slim`, installs `gcc`, `g++`, `graphviz`, `curl`, sets `PYTHONPATH=/app/app` and `WORKDIR /app/app`, and serves Flask via `waitress-serve` with a `/api/health` Docker `HEALTHCHECK`.
- `docker-compose.yml` defines `sqlserver` (`:1433`), `app` (`:5000`), and optional `nginx` (`:80/:443`) on bridge network `gt-network` (the `.NET` backend is deployed externally).
- *(See `BUG-043` in [bugs.md](bugs.md) for known Docker Compose mount and ODBC gaps.)*

### Production EC2 (Ubuntu)
- Managed by `systemd` (`deploy/ec2/gt-question-gen.service`) running `waitress-serve` from `/opt/GT_Question_Gen_2.0/app` with `.env` loaded via `EnvironmentFile`.
- Fronted by Nginx (`deploy/ec2/nginx-qgen.microsage.in.conf.example`) proxying `/` to `http://127.0.0.1:5000` with `proxy_read_timeout 300s` and `client_max_body_size 25m`, with TLS added via Certbot.
