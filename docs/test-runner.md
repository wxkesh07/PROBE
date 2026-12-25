# Test runner and demo workflow

## Local target policy

The HTTPX runner only dispatches plain HTTP requests to explicitly allowlisted loopback IP literals. Defaults are `127.0.0.1:8001` and `[::1]:8001`. DNS names, remote addresses, credentials in the URL, non-allowlisted ports, and redirects are rejected. Add another exact loopback target through `PROBE_ALLOWED_TARGETS`, for example `127.0.0.1:8001,127.0.0.1:9000`. Request timeout is five seconds; runs execute sequentially and accept up to 100 test IDs.

All new cases require persisted approval. `POST`, `PUT`, `PATCH`, and `DELETE` require a second explicit mutation confirmation. The runner rechecks these gates when a run starts. Authorization and other credential-shaped request fields are redacted from stored evidence.

## API workflow

1. Import `examples/demo-api.openapi.json` into a project whose base URL is `http://127.0.0.1:8001`.
2. Call `POST /api/projects/{project_id}/tests/demo-defects` to create the five reproducible checks.
3. Approve each case with `POST /api/tests/{test_id}/approve`, sending `{ "confirm_mutation": true }` for write methods.
4. Execute approved cases with `POST /api/test-runs` and `{ "project_id": 1, "test_case_ids": [1, 2] }`.
5. Inspect actual request metadata, response status, headers/body, schema validity, assertion results, elapsed time, and persisted run counts in the response or `GET /api/test-runs/{run_id}`.

The **Test Runner** screen provides the same seed, approval, filter, run-history, and evidence controls. Test cases can also be created with `POST /api/projects/{project_id}/tests` and edited before approval using `PATCH /api/tests/{test_id}`. Project history is listed at `GET /api/projects/{project_id}/test-runs`.

Completed failed checks create persisted defect records with links to `test_run_id` and `test_result_id`. Use `GET /api/projects/{project_id}/defects` with optional `severity`, `state`, and `confirmed` filters. `PATCH /api/defects/{id}` resolves or reopens a finding. Transport errors are stored as test errors and do not become confirmed defects. The Defect Reports screen opens the linked run and result directly in Test Runner.

## Live verification

Start the backend and demo API using the commands in the root README, then run from the repository root:

```powershell
python scripts/validate_demo_workflow.py
```

The script makes a temporary project, imports the checked-in specification, seeds and approves the defect cases, runs them over HTTP against the live demo server, checks the observed evidence against the five expected outcomes, and deletes the temporary project.
