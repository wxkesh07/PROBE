"""Approved test execution and persisted result routes."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db import get_session
from app.execution.runner import TargetRejected, execute_case, validate_target
from app.models import ApiTestCase, Defect, Project, TestResult, TestRun
from app.schemas import TestRunCreate, TestRunRead, TestRunSummary

router = APIRouter(tags=["test-runs"])
MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _defect_for_result(project_id: int, run_id: int, case: ApiTestCase, result_id: int, result: dict) -> Defect:
    actual_status = result.get("actual_status")
    if result.get("schema_valid") is False:
        recommendation = "Return a response that satisfies the documented JSON schema and required fields."
    elif actual_status is not None and actual_status >= 500:
        recommendation = "Trace the server error for this reproducible request and return the documented response without an unhandled failure."
    elif actual_status != case.expected_status:
        recommendation = f"Align the endpoint response status with the documented expectation of HTTP {case.expected_status}."
    else:
        recommendation = "Review the failed assertion and align the response with the documented behavior."
    return Defect(
        project_id=project_id,
        test_case_id=case.id,
        test_run_id=run_id,
        test_result_id=result_id,
        title=case.name,
        severity={"critical": "critical", "high": "high", "medium": "medium", "low": "low"}.get(case.priority, "medium"),
        state="open",
        method=case.method,
        endpoint=case.endpoint,
        expected_behavior=f"HTTP {case.expected_status}; {case.description}".strip(),
        actual_behavior=result.get("message", "Test check failed"),
        summary="Confirmed failure based on a completed HTTP test result.",
        reproduction_steps=[
            f"Approve test case {case.id} in project {project_id}.",
            f"Run {case.method} {case.endpoint} against the project's configured local target.",
            f"Observe HTTP {actual_status if actual_status is not None else 'no response'} and compare the saved response evidence.",
        ],
        evidence={
            "request": result.get("request", {}),
            "actual_status": actual_status,
            "response_headers": result.get("response_headers", {}),
            "response_body": result.get("response_body"),
            "response_time_ms": result.get("response_time_ms", 0),
            "schema_valid": result.get("schema_valid"),
            "assertion_results": result.get("assertion_results", []),
        },
        recommendation=recommendation,
        confidence=1.0 if actual_status is not None else 0.6,
        confirmed=actual_status is not None,
    )


@router.get("/api/projects/{project_id}/test-runs", response_model=list[TestRunSummary])
def list_project_test_runs(project_id: int, session: Session = Depends(get_session)) -> list[TestRun]:
    if session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return list(session.scalars(select(TestRun).where(TestRun.project_id == project_id).order_by(TestRun.started_at.desc(), TestRun.id.desc()).limit(100)))


@router.post("/api/test-runs", response_model=TestRunRead, status_code=status.HTTP_201_CREATED)
async def execute_test_run(payload: TestRunCreate, session: Session = Depends(get_session)) -> TestRun:
    project = session.get(Project, payload.project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if not project.base_url:
        raise HTTPException(status_code=422, detail="Configure a local API base URL on the project before running tests")
    try:
        safe_base = validate_target(project.base_url)
    except TargetRejected as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    unique_ids = list(dict.fromkeys(payload.test_case_ids))
    cases = list(session.scalars(select(ApiTestCase).where(ApiTestCase.project_id == project.id, ApiTestCase.id.in_(unique_ids)).order_by(ApiTestCase.id)))
    if len(cases) != len(unique_ids):
        raise HTTPException(status_code=404, detail="One or more test cases do not belong to this project")
    unapproved = [case.id for case in cases if case.requires_approval and not case.approved]
    if unapproved:
        raise HTTPException(status_code=409, detail=f"Approve every test before execution. Awaiting approval: {unapproved}")
    unconfirmed = [case.id for case in cases if case.method in MUTATING_METHODS and not case.mutation_confirmed]
    if unconfirmed:
        raise HTTPException(status_code=409, detail=f"Mutating tests need explicit confirmation: {unconfirmed}")

    run = TestRun(project_id=project.id, status="running", total=len(cases))
    session.add(run)
    session.commit()
    session.refresh(run)
    durations: list[float] = []
    case_by_id = {case.id: case for case in cases}
    for case in cases:
        try:
            result = await execute_case(case, safe_base)
        except TargetRejected as exc:
            result = {
                "status": "error", "expected_status": case.expected_status, "actual_status": None,
                "response_time_ms": 0.0, "request": {"method": case.method, "endpoint": case.endpoint},
                "response_headers": {}, "response_body": None, "schema_valid": None,
                "assertion_results": [], "message": str(exc),
            }
        except Exception as exc:  # Keep one test error from losing the rest of a persisted run.
            result = {
                "status": "error", "expected_status": case.expected_status, "actual_status": None,
                "response_time_ms": 0.0, "request": {"method": case.method, "endpoint": case.endpoint},
                "response_headers": {}, "response_body": None, "schema_valid": None,
                "assertion_results": [], "message": f"Runner error: {type(exc).__name__}",
            }
        saved_result = TestResult(test_run_id=run.id, test_case_id=case.id, **result)
        session.add(saved_result)
        session.flush()
        if result["status"] == "failed":
            session.add(_defect_for_result(project.id, run.id, case_by_id[case.id], saved_result.id, result))
        durations.append(float(result["response_time_ms"]))
        if result["status"] == "passed":
            run.passed += 1
        elif result["status"] == "failed":
            run.failed += 1
        else:
            run.errors += 1
        session.commit()

    run.status = "error" if run.errors else "completed"
    run.average_response_ms = sum(durations) / len(durations) if durations else 0.0
    run.completed_at = datetime.now(timezone.utc)
    session.commit()
    return session.scalar(select(TestRun).options(selectinload(TestRun.results)).where(TestRun.id == run.id)) or run


@router.get("/api/test-runs/{run_id}", response_model=TestRunRead)
def get_test_run(run_id: int, session: Session = Depends(get_session)) -> TestRun:
    run = session.scalar(select(TestRun).options(selectinload(TestRun.results)).where(TestRun.id == run_id))
    if run is None:
        raise HTTPException(status_code=404, detail="Test run not found")
    return run
