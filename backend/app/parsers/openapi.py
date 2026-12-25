"""Safe, deterministic OpenAPI 3 and Swagger 2 endpoint extraction."""
import json
from dataclasses import dataclass
from typing import Any

import yaml
from yaml.tokens import AliasToken, AnchorToken

MAX_SPEC_BYTES = 2 * 1024 * 1024
HTTP_METHODS = {"get", "post", "put", "patch", "delete", "options", "head"}


class SpecificationError(ValueError):
    """Raised when an input cannot be parsed as a supported API specification."""


@dataclass(frozen=True)
class ParsedSpecification:
    title: str
    version: str
    format: str
    endpoints: list[dict[str, Any]]
    warnings: list[str]


def _load_document(content: str) -> dict[str, Any]:
    if not content.strip():
        raise SpecificationError("Specification content is empty")
    if len(content.encode("utf-8")) > MAX_SPEC_BYTES:
        raise SpecificationError("Specification exceeds the 2 MiB upload limit")
    try:
        value = json.loads(content)
        source_format = "JSON"
    except json.JSONDecodeError:
        try:
            tokens = yaml.scan(content, Loader=yaml.SafeLoader)
            if any(isinstance(token, (AliasToken, AnchorToken)) for token in tokens):
                raise SpecificationError("YAML anchors and aliases are not supported")
            value = yaml.safe_load(content)
            source_format = "YAML"
        except SpecificationError:
            raise
        except yaml.YAMLError as exc:
            raise SpecificationError(f"Could not parse JSON or YAML: {exc}") from exc
    if not isinstance(value, dict):
        raise SpecificationError("Specification root must be a JSON/YAML object")
    value["__probe_source_format"] = source_format
    return value


def _schema_from_parameter(parameter: dict[str, Any]) -> dict[str, Any]:
    schema = parameter.get("schema")
    if isinstance(schema, dict):
        return schema
    keys = ("type", "format", "items", "enum", "minimum", "maximum", "minLength", "maxLength", "pattern")
    return {key: parameter[key] for key in keys if key in parameter}


def _normalize_parameters(path_item: dict[str, Any], operation: dict[str, Any], swagger: bool) -> list[dict[str, Any]]:
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for parameter in [*(path_item.get("parameters") or []), *(operation.get("parameters") or [])]:
        if not isinstance(parameter, dict) or "$ref" in parameter:
            continue
        location = parameter.get("in", "")
        name = parameter.get("name", "")
        if not location or not name:
            continue
        item: dict[str, Any] = {
            "name": name,
            "in": location,
            "required": bool(parameter.get("required", location == "path")),
            "description": parameter.get("description", ""),
            "schema": _schema_from_parameter(parameter),
        }
        if "example" in parameter:
            item["example"] = parameter["example"]
        elif "default" in parameter:
            item["example"] = parameter["default"]
        merged[(location, name)] = item
    if swagger:
        for parameter in operation.get("parameters", []):
            if isinstance(parameter, dict) and parameter.get("in") == "body" and isinstance(parameter.get("schema"), dict):
                merged[("body", "requestBody")] = {
                    "name": parameter.get("name", "body"),
                    "in": "body",
                    "required": bool(parameter.get("required", False)),
                    "description": parameter.get("description", ""),
                    "schema": parameter["schema"],
                }
    return list(merged.values())


def _request_body(operation: dict[str, Any], parameters: list[dict[str, Any]], swagger: bool, document: dict[str, Any]) -> dict[str, Any] | None:
    if swagger:
        for parameter in parameters:
            if parameter["in"] == "body":
                return {"required": parameter["required"], "description": parameter["description"], "content": {"*/*": {"schema": parameter["schema"]}}}
        consumes = operation.get("consumes", document.get("consumes", []))
        form_params = [p for p in parameters if p["in"] == "formData"]
        if form_params:
            properties: dict[str, Any] = {}
            required: list[str] = []
            for item in form_params:
                properties[item["name"]] = item["schema"]
                if item["required"]:
                    required.append(item["name"])
            schema: dict[str, Any] = {"type": "object", "properties": properties}
            if required:
                schema["required"] = required
            return {"required": bool(required), "content": {media: {"schema": schema} for media in (consumes or ["multipart/form-data"])}}
        return None
    request_body = operation.get("requestBody")
    return request_body if isinstance(request_body, dict) else None


