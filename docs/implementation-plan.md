# PROBE implementation plan

Date: 2026-12-24 · Starting point: clean repository with README only.

## Phase 1 — Foundation

- [x] Inspect repository and development runtimes.
- [x] Record architecture decisions and system boundaries.
- [x] Define measurable acceptance criteria and staged delivery.
- [x] Establish project overview and development conventions.
- [x] Scaffold FastAPI backend, SQLite project persistence, and health/project CRUD routes.
- [x] Scaffold React/TypeScript project workspace with create, edit, delete, search, refresh, and API connection state.
- [x] Add local configuration examples and setup instructions.
- [x] Add focused backend contract tests; run those and a frontend production build.
- [x] Add local demo API with CRUD, simulated bearer authentication, deterministic defect cases, and generated OpenAPI document.
- [x] Add persisted test cases and results, approval plus mutation confirmation, loopback-only HTTPX execution, response schema/assertion checks, and a live five-defect validation script.
- [x] Add dedicated Test Runner and Defect Reports screens, persisted run history, severity/state/confidence filters, and links from defect records to their saved test evidence.
- [x] Add project/run-scoped JSON, CSV, Markdown, and printable HTML exports with formula protection, HTML escaping, and credential redaction.

## Delivery sequence

1. **Foundation and contracts:** FastAPI app, health route, SQLite initialization, project CRUD, typed frontend shell, environment example, lint/build configuration.
2. **Specifications and demo:** safe JSON/YAML OpenAPI loading, OpenAPI 3 and Swagger 2 normalization, persisted endpoint extraction, demo API and matching spec. Implemented; additional UI/API integration remains in later slices.
3. **Agent planning:** provider interface (mock first), optional Ollama/OpenAI adapters, structured documentation and test proposals, persisted session timeline.
4. **Approval and execution:** edit/review/approve workflow, local target policy, bounded HTTPX runner, response/schema/assertion validation, evidence persistence.
5. **Reports and integrated workspace:** defect evidence, JSON/CSV/Markdown/HTML exports, project explorer, runner, history and settings UI.
6. **Hardening and academic docs:** focused tests, security review, reproducible evaluation harness, diagrams, setup and demo instructions, measured results.

## Acceptance criteria

- A clean checkout can install dependencies and start backend, frontend, and demo API with documented commands.
- Health and project CRUD return typed responses and persist across backend restarts in SQLite.
- Valid OpenAPI 3 JSON/YAML and Swagger 2 input yields deterministic endpoint/method/parameter/body/response extraction; malformed input returns actionable errors.
- AI provider absence does not block parsing, browsing, manual test authoring, approved execution, or report export.
- Generated test proposals validate against a strict schema and remain unexecutable until persisted approval; mutating methods require explicit additional confirmation.
- The runner blocks non-allowlisted targets, credentials in target URLs, unsafe redirects, excessive timeouts and concurrency; it records actual request/response evidence.
- Response status, JSON schema, headers, and supported assertions are evaluated deterministically.
- Reports are generated from persisted results and contain no provider secrets.
- No dashboard metric or test result is fabricated; empty data is shown as empty/zero.
- Automated tests cover parser behavior, approval enforcement, execution restrictions, validation, persistence, providers, and report output. Verification is run and recorded per phase.

## Verification policy

Use the repository's `rtk` command prefix for shell commands as required by the workspace instructions. Run focused tests and static checks after each relevant implementation slice; record exact commands and outcomes in the final project report. Do not mark a workflow complete based on a mock UI or unexecuted command.

## Risks to resolve during implementation

- Specification references (`$ref`) and Swagger 2 conversion need bounded, local-only resolution to avoid network fetching and recursive expansion.
- DNS rebinding and IPv4/IPv6 aliases require server-side resolution checks at execution time.
- API responses and descriptions are untrusted content; they must not be interpreted as orchestration instructions.
- Evaluation scores must come from the checked-in reproducible benchmark, with sample size and limitations stated.
