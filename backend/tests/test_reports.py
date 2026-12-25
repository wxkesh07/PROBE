"""Report export formats, scoping, escaping, and credential redaction."""
import csv
import io
import json
from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import test_runs as test_runs_routes
from app.db import Base, get_session
from app.main import app

ROOT = Path(__file__).resolve().parents[2]
SPEC_PATH = ROOT / "examples" / "demo-api.openapi.json"


def test_all_report_formats_use_saved_evidence_safely(monkeypatch) -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override_session

    async def fake_execute(case, base_url):
        return {
            "status": "failed", "expected_status": 201, "actual_status": 200, "response_time_ms": 4.25,
            "request": {"method": "GET", "url": f"{base_url}/items", "headers": {"Authorization": "[REDACTED]"}},
            "response_headers": {"content-type": "application/json"}, "response_body": {"name": "fixture"},
            "schema_valid": True, "assertion_results": [], "message": "Expected HTTP 201, received 200",
        }

    monkeypatch.setattr(test_runs_routes, "execute_case", fake_execute)
    try:
        with TestClient(app) as client:
            project = client.post("/api/projects", json={"name": "=1+1", "description": "<script>alert('x')</script>", "base_url": "http://127.0.0.1:8001"}).json()
            project_id = project["id"]
            imported = client.post("/api/specifications/import", json={"project_id": project_id, "content": SPEC_PATH.read_text(encoding="utf-8")})
            assert imported.status_code == 201
            case_response = client.post(f"/api/projects/{project_id}/tests", json={
                "name": "Status mismatch", "method": "GET", "endpoint": "/items", "expected_status": 201,
                "headers": {"Authorization": "Bearer private-value"}, "priority": "high",
            })
            assert case_response.status_code == 201
            case_id = case_response.json()["id"]
            assert case_response.json()["headers"]["Authorization"] == "[REDACTED]"
            assert client.post(f"/api/tests/{case_id}/approve", json={}).status_code == 200
            run = client.post("/api/test-runs", json={"project_id": project_id, "test_case_ids": [case_id]}).json()

            responses = {kind: client.get(f"/api/projects/{project_id}/reports/{kind}") for kind in ("json", "csv", "markdown", "html")}
            assert {key: response.status_code for key, response in responses.items()} == {key: 200 for key in responses}
            assert all("attachment; filename=\"probe-1-1." in response.headers["content-disposition"] for response in responses.values())

            report = responses["json"].json()
            assert report["summary"]["endpoints"] == 12
            assert report["summary"]["failed"] == 1
            assert report["runs"][0]["id"] == run["id"]
            assert report["runs"][0]["results"][0]["request"]["headers"]["Authorization"] == "[REDACTED]"
            assert len(report["defects"]) == 1

            csv_rows = list(csv.DictReader(io.StringIO(responses["csv"].text)))
            assert csv_rows[0]["project"] == "'=1+1"
            assert csv_rows[0]["test_status"] == "failed"
            assert csv_rows[0]["defect_ids"]
            assert json.loads(csv_rows[0]["response_body"]) == {"name": "fixture"}

            assert "# PROBE Test Report" in responses["markdown"].text
            assert "Status mismatch" in responses["markdown"].text
            assert "Response body:" in responses["markdown"].text
            html = responses["html"].text
            assert "window.print()" in html
            assert "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;" in html
            assert "<script>alert('x')</script>" not in html

            filtered = client.get(f"/api/projects/{project_id}/reports/json?run_id={run['id']}")
            assert filtered.status_code == 200
            assert len(filtered.json()["runs"]) == 1
            assert client.get(f"/api/projects/{project_id}/reports/json?run_id=999999").status_code == 404
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()
