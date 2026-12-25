"""Persisted test cases and approval controls."""
from fastapi import APIRouter, Depends, HTTPException, status
from jsonschema import Draft202012Validator, SchemaError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import ApiTestCase, Endpoint, Project, utc_now
from app.schemas import TestApproval, TestCaseCreate, TestCaseRead, TestCaseUpdate
from app.agents.test_planner import plan_test_cases
from app.api.settings import _record
from app.providers import ProviderError, create_provider

router = APIRouter(tags=["tests"])
MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
DEMO_TOKEN = "probe-demo-token"


@router.post("/api/endpoints/{endpoint_id}/generate-tests", response_model=list[TestCaseRead], status_code=status.HTTP_201_CREATED)
async def generate_endpoint_tests(endpoint_id: int, session: Session = Depends(get_session)) -> list[ApiTestCase]:
    endpoint = session.get(Endpoint, endpoint_id)
    if endpoint is None:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    settings = _record(session)
    provider = create_provider(settings.provider, settings.model, settings.base_url, settings.timeout_seconds)
    contract = {key: getattr(endpoint, key) for key in ("method", "path", "summary", "description", "parameters", "request_body", "responses", "security")}
    try:
        proposals, _latency = await plan_test_cases(provider, contract)
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    existing = set(session.scalars(select(ApiTestCase.name).where(ApiTestCase.endpoint_id == endpoint_id)))
    rows: list[ApiTestCase] = []
    seen: set[tuple[str, str]] = set()
    for proposal in proposals:
        key = (proposal.name.casefold(), proposal.method)
        if key in seen or proposal.name in existing:
            continue
        seen.add(key)
        payload = proposal.model_copy(update={"requires_approval": True})
        rows.append(_case_from_input(endpoint.project_id, payload, endpoint.id))
    session.add_all(rows)
    session.commit()
    for row in rows:
        session.refresh(row)
    return rows


def _case_from_input(project_id: int, payload: TestCaseCreate, endpoint_id: int | None = None) -> ApiTestCase:
    values = payload.model_dump()
    values["requires_approval"] = True
    return ApiTestCase(project_id=project_id, endpoint_id=endpoint_id, **values)


@router.get("/api/projects/{project_id}/tests", response_model=list[TestCaseRead])
def list_test_cases(project_id: int, session: Session = Depends(get_session)) -> list[ApiTestCase]:
    if session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return list(session.scalars(select(ApiTestCase).where(ApiTestCase.project_id == project_id).order_by(ApiTestCase.id)))


@router.post("/api/projects/{project_id}/tests", response_model=TestCaseRead, status_code=status.HTTP_201_CREATED)
def create_test_case(project_id: int, payload: TestCaseCreate, session: Session = Depends(get_session)) -> ApiTestCase:
    if session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if payload.expected_schema is not None:
        try:
            Draft202012Validator.check_schema(payload.expected_schema)
        except SchemaError as exc:
            raise HTTPException(status_code=422, detail=f"Invalid expected JSON Schema: {exc.message}") from exc
    case = _case_from_input(project_id, payload)
    session.add(case)
    session.commit()
    session.refresh(case)
    return case


