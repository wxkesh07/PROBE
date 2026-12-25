"""Specification import and extracted endpoint routes."""
from pathlib import PurePath

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import ApiSpecification, Endpoint, Project
from app.parsers.openapi import SpecificationError, parse_specification
from app.schemas import EndpointRead, SpecificationImport, SpecificationImportRead

router = APIRouter(tags=["specifications"])


@router.post("/api/specifications/import", response_model=SpecificationImportRead, status_code=status.HTTP_201_CREATED)
def import_specification(payload: SpecificationImport, session: Session = Depends(get_session)) -> SpecificationImportRead:
    project = session.get(Project, payload.project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    try:
        parsed = parse_specification(payload.content)
    except SpecificationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    specification = ApiSpecification(
        project_id=project.id,
        title=parsed.title,
        api_version=parsed.version,
        spec_format=parsed.format,
        source_name=PurePath(payload.source_name).name if payload.source_name else None,
        raw_content=payload.content,
    )
    session.add(specification)
    session.flush()
    for item in parsed.endpoints:
        session.add(Endpoint(project_id=project.id, specification_id=specification.id, **item))
    session.commit()
    session.refresh(specification)
    return SpecificationImportRead(
        id=specification.id,
        project_id=project.id,
        title=specification.title,
        api_version=specification.api_version,
        format=specification.spec_format,
        source_name=specification.source_name,
        imported_at=specification.imported_at,
        endpoint_count=len(parsed.endpoints),
        warnings=parsed.warnings,
    )


@router.get("/api/projects/{project_id}/endpoints", response_model=list[EndpointRead])
def list_endpoints(project_id: int, session: Session = Depends(get_session)) -> list[Endpoint]:
    if session.get(Project, project_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    latest_spec_id = session.scalar(
        select(ApiSpecification.id)
        .where(ApiSpecification.project_id == project_id)
        .order_by(ApiSpecification.imported_at.desc(), ApiSpecification.id.desc())
        .limit(1)
    )
    if latest_spec_id is None:
        return []
    statement = (
        select(Endpoint)
        .where(Endpoint.project_id == project_id, Endpoint.specification_id == latest_spec_id)
        .order_by(Endpoint.path, Endpoint.method)
    )
    return list(session.scalars(statement))


@router.get("/api/endpoints/{endpoint_id}", response_model=EndpointRead)
def get_endpoint(endpoint_id: int, session: Session = Depends(get_session)) -> Endpoint:
    endpoint = session.get(Endpoint, endpoint_id)
    if endpoint is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Endpoint not found")
    return endpoint
