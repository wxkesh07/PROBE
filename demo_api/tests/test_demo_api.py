"""Deterministic demo API contract and intentional defect tests."""
from collections.abc import Generator
from pathlib import Path
import json
import sys

import pytest
from fastapi.testclient import TestClient

from demo_api.main import DEMO_TOKEN, app, reset_demo_data

ROOT = Path(__file__).resolve().parents[2]
SPEC_PATH = ROOT / "examples" / "demo-api.openapi.json"
sys.path.insert(0, str(ROOT / "backend"))


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    reset_demo_data()
    with TestClient(app) as test_client:
        yield test_client
    reset_demo_data()


def auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {DEMO_TOKEN}"}


def test_health_and_simulated_auth(client: TestClient) -> None:
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/users").status_code == 401
    token = client.post("/auth/token").json()["access_token"]
    assert token == DEMO_TOKEN
    assert client.get("/users", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert client.get("/users", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_user_crud_and_documented_status_defect(client: TestClient) -> None:
    created = client.post("/users", headers=auth_headers(), json={"name": "Casey Quinn", "email": "casey@example.test"})
    assert created.status_code == 200  # D-01: contract says 201 Created.
    user_id = created.json()["id"]
    assert client.put(f"/users/{user_id}", headers=auth_headers(), json={"active": False}).json()["active"] is False
    assert client.delete(f"/users/{user_id}", headers=auth_headers()).status_code == 204


def test_missing_required_user_response_field_defect(client: TestClient) -> None:
    response = client.get("/users/2", headers=auth_headers())
    assert response.status_code == 200
    assert "email" not in response.json()  # D-02: UserRead requires email.


def test_product_crud_boundary_and_response_defects(client: TestClient) -> None:
    zero_price = client.post("/products", headers=auth_headers(), json={"name": "Zero", "price": 0, "stock": 0})
    assert zero_price.status_code == 201  # D-04: OpenAPI says price > 0.
    assert client.get("/products/2", headers=auth_headers()).json()["price"] == "free"  # D-03
    assert client.get("/products/1?crash=true", headers=auth_headers()).status_code == 500  # D-05
    created_id = zero_price.json()["id"]
    assert client.put(f"/products/{created_id}", headers=auth_headers(), json={"stock": 4}).json()["stock"] == 4
    assert client.delete(f"/products/{created_id}", headers=auth_headers()).status_code == 204


def test_checked_in_spec_matches_runtime_openapi_and_parser() -> None:
    from app.parsers.openapi import parse_specification

    actual = app.openapi()
    checked_in = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    assert checked_in == actual
    parsed = parse_specification(json.dumps(checked_in))
    assert len(parsed.endpoints) >= 10
    assert any(endpoint["path"] == "/products/{product_id}" and endpoint["method"] == "GET" for endpoint in parsed.endpoints)
    assert checked_in["paths"]["/products"]["post"]["x-probe-demo-defect"] == "D-04"
    price_schema = checked_in["components"]["schemas"]["ProductCreate"]["properties"]["price"]
    assert price_schema["exclusiveMinimum"] == 0
