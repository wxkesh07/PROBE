"""FastAPI application entry point."""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import models  # noqa: F401 - register models before create_all
from app.api.projects import router as projects_router
from app.api.reports import router as reports_router
from app.api.settings import router as settings_router
from app.api.documentation import router as documentation_router
from app.api.agent import router as agent_router
from app.api.defects import router as defects_router
from app.api.specifications import router as specifications_router
from app.api.test_runs import router as test_runs_router
from app.api.tests import router as tests_router
from app.db import Base, engine


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="PROBE API", version="0.1.0", lifespan=lifespan)
origins = [origin.strip() for origin in os.getenv("PROBE_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
    expose_headers=["Content-Disposition"],
)


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "probe-api"}


app.include_router(projects_router)
app.include_router(specifications_router)
app.include_router(tests_router)
app.include_router(test_runs_router)
app.include_router(defects_router)
app.include_router(reports_router)
app.include_router(settings_router)
app.include_router(documentation_router)
app.include_router(agent_router)
