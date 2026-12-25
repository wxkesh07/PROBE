# PROBE architecture decisions

Status: initial decisions, 2026-12-24

## System shape

PROBE is a modular monolith: one React client, one FastAPI application, one SQLite database, and a separately runnable local demo API. Backend modules own parsing, agent orchestration, provider adapters, execution, validation, persistence, and reporting. There are no network microservices required for local operation.

```mermaid
flowchart LR
  UI[React workspace] --> API[FastAPI REST API]
  API --> SVC[Application services and state machine]
  SVC --> PARSE[OpenAPI parser]
  SVC --> AI[AI provider interface]
  SVC --> RUN[Approved HTTPX runner]
  RUN --> DEMO[Local demo API]
  SVC --> VALID[Deterministic validators]
  API --> DB[(SQLite)]
  SVC --> DB
```

## Decisions

1. **Deterministic core, optional AI.** OpenAPI extraction, schema validation, approval checks, HTTP requests, result persistence, and report serialization do not depend on an AI provider. Provider output is treated as untrusted input and validated against Pydantic models.
2. **No model-executed code.** The model can propose structured documentation and test cases. Only application-owned tools perform bounded operations; generated Python, shell commands, and arbitrary tool names are never executed.
3. **Human approval is a persisted state.** New test cases require approval. Any write-like method (POST, PUT, PATCH, DELETE) receives an explicit additional approval marker before dispatch.
4. **Local target policy is enforced server-side.** Test execution resolves and checks the target host and port, rejects credentials and unsafe schemes, disables redirects, and uses bounded timeouts/concurrency. The initial supported target is loopback and explicitly configured demo services.
5. **Evidence before interpretation.** Defect records link to observed status, headers, body, timing, and assertion outcomes. AI summaries cannot turn an unverified suspicion into a confirmed defect.
6. **SQLite and SQLAlchemy.** A single local database keeps setup simple. Schema initialization is explicit and versioned/documented; database access uses ORM-bound parameters.
7. **Provider secrets stay on the backend.** Cloud keys come from process environment. Frontend settings expose provider/model configuration but never return secret values.
8. **Readable modular boundaries.** Parsing, providers, orchestration, execution, validation, and reporting are separate packages within one backend application. Avoid a multi-agent framework.

## Initial data relationships

```mermaid
erDiagram
  PROJECT ||--o{ API_SPECIFICATION : owns
  PROJECT ||--o{ ENDPOINT : contains
  PROJECT ||--o{ TEST_CASE : plans
  PROJECT ||--o{ TEST_RUN : executes
  TEST_RUN ||--o{ TEST_RESULT : records
  TEST_CASE ||--o{ TEST_RESULT : produces
  TEST_RESULT ||--o{ DEFECT : supports
  PROJECT ||--o{ AGENT_SESSION : tracks
  AGENT_SESSION ||--o{ AGENT_LOG : contains
```

## Initial implementation boundary

Phase 1 establishes repository conventions and acceptance criteria. Subsequent slices should first deliver a runnable backend, SQLite models and health/project routes, then deterministic specification parsing and the demo API, followed by approval-bound execution. Provider integrations and UI workflows build on those contracts. Each phase must update this document when an architectural decision changes.
