# Changelog — GT Question Generator 2.0

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Added
- Project documentation suite:
  - `start.md` — step-by-step local startup guide (virtual environment, `.env`, `config.js`, Flask, Waitress, and Docker).
  - `bugs.md` — living bug tracker capturing 12 already-resolved fixes (`RES-001`–`RES-012`), 47 audited open issues (`BUG-001`–`BUG-047`) with exact file/line citations and recommended fixes, and a reusable bug entry template.
  - `ARCHITECTURE.md` — hybrid Python Flask + `.NET` Backend + SQL Server architecture guide, Mermaid diagrams, service/renderer reference, and deployment topologies.
  - `API.md` — complete reference for all 27 Flask endpoints, JWT auth contract, Swagger UI, and known contract quirks.
  - `TROUBLESHOOTING.md` — symptom-based diagnostic runbook for setup, auth, OpenAI, diagram renderers, `.NET`/SQL Server, and Docker/EC2.
  - `CHANGELOG.md` — structured change history and release guidelines.

### Changed & Hardened (Recent Codebase Improvements)
- **JWT Authentication (`RES-005`)**: Enforced cryptographic HS256 JWT verification (`@token_required` via `PyJWT`) across Flask API endpoints.
- **Windows Console Unicode Safety (`RES-001`)**: Added `app/safe_io.py` (`safe_print()`), UTF-8 stdio reconfiguration on `win32`, and `_log_safe()` in `app/services/net_backend_service.py`.
- **Headless Linux / EC2 Compatibility (`RES-002`)**: Forced `MPLBACKEND=Agg` before diagram imports and switched `turtle_renderer` to lazy on-demand import in `app/services/diagram_service_new.py`.
- **Static Route & Swagger Protection (`RES-004`)**: Excluded Swagger/API paths and blocked dotfiles (e.g., `.env`) in Flask's catch-all static route.
- **Image Monitor Reliability (`RES-003`)**: Restricted PNG polling to `project_root` and `project_root/app` only (preventing `venv/` crashes) and introduced atomic `.incoming` staging + `.replace()`.
- **Question Quality & Bias Controls (`RES-007`, `RES-008`, `RES-009`, `RES-012`)**:
  - Added MCQ option shuffling with placeholder-safe explanation letter remapping (`apply_mcq_option_shuffle()`).
  - Added answer-explanation consistency verification and fail-fast handling for unmappable answers.
  - Removed misleading placeholder diagrams on render failure and added self-healing diagram replacement in `/api/generate`.
  - Preserved original Schemdraw source across progressive self-healing retries with `_schemdraw_compiles()` and word-boundary regexes.
  - Normalized topic analysis totals (`8–100`) and gated non-coding subjects to `0` code questions.
- **`.NET` Backend Integration Hardening (`RES-010`)**:
  - Removed silent `"Programming"` fallback on failed subject/topic lookups.
  - Preserved request `streamID` for shard routing on Step 2 (`/api/mcq/add`), clamped `generationID` to int32, and stored explanations inline via `htmlExplanation`.
- **Production Serving (`RES-011`)**: Aligned Python 3.13 across local, Docker, and EC2 `systemd` + Waitress + Nginx (`deploy/ec2/`), disabled dev reloader by default, and restricted API key debug logging (`RES-006`).

---

## [2.0.0]

### Added
- **Hybrid Architecture**: Python Flask AI/diagram service (`app/main.py`, port `5000`) integrated with `.NET` Backend API (port `5125`) and SQL Server (`GTQuestionDB`).
- **Two-Stage OpenAI Question Generation (`app/services/openai_service.py`)**:
  - Dynamic diagram library selection followed by subject-aware MCQ, code, and diagram generation.
  - Multi-tier model routing (`gpt-6-luna`, `gpt-6.1-terra`, `gpt-6-sol`) based on task type and difficulty.
- **8-Library Diagram Rendering Engine (`app/services/diagram_service_new.py`, `app/services/renderers/`)**:
  - Support for `schemdraw`, `matplotlib`, `graphviz`, `networkx`, `plotly`, `seaborn`, `pillow`, and `turtle`.
  - Automated AI code repair retries on syntax/runtime errors.
- **Advanced Question Workflows**:
  - Context-Dependent Question (CDQ) passage + 4-question generation (`/api/generate_cdq`).
  - AI topic analysis (`/api/analyze-topic`) and asynchronous weighted random batch generation (`/api/generate-random`, `/api/generation-progress/<id>`, `/api/stop-generation/<id>`).
  - Standalone Bloom's Taxonomy detector (`app/services/bloom_detector.py`).
  - "PragyaAI" structured 7-section tutoring explanations (`app/services/ai_explanation_service.py`, `/api/explain-question`).
- **Web Frontends & API Docs**:
  - `index.html` (generator UI), `review.html` (review/moderation + PragyaAI UI), and `admin.html` (master data CRUD).
  - Flasgger Swagger 2.0 UI at `/api-docs` and `/apispec.json`.
- **Setup & Deployment Assets**:
  - `setup_windows.bat`, `setup_env.py`, `setup_network.py`, `Dockerfile`, `docker-compose.yml`, and EC2 `systemd`/Nginx templates (`deploy/ec2/`).

---

## Guidelines for Updating This Changelog

1. Add new entries under `## [Unreleased]` grouped by `Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`, and `Security`.
2. When fixing a tracked bug from [bugs.md](bugs.md), reference its ID (for example: `Fixed admin DELETE 415 error (BUG-010)`), and update the bug's status to `Resolved` in `bugs.md`.
3. When cutting a release, move `[Unreleased]` entries under a new version heading (`## [X.Y.Z] - YYYY-MM-DD`).
