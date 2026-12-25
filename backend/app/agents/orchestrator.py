import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.documentation import generate_documentation
from app.agents.test_planner import plan_test_cases
from app.models import AgentLog, AgentSession, ApiTestCase, Endpoint, EndpointDocumentation
from app.providers import ProviderError, create_provider
from app.schemas import TestCaseCreate


def _log(session: Session, agent: AgentSession, state: str, status: str, summary: str, duration: float | None = None) -> None:
    session.add(AgentLog(session_id=agent.id, state=state, status=status, summary=summary[:1000], duration_ms=duration))
    agent.state = state
    session.commit()


async def run_project_analysis(session: Session, agent: AgentSession, settings) -> None:
    provider = create_provider(settings.provider, settings.model, settings.base_url, settings.timeout_seconds)
    endpoints = list(session.scalars(select(Endpoint).where(Endpoint.project_id == agent.project_id).order_by(Endpoint.id)))
    _log(session, agent, "analyze_endpoints", "completed", f"Found {len(endpoints)} imported endpoints.")
    try:
        for endpoint in endpoints:
            contract = {key: getattr(endpoint, key) for key in ("method", "path", "summary", "description", "parameters", "request_body", "responses", "security")}
            start = time.perf_counter()
            _log(session, agent, "generate_documentation", "running", f"Generating documentation for {endpoint.method} {endpoint.path}.")
            documentation, elapsed = await generate_documentation(provider, contract)
            doc = session.scalar(select(EndpointDocumentation).where(EndpointDocumentation.endpoint_id == endpoint.id))
            if doc is None:
                session.add(EndpointDocumentation(endpoint_id=endpoint.id, content=documentation.model_dump()))
            else:
                doc.content = documentation.model_dump()
            session.commit()
            _log(session, agent, "generate_documentation", "completed", f"Saved documentation for endpoint {endpoint.id}.", elapsed or (time.perf_counter() - start) * 1000)

            _log(session, agent, "plan_tests", "running", f"Generating test proposals for {endpoint.method} {endpoint.path}.")
            proposals, elapsed = await plan_test_cases(provider, contract)
            existing = set(session.scalars(select(ApiTestCase.name).where(ApiTestCase.endpoint_id == endpoint.id)))
            seen: set[str] = set()
            for proposal in proposals:
                key = proposal.name.casefold()
                if key in seen or proposal.name in existing:
                    continue
                seen.add(key)
                session.add(ApiTestCase(project_id=endpoint.project_id, endpoint_id=endpoint.id, **proposal.model_dump(), approved=False, mutation_confirmed=False))
            session.commit()
            _log(session, agent, "validate_and_persist_proposals", "completed", f"Validated and saved {len(seen)} new unapproved proposals for endpoint {endpoint.id}.", elapsed)
        agent.status = "awaiting_approval"
        agent.state = "await_user_approval"
        session.commit()
        _log(session, agent, "await_user_approval", "completed", "Analysis complete. Generated tests remain unapproved; no requests were executed.")
    except Exception as exc:
        agent.status = "error"
        agent.state = "failed"
        agent.error = str(exc)[:1000] if isinstance(exc, ProviderError) else "Agent workflow failed; inspect provider configuration and retry."
        session.commit()
        _log(session, agent, "failed", "error", agent.error)
