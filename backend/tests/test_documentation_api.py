from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_session
from app.main import app
from app.providers.base import ProviderResult


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def endpoint_id(client: TestClient) -> int:
    project = client.post("/api/projects", json={"name": "Docs API"}).json()
    spec = '{"openapi":"3.0.0","info":{"title":"Docs","version":"1"},"paths":{"/items":{"get":{"summary":"List items","responses":{"200":{"description":"OK"}}}}}}'
    client.post("/api/specifications/import", json={"project_id": project["id"], "content": spec})
    return client.get(f"/api/projects/{project['id']}/endpoints").json()[0]["id"]


def test_documentation_generation_is_validated_and_persisted(client: TestClient, endpoint_id: int, monkeypatch: pytest.MonkeyPatch) -> None:
    content = '{"purpose":"Lists items.","parameters":[],"request_example":null,"response_examples":{"200":{"items":[]}},"authentication":"No security requirement is declared.","error_conditions":[],"usage_notes":[],"assumptions":[]}'

    class Provider:
        async def generate(self, messages, schema=None):
            assert "List items" in messages[1]["content"]
            assert schema is not None
            return ProviderResult(content, "test-model", 2.0)

    monkeypatch.setattr("app.api.documentation.create_provider", lambda *args: Provider())
    response = client.post(f"/api/endpoints/{endpoint_id}/documentation")
    assert response.status_code == 200
    assert response.json()["content"]["purpose"] == "Lists items."
    assert client.get(f"/api/endpoints/{endpoint_id}/documentation").json()["id"] == response.json()["id"]


def test_documentation_rejects_invalid_provider_output(client: TestClient, endpoint_id: int, monkeypatch: pytest.MonkeyPatch) -> None:
    class Provider:
        async def generate(self, messages, schema=None):
            return ProviderResult("{}", "test-model", 1)

    monkeypatch.setattr("app.api.documentation.create_provider", lambda *args: Provider())
    assert client.post(f"/api/endpoints/{endpoint_id}/documentation").status_code == 502


def test_documentation_missing_endpoint_returns_404(client: TestClient) -> None:
    assert client.post("/api/endpoints/999/documentation").status_code == 404
