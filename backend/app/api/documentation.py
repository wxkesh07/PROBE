from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agents.documentation import generate_documentation
from app.api.settings import _record
from app.db import get_session
from app.models import Endpoint, EndpointDocumentation
from app.providers import ProviderError, create_provider
from app.schemas import EndpointDocumentationRead

router = APIRouter(prefix="/api/endpoints", tags=["documentation"])


@router.get("/{endpoint_id}/documentation", response_model=EndpointDocumentationRead)
def get_documentation(endpoint_id: int, session: Session = Depends(get_session)) -> EndpointDocumentation:
    endpoint = session.get(Endpoint, endpoint_id)
    if endpoint is None:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    doc = session.query(EndpointDocumentation).filter_by(endpoint_id=endpoint_id).one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Documentation has not been generated")
    return doc


@router.post("/{endpoint_id}/documentation", response_model=EndpointDocumentationRead)
async def create_documentation(endpoint_id: int, session: Session = Depends(get_session)) -> EndpointDocumentation:
    endpoint = session.get(Endpoint, endpoint_id)
    if endpoint is None:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    settings = _record(session)
    provider = create_provider(settings.provider, settings.model, settings.base_url, settings.timeout_seconds)
    try:
        content, _latency = await generate_documentation(provider, {"method": endpoint.method, "path": endpoint.path, "summary": endpoint.summary, "description": endpoint.description, "parameters": endpoint.parameters, "request_body": endpoint.request_body, "responses": endpoint.responses, "security": endpoint.security})
    except ProviderError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    doc = session.query(EndpointDocumentation).filter_by(endpoint_id=endpoint_id).one_or_none()
    if doc is None:
        doc = EndpointDocumentation(endpoint_id=endpoint_id, content=content.model_dump())
        session.add(doc)
    else:
        doc.content = content.model_dump()
    session.commit()
    session.refresh(doc)
    return doc
