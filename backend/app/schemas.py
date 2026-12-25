"""Pydantic request and response schemas."""
from datetime import datetime
from urllib.parse import urlsplit

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator


class ProjectFields(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=5000)
    base_url: str | None = Field(default=None, max_length=2048)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Project name cannot be blank")
        return value

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str) -> str:
        return value.strip()

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        value = value.strip().rstrip("/")
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("Base URL must be a valid http:// or https:// URL")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("Base URL cannot contain credentials, a query, or a fragment")
        return value


class ProjectCreate(ProjectFields):
    pass


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    base_url: str | None = Field(default=None, max_length=2048)

    @field_validator("name", "description", mode="before")
    @classmethod
    def reject_null_fields(cls, value: object) -> object:
        if value is None:
            raise ValueError("Field cannot be null")
        return value

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("Project name cannot be blank")
        return value

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        value = value.strip().rstrip("/")
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("Base URL must be a valid http:// or https:// URL")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("Base URL cannot contain credentials, a query, or a fragment")
        return value


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    base_url: str | None
    created_at: datetime
    updated_at: datetime


class SpecificationImport(BaseModel):
    project_id: int
    content: str = Field(min_length=1, max_length=2 * 1024 * 1024)
    source_name: str | None = Field(default=None, max_length=255)


class EndpointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    specification_id: int
    path: str
    method: str
    operation_id: str | None
    summary: str
    description: str
    tags: list[str]
    parameters: list[dict]
    request_body: dict | None
    responses: dict[str, dict]
    security: list[dict]
    deprecated: bool


class SpecificationImportRead(BaseModel):
    id: int
    project_id: int
    title: str
    api_version: str
    format: str
    source_name: str | None
    imported_at: datetime
    endpoint_count: int
    warnings: list[str]


class TestCaseFields(BaseModel):
    name: str = Field(min_length=1, max_length=240)
    description: str = Field(default="", max_length=5000)
    category: Literal["positive", "negative", "boundary", "schema", "authentication", "other"] = "positive"
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]
    endpoint: str = Field(min_length=1, max_length=2048)
    headers: dict[str, str] = Field(default_factory=dict)
    query_parameters: dict[str, str] = Field(default_factory=dict)
    request_body: Any = None
    expected_status: int = Field(ge=100, le=599)
    expected_schema: dict[str, Any] | None = None
    assertions: list[dict[str, Any]] = Field(default_factory=list)
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    requires_approval: bool = True

    @field_validator("name")
    @classmethod
    def strip_test_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Test name cannot be blank")
        return value

    @field_validator("endpoint")
    @classmethod
    def validate_relative_endpoint(cls, value: str) -> str:
        value = value.strip()
        if not value.startswith("/") or value.startswith("//") or "\\" in value or any(ord(char) < 32 for char in value):
            raise ValueError("Endpoint must be an absolute path on the configured API target")
        return value

    @field_validator("headers")
    @classmethod
    def limit_headers(cls, value: dict[str, str]) -> dict[str, str]:
        if len(value) > 50 or any(len(key) > 128 or len(item) > 4096 for key, item in value.items()):
            raise ValueError("Request headers exceed configured limits")
        return value


class TestCaseCreate(TestCaseFields):
    pass


class TestCaseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=5000)
    headers: dict[str, str] | None = None
    query_parameters: dict[str, str] | None = None
    request_body: Any = None
    expected_status: int | None = Field(default=None, ge=100, le=599)
    expected_schema: dict[str, Any] | None = None
    assertions: list[dict[str, Any]] | None = None
    priority: Literal["low", "medium", "high", "critical"] | None = None


class TestCaseRead(TestCaseFields):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    endpoint_id: int | None
    approved: bool
    mutation_confirmed: bool
    created_at: datetime
    updated_at: datetime

    @field_serializer("headers", "query_parameters")
    def redact_request_credentials(self, value: dict[str, str]) -> dict[str, str]:
        sensitive = ("authorization", "cookie", "token", "secret", "password", "api_key", "api-key")
        return {key: "[REDACTED]" if any(marker in key.lower() for marker in sensitive) else item for key, item in value.items()}


class TestApproval(BaseModel):
    confirm_mutation: bool = False


class TestRunCreate(BaseModel):
    project_id: int
    test_case_ids: list[int] = Field(min_length=1, max_length=100)


class TestResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    test_case_id: int
    status: Literal["passed", "failed", "error"]
    expected_status: int
    actual_status: int | None
    response_time_ms: float
    request: dict[str, Any]
    response_headers: dict[str, str]
    response_body: Any
    schema_valid: bool | None
    assertion_results: list[dict[str, Any]]
    message: str
    created_at: datetime


class TestRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    status: Literal["completed", "error"]
    total: int
    passed: int
    failed: int
    errors: int
    average_response_ms: float
    started_at: datetime
    completed_at: datetime | None
    results: list[TestResultRead]


class TestRunSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    status: Literal["completed", "error"]
    total: int
    passed: int
    failed: int
    errors: int
    average_response_ms: float
    started_at: datetime
    completed_at: datetime | None


class DefectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    test_case_id: int
    test_run_id: int
    test_result_id: int
    title: str
    severity: Literal["critical", "high", "medium", "low"]
    state: Literal["open", "resolved"]
    method: str
    endpoint: str
    expected_behavior: str
    actual_behavior: str
    summary: str
    reproduction_steps: list[str]
    evidence: dict[str, Any]
    recommendation: str
    confidence: float
    confirmed: bool
    created_at: datetime
    updated_at: datetime


class DefectUpdate(BaseModel):
    state: Literal["open", "resolved"]


class SettingsUpdate(BaseModel):
    provider: Literal["mock", "ollama", "openai-compatible"] = "mock"
    model: str = Field(min_length=1, max_length=160)
    base_url: str | None = Field(default=None, max_length=2048)
    timeout_seconds: float = Field(default=30, gt=0, le=120)


class SettingsRead(SettingsUpdate):
    updated_at: datetime


class ProviderCheckRead(BaseModel):
    available: bool
    provider: str
    model: str
    message: str


class EndpointDocumentationContent(BaseModel):
    purpose: str = Field(min_length=1, max_length=4000)
    parameters: list[dict[str, Any]] = Field(default_factory=list)
    request_example: Any = None
    response_examples: dict[str, Any] = Field(default_factory=dict)
    authentication: str = Field(min_length=1, max_length=2000)
    error_conditions: list[str] = Field(default_factory=list)
    usage_notes: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


class EndpointDocumentationRead(BaseModel):
    id: int
    endpoint_id: int
    content: EndpointDocumentationContent
    created_at: datetime
    updated_at: datetime
