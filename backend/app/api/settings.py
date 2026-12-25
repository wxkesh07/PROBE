import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import ApplicationSetting
from app.providers import ProviderError, create_provider
from app.schemas import ProviderCheckRead, SettingsRead, SettingsUpdate

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _record(session: Session) -> ApplicationSetting:
    setting = session.get(ApplicationSetting, 1)
    if setting is None:
        setting = ApplicationSetting(id=1, provider="mock", model="probe-mock", base_url=None, timeout_seconds=30)
        session.add(setting)
        session.commit()
        session.refresh(setting)
    return setting


@router.get("", response_model=SettingsRead)
def get_settings(session: Session = Depends(get_session)) -> ApplicationSetting:
    return _record(session)


@router.patch("", response_model=SettingsRead)
def update_settings(payload: SettingsUpdate, session: Session = Depends(get_session)) -> ApplicationSetting:
    setting = _record(session)
    setting.provider = payload.provider
    setting.model = payload.model.strip()
    setting.base_url = payload.base_url.strip().rstrip("/") if payload.base_url and payload.base_url.strip() else None
    setting.timeout_seconds = payload.timeout_seconds
    session.commit()
    session.refresh(setting)
    return setting


@router.post("/test-provider", response_model=ProviderCheckRead)
async def test_provider(session: Session = Depends(get_session)) -> ProviderCheckRead:
    setting = _record(session)
    provider = create_provider(setting.provider, setting.model, setting.base_url, setting.timeout_seconds)
    if setting.provider == "openai-compatible" and not os.getenv("OPENAI_API_KEY"):
        return ProviderCheckRead(available=False, provider=setting.provider, model=setting.model, message="OPENAI_API_KEY is not configured on the backend")
    try:
        available = await provider.check()
    except ProviderError:
        available = False
    return ProviderCheckRead(available=available, provider=setting.provider, model=setting.model, message="Provider is available" if available else "Provider is unavailable; check its URL, model service, and backend configuration")