@router.post("/api/projects/{project_id}/tests/demo-defects", response_model=list[TestCaseRead], status_code=status.HTTP_201_CREATED)
def create_demo_defect_cases(project_id: int, session: Session = Depends(get_session)) -> list[ApiTestCase]:
    """Create reproducible checks for the five published demo API defects."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    existing = list(session.scalars(select(ApiTestCase).where(ApiTestCase.project_id == project_id, ApiTestCase.name.like("Demo defect D-%")).order_by(ApiTestCase.id)))
    if existing:
        return existing

    operation_ids = {
        ("POST", "/users"): session.scalar(select(Endpoint.id).where(Endpoint.project_id == project_id, Endpoint.method == "POST", Endpoint.path == "/users").order_by(Endpoint.specification_id.desc()).limit(1)),
        ("GET", "/users/{user_id}"): session.scalar(select(Endpoint.id).where(Endpoint.project_id == project_id, Endpoint.method == "GET", Endpoint.path == "/users/{user_id}").order_by(Endpoint.specification_id.desc()).limit(1)),
        ("GET", "/products/{product_id}"): session.scalar(select(Endpoint.id).where(Endpoint.project_id == project_id, Endpoint.method == "GET", Endpoint.path == "/products/{product_id}").order_by(Endpoint.specification_id.desc()).limit(1)),
        ("POST", "/products"): session.scalar(select(Endpoint.id).where(Endpoint.project_id == project_id, Endpoint.method == "POST", Endpoint.path == "/products").order_by(Endpoint.specification_id.desc()).limit(1)),
    }
    if any(endpoint_id is None for endpoint_id in operation_ids.values()):
        raise HTTPException(status_code=409, detail="Import the bundled demo-api.openapi.json specification before adding demo defect checks")

    user_schema = {
        "type": "object",
        "required": ["id", "name", "email", "active"],
        "properties": {"id": {"type": "integer"}, "name": {"type": "string"}, "email": {"type": "string"}, "active": {"type": "boolean"}},
    }
    product_schema = {
        "type": "object",
        "required": ["id", "name", "price", "stock"],
        "properties": {"id": {"type": "integer"}, "name": {"type": "string"}, "price": {"type": "number"}, "stock": {"type": "integer"}},
    }
    shared = {"headers": {"Authorization": f"Bearer {DEMO_TOKEN}"}, "requires_approval": True}
    cases = [
        TestCaseCreate(name="Demo defect D-01 · create status", description="Contract expects 201 Created; demo endpoint returns 200 OK.", category="positive", method="POST", endpoint="/users", request_body={"name": "Probe Status Check", "email": "probe-status@example.test"}, expected_status=201, expected_schema=user_schema, priority="high", **shared),
        TestCaseCreate(name="Demo defect D-02 · required response field", description="User response schema requires email; GET /users/2 omits it.", category="schema", method="GET", endpoint="/users/2", expected_status=200, expected_schema=user_schema, priority="high", **shared),
        TestCaseCreate(name="Demo defect D-03 · response data type", description="Product response schema declares numeric price; product 2 returns a string.", category="schema", method="GET", endpoint="/products/2", expected_status=200, expected_schema=product_schema, priority="high", **shared),
        TestCaseCreate(name="Demo defect D-04 · exclusive price boundary", description="OpenAPI requires price greater than zero; the demo accepts zero.", category="boundary", method="POST", endpoint="/products", request_body={"name": "Probe Zero Price", "price": 0, "stock": 1}, expected_status=422, priority="high", **shared),
        TestCaseCreate(name="Demo defect D-05 · unexpected server error", description="A normal product read with crash=true returns an unexpected 500.", category="negative", method="GET", endpoint="/products/1", query_parameters={"crash": "true"}, expected_status=200, expected_schema=product_schema, priority="high", **shared),
    ]
    endpoint_templates = {"/users/2": "/users/{user_id}", "/products/2": "/products/{product_id}", "/products/1": "/products/{product_id}"}
    rows = [
        _case_from_input(project_id, case, operation_ids.get((case.method, endpoint_templates.get(case.endpoint, case.endpoint))))
        for case in cases
    ]
    session.add_all(rows)
    session.commit()
    for row in rows:
        session.refresh(row)
    return rows


@router.patch("/api/tests/{test_id}", response_model=TestCaseRead)
def update_test_case(test_id: int, payload: TestCaseUpdate, session: Session = Depends(get_session)) -> ApiTestCase:
    case = session.get(ApiTestCase, test_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Test case not found")
    if case.approved:
        raise HTTPException(status_code=409, detail="Revoke approval before editing this test case")
    values = payload.model_dump(exclude_unset=True)
    if values.get("expected_schema") is not None:
        try:
            Draft202012Validator.check_schema(values["expected_schema"])
        except SchemaError as exc:
            raise HTTPException(status_code=422, detail=f"Invalid expected JSON Schema: {exc.message}") from exc
    for key, value in values.items():
        setattr(case, key, value)
    case.updated_at = utc_now()
    session.commit()
    session.refresh(case)
    return case


@router.post("/api/tests/{test_id}/approve", response_model=TestCaseRead)
def approve_test_case(test_id: int, payload: TestApproval, session: Session = Depends(get_session)) -> ApiTestCase:
    case = session.get(ApiTestCase, test_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Test case not found")
    if case.method in MUTATING_METHODS and not payload.confirm_mutation:
        raise HTTPException(status_code=409, detail="This request can modify data. Explicit mutation confirmation is required.")
    case.approved = True
    case.mutation_confirmed = payload.confirm_mutation if case.method in MUTATING_METHODS else False
    case.updated_at = utc_now()
    session.commit()
    session.refresh(case)
    return case
