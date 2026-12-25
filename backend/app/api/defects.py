"""Persisted, evidence-linked defect routes."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Defect, Project
from app.schemas import DefectRead, DefectUpdate

router = APIRouter(tags=["defects"])


@router.get("/api/projects/{project_id}/defects", response_model=list[DefectRead])
def list_project_defects(
    project_id: int,
    severity: Literal["critical", "high", "medium", "low"] | None = Query(default=None),
    state: Literal["open", "resolved"] | None = Query(default=None),
    confirmed: bool | None = Query(default=None),
    session: Session = Depends(get_session),
) -> list[Defect]:
    if session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    statement = select(Defect).where(Defect.project_id == project_id)
    if severity:
        statement = statement.where(Defect.severity == severity)
    if state:
        statement = statement.where(Defect.state == state)
    if confirmed is not None:
        statement = statement.where(Defect.confirmed.is_(confirmed))
    statement = statement.order_by(Defect.created_at.desc(), Defect.id.desc())
    return list(session.scalars(statement))


@router.get("/api/defects/{defect_id}", response_model=DefectRead)
def get_defect(defect_id: int, session: Session = Depends(get_session)) -> Defect:
    defect = session.get(Defect, defect_id)
    if defect is None:
        raise HTTPException(status_code=404, detail="Defect not found")
    return defect


@router.patch("/api/defects/{defect_id}", response_model=DefectRead)
def update_defect(defect_id: int, payload: DefectUpdate, session: Session = Depends(get_session)) -> Defect:
    defect = session.get(Defect, defect_id)
    if defect is None:
        raise HTTPException(status_code=404, detail="Defect not found")
    defect.state = payload.state
    session.commit()
    session.refresh(defect)
    return defect
