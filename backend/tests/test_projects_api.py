"""Project and specification API contract and persistence tests."""
import json
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_session
from app.main import app


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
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


def test_health(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "probe-api"}


def test_project_crud(client: TestClient) -> None:
    created = client.post(
        "/api/projects",
        json={"name": "  Customer API  ", "description": " User service ", "base_url": "http://127.0.0.1:8001/"},
    )
    assert created.status_code == 201
    project = created.json()
    assert project["name"] == "Customer API"
    assert project["description"] == "User service"
    assert project["base_url"] == "http://127.0.0.1:8001"

    listed = client.get("/api/projects")
    assert [item["id"] for item in listed.json()] == [project["id"]]
    assert client.get(f"/api/projects/{project['id']}").status_code == 200

    updated = client.patch(f"/api/projects/{project['id']}", json={"name": "Renamed API"})
    assert updated.status_code == 200
    assert updated.json()["name"] == "Renamed API"

    deleted = client.delete(f"/api/projects/{project['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/api/projects/{project['id']}").status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "  "},
        {"name": "Name", "base_url": "file:///etc/passwd"},
        {"name": "n" * 121},
    ],
)
def test_invalid_project_input_is_rejected(client: TestClient, payload: dict[str, str]) -> None:
    assert client.post("/api/projects", json=payload).status_code == 422


def test_missing_project_returns_404(client: TestClient) -> None:
    assert client.get("/api/projects/999").status_code == 404
    assert client.patch("/api/projects/999", json={"name": "Missing"}).status_code == 404
    assert client.delete("/api/projects/999").status_code == 404


def test_import_specification_persists_and_lists_latest_endpoints(client: TestClient) -> None:
    project = client.post("/api/projects", json={"name": "Imported API"}).json()
    content = {
        "openapi": "3.0.3",
        "info": {"title": "Imported", "version": "v1"},
        "paths": {"/health": {"get": {"summary": "Health", "responses": {"200": {"description": "OK"}}}}},
    }
    imported = client.post("/api/specifications/import", json={
        "project_id": project["id"], "content": json.dumps(content), "source_name": "C:\\specs\\api.yaml",
    })
    assert imported.status_code == 201
    assert imported.json()["endpoint_count"] == 1
    assert imported.json()["source_name"] == "api.yaml"
    endpoints = client.get(f"/api/projects/{project['id']}/endpoints")
    assert endpoints.status_code == 200
    assert endpoints.json()[0]["summary"] == "Health"
    assert client.get(f"/api/endpoints/{endpoints.json()[0]['id']}").json()["method"] == "GET"


@pytest.mark.parametrize(("source_name", "expected"), [
    (r"C:\\specs\\api.yaml", "api.yaml"),
    ("/tmp/specs/api.yaml", "api.yaml"),
    ("api.yaml", "api.yaml"),
    (r"C:/specs\\api.yaml", "api.yaml"),
    ("", None),
    ("../../..", None),
    (r"..\\..\\unsafe name?.yaml", "unsafe name_.yaml"),
    ("api\x00.yaml", "api_.yaml"),
])
def test_import_normalizes_source_filename(client: TestClient, source_name: str, expected: str | None) -> None:
    project = client.post("/api/projects", json={"name": "Filename target"}).json()
    content = '{"openapi":"3.0.0","info":{"title":"API","version":"1"},"paths":{}}'
    result = client.post("/api/specifications/import", json={"project_id": project["id"], "content": content, "source_name": source_name})
    assert result.status_code == 201
    assert result.json()["source_name"] == expected


def test_import_rejects_invalid_specification_and_missing_project(client: TestClient) -> None:
    invalid = client.post("/api/specifications/import", json={"project_id": 1, "content": "not a spec"})
    assert invalid.status_code == 404
    project = client.post("/api/projects", json={"name": "Import target"}).json()
    invalid = client.post("/api/specifications/import", json={"project_id": project["id"], "content": "{}"})
    assert invalid.status_code == 422


def test_project_delete_cascades_specification_and_endpoints(client: TestClient) -> None:
    project = client.post("/api/projects", json={"name": "Cascade target"}).json()
    content = '{"openapi":"3.0.0","info":{"title":"API","version":"1"},"paths":{"/x":{"get":{"responses":{"200":{"description":"OK"}}}}}}'
    client.post("/api/specifications/import", json={"project_id": project["id"], "content": content})
    endpoint_id = client.get(f"/api/projects/{project['id']}/endpoints").json()[0]["id"]
    assert client.delete(f"/api/projects/{project['id']}").status_code == 204
    assert client.get(f"/api/endpoints/{endpoint_id}").status_code == 404
