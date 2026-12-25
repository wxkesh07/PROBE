"""Downloadable JSON, CSV, Markdown, and printable HTML reports."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Project, TestRun
from app.services.reports import build_report_data, filename_slug, render_csv, render_html, render_json, render_markdown

router = APIRouter(tags=["reports"])


@router.get("/api/projects/{project_id}/reports/{report_format}")
def export_project_report(
    project_id: int,
    report_format: Literal["json", "csv", "markdown", "html"],
    run_id: int | None = None,
    session: Session = Depends(get_session),
) -> Response:
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if run_id is not None:
        run = session.get(TestRun, run_id)
        if run is None or run.project_id != project_id:
            raise HTTPException(status_code=404, detail="Test run not found for this project")
    data = build_report_data(session, project, run_id)
    renderers = {"json": (render_json, "application/json; charset=utf-8"), "csv": (render_csv, "text/csv; charset=utf-8"), "markdown": (render_markdown, "text/markdown; charset=utf-8"), "html": (render_html, "text/html; charset=utf-8")}
    renderer, media_type = renderers[report_format]
    content = renderer(data)
    filename = f"probe-{filename_slug(project.name)}" + (f"-run-{run_id}" if run_id is not None else "") + f".{report_format if report_format != 'markdown' else 'md'}"
    return Response(content=content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{filename}"', "X-Content-Type-Options": "nosniff"})
