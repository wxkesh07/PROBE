from collections.abc import Generator
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.agents.orchestrator import run_project_analysis
from app.db import Base, get_session
from app.main import app
from app.models import AgentLog, AgentSession, ApiTestCase, Endpoint, Project
from app.providers.base import ProviderError, ProviderResult


@pytest.fixture
def db() -> Generator[tuple[Session, sessionmaker], None, None]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = sessions()
    project = Project(name="Agent project", description="", base_url=None)
    session.add(project)
    session.flush()
    endpoint = Endpoint(project_id=project.id, specification_id=1, path="/items", method="GET", summary="List items", description="", tags=[], parameters=[], request_body=None, responses={"200": {"description": "OK"}}, security=[], deprecated=False)
    # Create a real specification parent for SQLite foreign key checks.
    from app.models import ApiSpecification
    spec = ApiSpecification(project_id=project.id, title="Fixture", api_version="1", spec_format="OpenAPI", raw_content="{}")
    session.add(spec)
    session.flush()
    endpoint.specification_id = spec.id
    session.add(endpoint)
    session.commit()
    yield session, sessions
    session.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_orchestration_finishes_waiting_for_approval_and_persists_logs(db, monkeypatch: pytest.MonkeyPatch) -> None:
    session, _ = db
    project = session.scalar(select(Project))
    endpoint = session.scalar(select(Endpoint))
    agent = AgentSession(project_id=project.id, state="starting", status="running")
    session.add(agent)
    session.commit()

    class Provider:
        pass

    async def docs(provider, contract):
        return SimpleNamespace(model_dump=lambda: {"purpose": "Lists items."}), 1.0

    async def plans(provider, contract):
        return [], 1.0

    monkeypatch.setattr("app.agents.orchestrator.create_provider", lambda *args: Provider())
    monkeypatch.setattr("app.agents.orchestrator.generate_documentation", docs)
    monkeypatch.setattr("app.agents.orchestrator.plan_test_cases", plans)
    settings = SimpleNamespace(provider="mock", model="test", base_url=None, timeout_seconds=1)
    import asyncio
    asyncio.run(run_project_analysis(session, agent, settings))

    session.refresh(agent)
    assert agent.status == "awaiting_approval"
    assert agent.state == "await_user_approval"
    logs = list(session.scalars(select(AgentLog).where(AgentLog.session_id == agent.id)))
    assert any(item.state == "generate_documentation" and item.status == "completed" for item in logs)
    assert logs[-1].state == "await_user_approval"
    assert not list(session.scalars(select(ApiTestCase).where(ApiTestCase.project_id == project.id)))
    assert endpoint.path == "/items"


def test_orchestration_provider_failure_enters_error_state(db, monkeypatch: pytest.MonkeyPatch) -> None:
    session, _ = db
    project = session.scalar(select(Project))
    agent = AgentSession(project_id=project.id, state="starting", status="running")
    session.add(agent)
    session.commit()

    class Provider:
        pass

    async def fail(provider, contract):
        raise ProviderError("provider unavailable")

    monkeypatch.setattr("app.agents.orchestrator.create_provider", lambda *args: Provider())
    monkeypatch.setattr("app.agents.orchestrator.generate_documentation", fail)
    settings = SimpleNamespace(provider="mock", model="test", base_url=None, timeout_seconds=1)
    import asyncio
    asyncio.run(run_project_analysis(session, agent, settings))
    session.refresh(agent)
    assert agent.status == "error"
    assert agent.state == "failed"
    assert agent.error == "provider unavailable"
    assert session.scalar(select(AgentLog).where(AgentLog.session_id == agent.id, AgentLog.status == "error")) is not None


def test_agent_start_rejects_project_without_imported_endpoints() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app) as client:
            project = client.post("/api/projects", json={"name": "Empty"}).json()
            assert client.post(f"/api/agent/projects/{project['id']}/sessions").status_code == 409
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()
