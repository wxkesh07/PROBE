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
    project = client.post("/api/projects", json={"name": "Planner API"}).json()
    spec = '{"openapi":"3.0.0","info":{"title":"Planner","version":"1"},"paths":{"/items":{"get":{"summary":"List items","responses":{"200":{"description":"OK"}}}}}}'
    client.post("/api/specifications/import", json={"project_id": project["id"], "content": spec})
    return client.get(f"/api/projects/{project['id']}/endpoints").json()[0]["id"]


VALID = '{"proposals":[{"name":"List items successfully","description":"Verify the documented success response.","category":"positive","method":"GET","endpoint":"/items","headers":{},"query_parameters":{},"request_body":null,"expected_status":200,"expected_schema":null,"assertions":[],"priority":"medium","requires_approval":true}]}'


def test_generated_cases_persist_unapproved_and_duplicates_are_skipped(client: TestClient, endpoint_id: int, monkeypatch: pytest.MonkeyPatch) -> None:
    class Provider:
        async def generate(self, messages, schema=None):
            return ProviderResult(VALID, "test", 1)

    monkeypatch.setattr("app.api.tests.create_provider", lambda *args: Provider())
    first = client.post(f"/api/endpoints/{endpoint_id}/generate-tests")
    assert first.status_code == 201
    assert len(first.json()) == 1
    assert first.json()[0]["approved"] is False
    assert first.json()[0]["requires_approval"] is True
    assert client.post(f"/api/endpoints/{endpoint_id}/generate-tests").json() == []


@pytest.mark.parametrize("content", ["not json", '{"proposals":[{"name":"bad"}]}', VALID.replace('"/items"', '"//evil.test"')])
def test_invalid_or_mismatched_proposals_return_502(client: TestClient, endpoint_id: int, monkeypatch: pytest.MonkeyPatch, content: str) -> None:
    class Provider:
        async def generate(self, messages, schema=None):
            return ProviderResult(content, "test", 1)

    monkeypatch.setattr("app.api.tests.create_provider", lambda *args: Provider())
    assert client.post(f"/api/endpoints/{endpoint_id}/generate-tests").status_code == 502


def test_generation_missing_endpoint_returns_404(client: TestClient) -> None:
    assert client.post("/api/endpoints/999/generate-tests").status_code == 404
