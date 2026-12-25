"""Approval gates, persisted test cases, and deterministic response validation."""
import asyncio
from collections.abc import Generator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_session
from app.execution.runner import TargetRejected, execute_case, validate_target
from app.api import test_runs as test_runs_routes
from app.main import app
from app.models import ApiTestCase

ROOT = Path(__file__).resolve().parents[2]
SPEC_PATH = ROOT / "examples" / "demo-api.openapi.json"


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    test_sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        with test_sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_demo_cases_need_review_and_mutation_confirmation(client: TestClient) -> None:
    project = client.post("/api/projects", json={"name": "Demo", "base_url": "http://127.0.0.1:8001"}).json()
    imported = client.post("/api/specifications/import", json={"project_id": project["id"], "content": SPEC_PATH.read_text(encoding="utf-8"), "source_name": SPEC_PATH.name})
    assert imported.status_code == 201
    seeded = client.post(f"/api/projects/{project['id']}/tests/demo-defects")
    assert seeded.status_code == 201
    cases = seeded.json()
    assert len(cases) == 5
    assert all(not case["approved"] for case in cases)
    assert all(case["headers"]["Authorization"] == "[REDACTED]" for case in cases)

    blocked_run = client.post("/api/test-runs", json={"project_id": project["id"], "test_case_ids": [case["id"] for case in cases]})
    assert blocked_run.status_code == 409

    write_case = next(case for case in cases if case["method"] == "POST")
    blocked_approval = client.post(f"/api/tests/{write_case['id']}/approve", json={})
    assert blocked_approval.status_code == 409
    approved_write = client.post(f"/api/tests/{write_case['id']}/approve", json={"confirm_mutation": True})
    assert approved_write.status_code == 200
    assert approved_write.json()["mutation_confirmed"] is True
    assert client.patch(f"/api/tests/{write_case['id']}", json={"name": "Changed"}).status_code == 409

    read_case = next(case for case in cases if case["method"] == "GET")
    approved_read = client.post(f"/api/tests/{read_case['id']}/approve", json={})
    assert approved_read.status_code == 200
    assert approved_read.json()["approved"] is True


def test_non_loopback_target_is_rejected(client: TestClient) -> None:
    project = client.post("/api/projects", json={"name": "Remote", "base_url": "http://example.com"}).json()
    response = client.post("/api/test-runs", json={"project_id": project["id"], "test_case_ids": [1]})
    assert response.status_code == 403
    with pytest.raises(TargetRejected):
        validate_target("http://example.com")
    with pytest.raises(TargetRejected, match="DNS names"):
        validate_target("http://localhost:8001")


def test_mock_transport_checks_status_schema_assertions_and_redacts_auth() -> None:
    case = ApiTestCase(
        name="Mock response check", method="GET", endpoint="/users/1", expected_status=200,
        headers={"Authorization": "Bearer do-not-store"}, query_parameters={}, request_body=None,
        expected_schema={"type": "object", "required": ["id", "email"], "properties": {"id": {"type": "integer"}, "email": {"type": "string"}}},
        assertions=[{"path": "$.id", "operator": "equals", "expected": 1}],
    )
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"id": 1, "email": "user@example.test"}))
    result = asyncio.run(execute_case(case, "http://127.0.0.1:8001", transport=transport))
    assert result["status"] == "passed"
    assert result["schema_valid"] is True
    assert result["assertion_results"][0]["passed"] is True
    assert result["request"]["headers"]["Authorization"] == "[REDACTED]"

    invalid_transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"id": "bad"}))
    failed = asyncio.run(execute_case(case, "http://127.0.0.1:8001", transport=invalid_transport))
    assert failed["status"] == "failed"
    assert failed["schema_valid"] is False


def test_create_case_rejects_invalid_schema_and_absolute_target_path(client: TestClient) -> None:
    project = client.post("/api/projects", json={"name": "Manual tests"}).json()
    payload = {"name": "Invalid", "method": "GET", "endpoint": "https://example.com", "expected_status": 200}
    assert client.post(f"/api/projects/{project['id']}/tests", json=payload).status_code == 422
    payload["endpoint"] = "/health"
    payload["expected_schema"] = {"type": "not-a-schema-type"}
    assert client.post(f"/api/projects/{project['id']}/tests", json=payload).status_code == 422


def test_manual_case_cannot_disable_approval(client: TestClient) -> None:
    project = client.post("/api/projects", json={"name": "Approval policy"}).json()
    response = client.post(f"/api/projects/{project['id']}/tests", json={
        "name": "Must be reviewed", "method": "GET", "endpoint": "/health", "expected_status": 200,
        "requires_approval": False,
    })
    assert response.status_code == 201
    assert response.json()["requires_approval"] is True
    assert response.json()["approved"] is False


def test_failed_run_persists_filterable_defect_with_result_link(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    project = client.post("/api/projects", json={"name": "Defect evidence", "base_url": "http://127.0.0.1:8001"}).json()
    case = client.post(f"/api/projects/{project['id']}/tests", json={
        "name": "Missing response field", "method": "GET", "endpoint": "/users/2", "expected_status": 200,
        "expected_schema": {"type": "object", "required": ["email"]}, "priority": "high",
    }).json()
    assert client.post(f"/api/tests/{case['id']}/approve", json={}).status_code == 200

    async def failed_evidence(test_case, base_url):
        return {
            "status": "failed", "expected_status": 200, "actual_status": 200, "response_time_ms": 12.5,
            "request": {"method": "GET", "url": f"{base_url}/users/2", "headers": {"Authorization": "[REDACTED]"}},
            "response_headers": {"content-type": "application/json"}, "response_body": {"id": 2},
            "schema_valid": False, "assertion_results": [], "message": "Response schema mismatch: email is required",
        }

    monkeypatch.setattr(test_runs_routes, "execute_case", failed_evidence)
    created_run = client.post("/api/test-runs", json={"project_id": project["id"], "test_case_ids": [case["id"]]})
    assert created_run.status_code == 201
    run_id = created_run.json()["id"]
    result = created_run.json()["results"][0]
    assert client.get(f"/api/test-runs/{run_id}").json()["results"][0]["id"] == result["id"]
    assert client.get(f"/api/projects/{project['id']}/test-runs").json()[0]["id"] == run_id

    defects = client.get(f"/api/projects/{project['id']}/defects?severity=high&state=open&confirmed=true")
    assert defects.status_code == 200
    defect = defects.json()[0]
    assert defect["test_run_id"] == run_id
    assert defect["test_result_id"] == result["id"]
    assert defect["evidence"]["response_body"] == {"id": 2}
    assert client.get(f"/api/defects/{defect['id']}").status_code == 200
    resolved = client.patch(f"/api/defects/{defect['id']}", json={"state": "resolved"})
    assert resolved.status_code == 200
    assert resolved.json()["state"] == "resolved"
    assert client.get(f"/api/projects/{project['id']}/defects?state=open").json() == []
