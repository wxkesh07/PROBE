"""Deterministic HTTPX test runner with strict loopback target checks."""
import ipaddress
import os
import re
import time
from typing import Any
from urllib.parse import urlsplit

import httpx
from jsonschema import Draft202012Validator

from app.models import ApiTestCase

DEFAULT_ALLOWED_TARGETS = {"127.0.0.1:8001", "[::1]:8001"}
SENSITIVE_KEY = re.compile(r"authorization|cookie|token|secret|password|api[_-]?key", re.IGNORECASE)
MAX_RESPONSE_BYTES = 1024 * 1024


class TargetRejected(ValueError):
    """Raised when a target does not meet the local execution policy."""


class ResponseTooLarge(ValueError):
    """Raised when a target response exceeds the bounded evidence size."""


def _allowed_targets() -> set[str]:
    raw = os.getenv("PROBE_ALLOWED_TARGETS")
    if not raw:
        return DEFAULT_ALLOWED_TARGETS
    return {entry.strip().lower() for entry in raw.split(",") if entry.strip()}


def validate_target(base_url: str) -> str:
    parsed = urlsplit(base_url)
    if parsed.scheme != "http" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise TargetRejected("Test targets must be plain local HTTP URLs without credentials, query strings, or fragments")
    try:
        port = parsed.port or 80
    except ValueError as exc:
        raise TargetRejected("Target URL has an invalid port") from exc
    host = parsed.hostname.lower().rstrip(".")
    if ":" in host:
        allowed_key = f"[{host}]:{port}"
    else:
        allowed_key = f"{host}:{port}"
    try:
        address = ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError as exc:
        raise TargetRejected("Target host must be a loopback IP literal; DNS names are not accepted") from exc
    if not address.is_loopback:
        raise TargetRejected("Target host must be a loopback IP address")
    if allowed_key not in _allowed_targets():
        raise TargetRejected(f"Target {allowed_key} is not in PROBE_ALLOWED_TARGETS")
    return base_url.rstrip("/")


def _redact(value: Any, key: str = "") -> Any:
    if SENSITIVE_KEY.search(key):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(child_key): _redact(child_value, str(child_key)) for child_key, child_value in value.items()}
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value


def _json_path(value: Any, path: str) -> tuple[bool, Any]:
    current = value
    if path in {"", "$"}:
        return True, current
    segments = path.removeprefix("$.").split(".")
    try:
        for segment in segments:
            if isinstance(current, list):
                current = current[int(segment)]
            elif isinstance(current, dict):
                current = current[segment]
            else:
                return False, None
    except (KeyError, IndexError, ValueError):
        return False, None
    return True, current


def evaluate_assertions(body: Any, assertions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for assertion in assertions:
        path = str(assertion.get("path", "$"))
        operator = assertion.get("operator", "equals")
        found, actual = _json_path(body, path)
        if operator == "exists":
            passed = found
        elif operator == "not_exists":
            passed = not found
        elif operator == "equals":
            passed = found and actual == assertion.get("expected")
        else:
            passed = False
        results.append({"path": path, "operator": operator, "expected": _redact(assertion.get("expected")), "actual": _redact(actual) if found else None, "passed": passed})
    return results


async def execute_case(test_case: ApiTestCase, base_url: str, transport: httpx.AsyncBaseTransport | None = None) -> dict[str, Any]:
    safe_base = validate_target(base_url)
    url = f"{safe_base}{test_case.endpoint}"
    request_headers = dict(test_case.headers or {})
    method = test_case.method.upper()
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(5.0), follow_redirects=False, transport=transport) as client:
            async with client.stream(
                method,
                url,
                headers=request_headers,
                params=test_case.query_parameters or None,
                json=test_case.request_body,
            ) as response:
                chunks: list[bytes] = []
                total_bytes = 0
                async for chunk in response.aiter_bytes():
                    total_bytes += len(chunk)
                    if total_bytes > MAX_RESPONSE_BYTES:
                        raise ResponseTooLarge("Response exceeded the 1 MiB evidence limit")
                    chunks.append(chunk)
                response_status = response.status_code
                response_header_values = dict(response.headers)
                response_content = b"".join(chunks)
        elapsed_ms = (time.perf_counter() - started) * 1000
    except (httpx.TimeoutException, httpx.RequestError, ResponseTooLarge) as exc:
        message = str(exc) if isinstance(exc, ResponseTooLarge) else f"Request failed: {type(exc).__name__}"
        return {
            "status": "error", "expected_status": test_case.expected_status, "actual_status": None,
            "response_time_ms": (time.perf_counter() - started) * 1000,
            "request": {"method": method, "url": url, "headers": _redact(request_headers), "body": _redact(test_case.request_body)},
            "response_headers": {}, "response_body": None, "schema_valid": None, "assertion_results": [],
            "message": message,
        }
    try:
        body = httpx.Response(response_status, headers=response_header_values, content=response_content).json()
        json_response = True
    except ValueError:
        body = response_content.decode("utf-8", errors="replace")[:65536]
        json_response = False
    schema_valid: bool | None = None
    schema_message = ""
    if test_case.expected_schema is not None:
        if json_response:
            validation_errors = list(Draft202012Validator(test_case.expected_schema).iter_errors(body))
            schema_valid = not validation_errors
            if validation_errors:
                first = validation_errors[0]
                schema_message = f"Response schema mismatch at {'.'.join(map(str, first.absolute_path)) or '$'}: {first.message}"
        else:
            schema_valid = False
            schema_message = "Expected a JSON response body for schema validation"
    assertions = evaluate_assertions(body, test_case.assertions or []) if json_response else []
    if not json_response and test_case.assertions:
        assertions = [{"path": item.get("path", "$"), "operator": item.get("operator", "equals"), "passed": False, "message": "Response was not JSON"} for item in test_case.assertions]
    status_ok = response_status == test_case.expected_status
    assertions_ok = all(result["passed"] for result in assertions)
    passed = status_ok and schema_valid is not False and assertions_ok
    details = []
    if not status_ok:
        details.append(f"Expected HTTP {test_case.expected_status}, received {response_status}")
    if schema_message:
        details.append(schema_message)
    if not assertions_ok:
        details.append("One or more response assertions failed")
    response_headers = {key: value for key, value in response_header_values.items() if key.lower() not in {"set-cookie", "authorization", "proxy-authorization"}}
    return {
        "status": "passed" if passed else "failed",
        "expected_status": test_case.expected_status,
        "actual_status": response_status,
        "response_time_ms": elapsed_ms,
        "request": {"method": method, "url": url, "headers": _redact(request_headers), "body": _redact(test_case.request_body)},
        "response_headers": response_headers,
        "response_body": _redact(body),
        "schema_valid": schema_valid,
        "assertion_results": assertions,
        "message": "; ".join(details) if details else "All configured checks passed",
    }
