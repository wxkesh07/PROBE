# PROBE

**AI-powered API documentation and test-case assistant** · AGAI-14

PROBE is a local-first workspace for importing an API specification, exploring its endpoints, preparing reviewable test cases, executing approved requests, and reporting evidence-backed results. AI is an optional planning and explanation aid; parsing, approvals, HTTP execution, response validation, and reports remain explicit application operations.

## Project status

The foundation includes a FastAPI backend, SQLite persistence, health and project CRUD routes, and a React project workspace. The implementation plan and architectural decisions are in [`docs/implementation-plan.md`](docs/implementation-plan.md) and [`docs/architecture.md`](docs/architecture.md). Features are not considered complete until they work end to end against the bundled demonstration API.

## Planned stack

- Frontend: React, TypeScript, Vite, Tailwind CSS
- Backend: Python 3.11+, FastAPI, Pydantic, HTTPX, SQLAlchemy, SQLite
- Optional AI: OpenAI-compatible cloud provider or Ollama; deterministic mock for development and evaluation
- Demo service: FastAPI, run locally

## Intended local workflow

1. Start the PROBE backend and frontend, then start the bundled demo API.
2. Create a project and import its OpenAPI JSON or YAML specification.
3. Inspect endpoint details and generate documentation or test proposals.
4. Review and approve each proposed test before execution.
5. Run against an explicitly configured local target, inspect evidence, and export a report.

## Start the local services

Requirements: Python 3.11+ and Node.js 20.19+ (or 22.12+).

Backend (from the repository root, in one terminal):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt
cd backend
python -m uvicorn app.main:app --reload
```

Frontend (from the repository root, in a second terminal):

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The API listens on `http://127.0.0.1:8000`; interactive API docs are at `/docs`. SQLite is initialized on first backend startup at `data/probe.db` (override with `PROBE_DATA_DIR` or `PROBE_DATABASE_URL`). The frontend uses `VITE_API_BASE_URL` at build time, defaulting to `http://127.0.0.1:8000`.

Demo API (from the repository root, in a third terminal):

```powershell
python -m uvicorn demo_api.main:app --reload --port 8001
```

It serves the bundled local API at `http://127.0.0.1:8001`. Create/select a PROBE project, set its base URL to that address, and import [`examples/demo-api.openapi.json`](examples/demo-api.openapi.json). Demo authentication instructions and the five intentional defects are in [`docs/demo-api-defects.md`](docs/demo-api-defects.md). In the selected project, use **Add demo defect checks**, approve the cases (confirm the two write requests), then choose **Run approved**. The runner is restricted to allowlisted loopback IP literals; defaults are `127.0.0.1:8001` and `[::1]:8001`.

Select a project to import a pasted or local OpenAPI 3.x/Swagger 2.0 JSON or YAML file (up to 2 MiB). The backend stores the source and extracts paths, methods, operation metadata, parameters, request bodies, responses, tags, and security requirements. `/api/projects/{id}/endpoints` returns operations from the latest import; earlier imported documents remain stored. `$ref` values are retained as specification data, and PROBE does not fetch external references. YAML anchors and aliases are rejected.

Core specification routes:

- `POST /api/specifications/import` with `{ "project_id": 1, "content": "...", "source_name": "openapi.yaml" }`
- `GET /api/projects/{id}/endpoints`
- `GET /api/endpoints/{id}`

The **Test Runner** screen filters persisted cases by method, category, approval, and selected-run result; run history opens saved response evidence. The **Defect Reports** screen filters findings by severity, state, confidence, and text, and each finding links to its originating test result. Defects are created from completed failed checks with actual HTTP evidence; transport errors are kept as test errors rather than being reported as confirmed defects.

The **Reports** screen exports project history or one saved run as JSON, CSV, Markdown, or printable HTML. Raw spec content and credential-shaped values are excluded or redacted. See [`docs/reporting.md`](docs/reporting.md).

Run all backend, parser, runner, and demo API checks from the repository root with `python -m pytest -q backend/tests demo_api/tests`. After starting both local services, validate all five defects through the persisted PROBE runner with `python scripts/validate_demo_workflow.py`.

## Development

See the implementation plan for staged acceptance criteria and verification commands. Never commit credentials; use `.env.example` for names and safe defaults only.
