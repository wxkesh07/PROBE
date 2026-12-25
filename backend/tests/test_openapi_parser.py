"""Supported input formats and deterministic endpoint extraction."""
import json

import pytest

from app.parsers.openapi import SpecificationError, parse_specification


OPENAPI3 = {
    "openapi": "3.1.0",
    "info": {"title": "Inventory API", "version": "1.2"},
    "security": [{"bearerAuth": []}],
    "paths": {
        "/items/{item_id}": {
            "parameters": [{"name": "item_id", "in": "path", "required": True, "schema": {"type": "integer"}}],
            "get": {
                "operationId": "getItem",
                "summary": "Read an item",
                "tags": ["items"],
                "parameters": [{"name": "verbose", "in": "query", "schema": {"type": "boolean"}}],
                "responses": {"200": {"description": "Found", "content": {"application/json": {"schema": {"type": "object"}}}}},
            },
            "patch": {
                "summary": "Update an item",
                "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object", "required": ["name"]}}}},
                "responses": {"204": {"description": "Updated"}},
            },
        }
    },
}


def test_openapi_json_extracts_parameters_security_body_and_responses() -> None:
    parsed = parse_specification(json.dumps(OPENAPI3))
    assert parsed.title == "Inventory API"
    assert parsed.version == "1.2"
    assert parsed.format == "JSON · OpenAPI 3.1.0"
    get_item = next(item for item in parsed.endpoints if item["method"] == "GET")
    assert get_item["operation_id"] == "getItem"
    assert [(p["in"], p["name"], p["required"]) for p in get_item["parameters"]] == [
        ("path", "item_id", True),
        ("query", "verbose", False),
    ]
    assert get_item["security"] == [{"bearerAuth": []}]
    assert get_item["responses"]["200"]["content"]["application/json"]["schema"]["type"] == "object"
    patch_item = next(item for item in parsed.endpoints if item["method"] == "PATCH")
    assert patch_item["request_body"]["required"] is True


def test_openapi_yaml_is_supported() -> None:
    yaml_content = """openapi: 3.0.3
info:
  title: YAML API
  version: '1'
paths:
  /health:
    get:
      responses:
        '200':
          description: Healthy
"""
    parsed = parse_specification(yaml_content)
    assert parsed.format == "YAML · OpenAPI 3.0.3"
    assert [(item["method"], item["path"]) for item in parsed.endpoints] == [("GET", "/health")]


def test_swagger_2_extracts_body_and_response_schema() -> None:
    swagger = {
        "swagger": "2.0",
        "info": {"title": "Legacy API", "version": "2"},
        "consumes": ["application/json"],
        "produces": ["application/json"],
        "paths": {"/users": {"post": {
            "parameters": [{"name": "user", "in": "body", "required": True, "schema": {"$ref": "#/definitions/User"}}],
            "responses": {"201": {"description": "Created", "schema": {"type": "object"}}},
        }}},
    }
    parsed = parse_specification(json.dumps(swagger))
    assert parsed.format == "JSON · Swagger 2.0"
    endpoint = parsed.endpoints[0]
    assert endpoint["request_body"]["required"] is True
    assert endpoint["request_body"]["content"]["*/*"]["schema"]["$ref"] == "#/definitions/User"
    assert endpoint["responses"]["201"]["content"]["application/json"]["schema"]["type"] == "object"
    assert parsed.warnings


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("", "empty"),
        ("[1, 2]", "root"),
        ('{"openapi":"2.0","info":{},"paths":{}}', "Unsupported"),
        ('{"openapi":"3.1.0","info":{}}', "paths"),
        ("openapi: [unclosed", "Could not parse"),
    ],
)
def test_invalid_specifications_have_actionable_errors(content: str, message: str) -> None:
    with pytest.raises(SpecificationError, match=message):
        parse_specification(content)


def test_yaml_aliases_are_rejected() -> None:
    with pytest.raises(SpecificationError, match="anchors and aliases"):
        parse_specification("openapi: 3.0.0\ninfo: &info {title: X, version: '1'}\npaths: {}\n")
