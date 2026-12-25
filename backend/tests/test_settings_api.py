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


def test_settings_are_persisted_and_never_expose_credentials(client: TestClient) -> None:
    response = client.patch("/api/settings", json={"provider": "ollama", "model": "llama3.2", "base_url": "http://127.0.0.1:11434/", "timeout_seconds": 12})
    assert response.status_code == 200
    assert response.json()["base_url"] == "http://127.0.0.1:11434"
    assert "api_key" not in response.json()
    assert client.get("/api/settings").json()["model"] == "llama3.2"


def test_mock_provider_connection_check(client: TestClient) -> None:
    assert client.post("/api/settings/test-provider").json()["available"] is True


def test_invalid_provider_settings_are_rejected(client: TestClient) -> None:
    assert client.patch("/api/settings", json={"provider": "unknown", "model": "x"}).status_code == 422
    assert client.patch("/api/settings", json={"provider": "mock", "model": "x", "timeout_seconds": 0}).status_code == 422


def test_openai_connection_check_without_key_is_graceful(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    client.patch("/api/settings", json={"provider": "openai-compatible", "model": "gpt-test"})
    response = client.post("/api/settings/test-provider")
    assert response.status_code == 200
    assert response.json()["available"] is False
    assert "not configured" in response.json()["message"]
