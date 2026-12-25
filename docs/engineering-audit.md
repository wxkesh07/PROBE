# PROBE Engineering Audit

Audit date: 2026-12-25  
Starting local and remote commit: `db36ffa8316c2cdcf39ffba475484c065f520d54`

## Baseline

- GitHub Actions run `51738800257` failed: frontend passed; backend reported 29 passed and one failure in `test_import_specification_persists_and_lists_latest_endpoints`.
- The failure is confirmed. `backend/app/api/specifications.py` used `pathlib.PurePath` for the uploaded source name. On POSIX, a Windows backslash path is treated as one filename, so `C:\\specs\\api.yaml` was returned instead of `api.yaml`.
- After the filename fix and regression cases, `python -m pytest -q backend/tests demo_api/tests` passed: 38 passed, two upstream Starlette deprecation warnings.
- `cd frontend; npm ci; npm run build` passed. `npm ci` reported zero vulnerabilities.

## Findings

| Severity | Status | File | Evidence | Recommended correction | Verification |
|---|---|---|---|---|---|
| High | Confirmed, fixed locally | `backend/app/api/specifications.py` | POSIX `PurePath` does not split Windows separators; caused the recorded CI failure. | Normalize both separators, retain only the basename, sanitize control and unsafe characters, and return null for empty/dot-only names. | Existing importer test and eight parameterized filename cases; full backend suite. |
| High | Confirmed gap | `backend/app/providers/` | No provider layer exists in the audited tree. | Add OpenAI-compatible, Ollama, and deterministic mock providers with validated output and bounded retries. | Provider contract and failure-mode tests; no secret exposure. |
| High | Confirmed gap | `backend/app/agents/` | No documentation agent, test planner, or persisted orchestrator exists. | Add deterministic schemas, approval-gated proposals, persisted sessions/logs, and controlled application-owned actions. | API and state-transition tests, including provider-disabled mode. |
| Medium | Confirmed gap | `frontend/src/App.tsx` | API Explorer and Settings navigation are disabled links; no integrated AI workspace is present. | Complete those existing journeys with real backend data and explicit disabled/error states where a capability is unavailable. | Frontend build plus browser-level workflow checks. |
| Medium | Suspected risk | `backend/app/execution/runner.py` | Existing tests cover local target restrictions, but do not establish complete protection against encoded path manipulation, response-size exhaustion, credential-shaped response values, or all malformed URL combinations. | Audit URL joining, response streaming limits, evidence redaction, and header handling; add adversarial cases without broadening network access. | Dedicated security regression tests and demo workflow. |
| Medium | Confirmed documentation drift | `README.md`, `docs/implementation-plan.md` | README describes AI as optional/planned and the plan still describes future provider work while feature delivery status is not consistently summarized. | Update project status and final docs only after each capability is implemented and verified. | Review every claim against routes, UI, and test evidence. |

## Priority

1. Fix and separately commit the filename regression (implemented locally; not pushed).
2. Audit and harden the existing request runner.
3. Add provider abstractions and deterministic provider tests.
4. Implement documentation and test planning agents, then persist orchestration.
5. Integrate API Explorer, AI workspace, and settings with actual routes.
6. Run demo end-to-end validation, test AI-disabled and mock-provider modes, and document measured outcomes.

The audit is limited to the checked-in source and commands above. Live-provider behavior, browser interaction, and full SSRF resistance are not claimed as verified.
