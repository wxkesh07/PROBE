from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.orchestrator import run_project_analysis
from app.api.settings import _record
from app.db import get_session
from app.models import AgentLog, AgentSession, Endpoint, Project

router = APIRouter(prefix="/api/agent", tags=["agent"])


class AgentLogRead(BaseModel):
    id: int
    state: str
    status: str
    summary: str
    duration_ms: float | None
    created_at: object


class AgentSessionRead(BaseModel):
    id: int
    project_id: int
    state: str
    status: str
    error: str | None
    created_at: object
    updated_at: object
    logs: list[AgentLogRead]


def _read(session: Session, agent: AgentSession) -> dict:
    logs = session.scalars(select(AgentLog).where(AgentLog.session_id == agent.id).order_by(AgentLog.id))
    return {"id": agent.id, "project_id": agent.project_id, "state": agent.state, "status": agent.status, "error": agent.error, "created_at": agent.created_at, "updated_at": agent.updated_at, "logs": list(logs)}


@router.post("/projects/{project_id}/sessions", response_model=AgentSessionRead, status_code=202)
async def start_session(project_id: int, background: BackgroundTasks, session: Session = Depends(get_session)) -> dict:
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    endpoints = list(session.scalars(select(Endpoint).where(Endpoint.project_id == project_id)))
    if not endpoints:
        raise HTTPException(status_code=409, detail="Import a specification before starting agent analysis")
    agent = AgentSession(project_id=project_id, state="starting", status="running")
    session.add(agent)
    session.commit()
    session.refresh(agent)
    settings = _record(session)
    background.add_task(run_project_analysis, session, agent, settings)
    return _read(session, agent)


@router.get("/sessions/{session_id}", response_model=AgentSessionRead)
def get_session_status(session_id: int, session: Session = Depends(get_session)) -> dict:
    agent = session.get(AgentSession, session_id)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent session not found")
    return _read(session, agent)