def _response_map(operation: dict[str, Any], swagger: bool) -> dict[str, Any]:
    responses = operation.get("responses") or {}
    result: dict[str, Any] = {}
    for code, response in responses.items():
        if not isinstance(response, dict):
            continue
        if swagger:
            schema = response.get("schema")
            content = {media: {"schema": schema} for media in (operation.get("produces") or ["application/json"])} if schema else {}
        else:
            content = response.get("content") or {}
        result[str(code)] = {
            "description": response.get("description", ""),
            "headers": response.get("headers", {}),
            "content": content,
        }
    return result


def parse_specification(content: str) -> ParsedSpecification:
    document = _load_document(content)
    source_format = document.pop("__probe_source_format")
    if isinstance(document.get("openapi"), str) and document["openapi"].startswith("3."):
        version = document["openapi"]
        swagger = False
    elif document.get("swagger") == "2.0":
        version = "2.0"
        swagger = True
    else:
        found = document.get("openapi", document.get("swagger", "unknown"))
        raise SpecificationError(f"Unsupported specification version: {found}. Supported formats are OpenAPI 3.x and Swagger 2.0")
    info = document.get("info")
    paths = document.get("paths")
    if not isinstance(info, dict) or not isinstance(paths, dict):
        raise SpecificationError("Specification must contain an info object and a paths object")
    title = str(info.get("title") or "Untitled API")
    api_version = str(info.get("version") or "unspecified")
    warnings: list[str] = []
    endpoints: list[dict[str, Any]] = []
    if not paths:
        warnings.append("The specification contains no paths")
    for path, path_item in paths.items():
        if not isinstance(path, str) or not path.startswith("/") or not isinstance(path_item, dict):
            warnings.append(f"Skipped invalid path entry: {path!r}")
            continue
        for method, operation in path_item.items():
            normalized_method = str(method).lower()
            if normalized_method not in HTTP_METHODS:
                continue
            if not isinstance(operation, dict):
                warnings.append(f"Skipped {normalized_method.upper()} {path}: operation must be an object")
                continue
            parameters = _normalize_parameters(path_item, operation, swagger)
            request_body = _request_body(operation, parameters, swagger, document)
            responses = _response_map(operation, swagger)
            if not responses:
                warnings.append(f"{normalized_method.upper()} {path} has no response definitions")
            if any("$ref" in json.dumps(value) for value in (parameters, request_body, responses) if value is not None):
                warnings.append(f"{normalized_method.upper()} {path} contains references; external references are not fetched")
            raw_tags = operation.get("tags", [])
            raw_security = operation.get("security", document.get("security", []))
            endpoints.append({
                "path": path,
                "method": normalized_method.upper(),
                "operation_id": str(operation["operationId"]) if operation.get("operationId") is not None else None,
                "summary": str(operation.get("summary", "")),
                "description": str(operation.get("description", "")),
                "tags": [str(tag) for tag in raw_tags] if isinstance(raw_tags, list) else [],
                "parameters": parameters,
                "request_body": request_body,
                "responses": responses,
                "security": [item for item in raw_security if isinstance(item, dict)] if isinstance(raw_security, list) else [],
                "deprecated": bool(operation.get("deprecated", False)),
            })
    if not endpoints:
        warnings.append("No supported HTTP operations were found")
    return ParsedSpecification(title=title, version=api_version, format=f"{source_format} · {'Swagger' if swagger else 'OpenAPI'} {version}", endpoints=endpoints, warnings=warnings)
