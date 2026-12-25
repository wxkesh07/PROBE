"""Evidence-backed project report data and safe format renderers."""
import csv
import html
import io
import json
import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import ApiSpecification, ApiTestCase, Defect, Endpoint, Project, TestResult, TestRun

SENSITIVE_KEY_PARTS = ("authorization", "cookie", "token", "secret", "password", "api_key", "api-key")


def redact(value: Any, key: str = "") -> Any:
    if any(part in key.lower() for part in SENSITIVE_KEY_PARTS):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(child_key): redact(child_value, str(child_key)) for child_key, child_value in value.items()}
    if isinstance(value, list):
        return [redact(child) for child in value]
    return value


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _case_record(case: ApiTestCase) -> dict[str, Any]:
    return {
        "id": case.id,
        "name": case.name,
        "description": case.description,
        "category": case.category,
        "method": case.method,
        "endpoint": case.endpoint,
        "headers": redact(case.headers or {}),
        "query_parameters": redact(case.query_parameters or {}),
        "request_body": redact(case.request_body),
        "expected_status": case.expected_status,
        "expected_schema": redact(case.expected_schema),
        "assertions": redact(case.assertions or []),
        "priority": case.priority,
        "requires_approval": case.requires_approval,
        "approved": case.approved,
        "mutation_confirmed": case.mutation_confirmed,
        "created_at": _iso(case.created_at),
    }


def _result_record(result: TestResult, case: ApiTestCase | None) -> dict[str, Any]:
    return {
        "id": result.id,
        "test_case_id": result.test_case_id,
        "test_case_name": case.name if case else None,
        "method": case.method if case else None,
        "endpoint": case.endpoint if case else None,
        "status": result.status,
        "expected_status": result.expected_status,
        "actual_status": result.actual_status,
        "response_time_ms": result.response_time_ms,
        "request": redact(result.request or {}),
        "response_headers": redact(result.response_headers or {}),
        "response_body": redact(result.response_body),
        "schema_valid": result.schema_valid,
        "assertion_results": redact(result.assertion_results or []),
        "message": result.message,
        "created_at": _iso(result.created_at),
    }


def build_report_data(session: Session, project: Project, run_id: int | None = None) -> dict[str, Any]:
    run_query = select(TestRun).options(selectinload(TestRun.results)).where(TestRun.project_id == project.id)
    if run_id is not None:
        run_query = run_query.where(TestRun.id == run_id)
    runs = list(session.scalars(run_query.order_by(TestRun.started_at, TestRun.id)))
    result_case_ids = {result.test_case_id for run in runs for result in run.results}
    case_query = select(ApiTestCase).where(ApiTestCase.project_id == project.id)
    if run_id is not None:
        case_query = case_query.where(ApiTestCase.id.in_(result_case_ids)) if result_case_ids else case_query.where(ApiTestCase.id == -1)
    cases = list(session.scalars(case_query.order_by(ApiTestCase.id)))
    cases_by_id = {case.id: case for case in cases}
    spec_query = select(ApiSpecification).where(ApiSpecification.project_id == project.id).order_by(ApiSpecification.imported_at.desc(), ApiSpecification.id.desc()).limit(1)
    latest_spec = session.scalar(spec_query)
    endpoint_count = 0
    if latest_spec:
        endpoint_count = session.scalar(select(func.count(Endpoint.id)).where(Endpoint.specification_id == latest_spec.id)) or 0

    defects_query = select(Defect).where(Defect.project_id == project.id)
    if run_id is not None:
        defects_query = defects_query.where(Defect.test_run_id == run_id)
    defects = list(session.scalars(defects_query.order_by(Defect.id)))
    result_count = sum(len(run.results) for run in runs)
    passed = sum(1 for run in runs for result in run.results if result.status == "passed")
    failed = sum(1 for run in runs for result in run.results if result.status == "failed")
    errors = sum(1 for run in runs for result in run.results if result.status == "error")
    durations = [result.response_time_ms for run in runs for result in run.results]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project": {"id": project.id, "name": project.name, "description": project.description, "base_url": project.base_url, "created_at": _iso(project.created_at)},
        "specification": {"title": latest_spec.title, "version": latest_spec.api_version, "format": latest_spec.spec_format, "source_name": latest_spec.source_name, "imported_at": _iso(latest_spec.imported_at)} if latest_spec else None,
        "summary": {"endpoints": endpoint_count, "test_cases": len(cases), "runs": len(runs), "executed_tests": result_count, "passed": passed, "failed": failed, "errors": errors, "average_response_ms": sum(durations) / len(durations) if durations else 0.0, "defects": len(defects)},
        "test_cases": [_case_record(case) for case in cases],
        "runs": [{"id": run.id, "status": run.status, "total": run.total, "passed": run.passed, "failed": run.failed, "errors": run.errors, "average_response_ms": run.average_response_ms, "started_at": _iso(run.started_at), "completed_at": _iso(run.completed_at), "results": [_result_record(result, cases_by_id.get(result.test_case_id)) for result in run.results]} for run in runs],
        "defects": [{"id": defect.id, "test_run_id": defect.test_run_id, "test_result_id": defect.test_result_id, "title": defect.title, "severity": defect.severity, "state": defect.state, "confirmed": defect.confirmed, "confidence": defect.confidence, "method": defect.method, "endpoint": defect.endpoint, "expected_behavior": defect.expected_behavior, "actual_behavior": defect.actual_behavior, "reproduction_steps": defect.reproduction_steps, "evidence": redact(defect.evidence), "recommendation": defect.recommendation, "created_at": _iso(defect.created_at)} for defect in defects],
    }


def render_json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _csv_safe(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    else:
        text = str(value)
    if text[:1] in {"=", "+", "-", "@", "\t", "\r"}:
        return "'" + text
    return text


def render_csv(data: dict[str, Any]) -> str:
    output = io.StringIO(newline="")
    columns = ["project", "specification", "run_id", "run_status", "test_case_id", "test_case", "category", "method", "endpoint", "test_status", "expected_status", "actual_status", "response_time_ms", "schema_valid", "assertions", "request", "response_headers", "response_body", "message", "defect_ids"]
    writer = csv.DictWriter(output, fieldnames=columns, lineterminator="\r\n")
    writer.writeheader()
    defects_by_result: dict[int, list[int]] = {}
    for defect in data["defects"]:
        defects_by_result.setdefault(defect["test_result_id"], []).append(defect["id"])
    cases_by_id = {case["id"]: case for case in data["test_cases"]}
    seen_cases: set[int] = set()
    for run in data["runs"]:
        for result in run["results"]:
            seen_cases.add(result["test_case_id"])
            row = {"project": data["project"]["name"], "specification": (data["specification"] or {}).get("title", ""), "run_id": run["id"], "run_status": run["status"], "test_case_id": result["test_case_id"], "test_case": result["test_case_name"], "category": cases_by_id.get(result["test_case_id"], {}).get("category", ""), "method": result["method"], "endpoint": result["endpoint"], "test_status": result["status"], "expected_status": result["expected_status"], "actual_status": result["actual_status"], "response_time_ms": f"{result['response_time_ms']:.3f}", "schema_valid": result["schema_valid"], "assertions": result["assertion_results"], "request": result["request"], "response_headers": result["response_headers"], "response_body": result["response_body"], "message": result["message"], "defect_ids": defects_by_result.get(result["id"], [])}
            writer.writerow({key: _csv_safe(value) for key, value in row.items()})
    for case in data["test_cases"]:
        if case["id"] not in seen_cases:
            row = {"project": data["project"]["name"], "specification": (data["specification"] or {}).get("title", ""), "test_case_id": case["id"], "test_case": case["name"], "category": case["category"], "method": case["method"], "endpoint": case["endpoint"], "test_status": "not_run", "expected_status": case["expected_status"]}
            writer.writerow({key: _csv_safe(value) for key, value in row.items()})
    return output.getvalue()


def _md(value: Any) -> str:
    return str(value if value is not None else "—").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("|", "\\|").replace("\r", " ").replace("\n", " ").replace("`", "\\`")


def render_markdown(data: dict[str, Any]) -> str:
    project = data["project"]
    summary = data["summary"]
    lines = [f"# PROBE Test Report — {_md(project['name'])}", "", f"Generated: {_md(data['generated_at'])}", "", "## Project", "", f"- ID: {project['id']}", f"- Description: {_md(project['description'])}", f"- Base URL: {_md(project['base_url'])}", ""]
    if data["specification"]:
        spec = data["specification"]
        lines.extend(["## API specification", "", f"- Title: {_md(spec['title'])}", f"- Version: {_md(spec['version'])}", f"- Format: {_md(spec['format'])}", f"- Endpoints: {summary['endpoints']}", ""])
    lines.extend(["## Summary", "", f"- Test cases: {summary['test_cases']}", f"- Runs: {summary['runs']}", f"- Executed: {summary['executed_tests']}", f"- Passed: {summary['passed']}", f"- Failed: {summary['failed']}", f"- Errors: {summary['errors']}", f"- Average response time: {summary['average_response_ms']:.2f} ms", f"- Defects: {summary['defects']}", "", "## Test results", "", "| Run | Test | Method | Endpoint | Status | Expected | Actual | Time (ms) | Schema |", "| ---: | --- | --- | --- | --- | ---: | ---: | ---: | --- |"])
    for run in data["runs"]:
        for result in run["results"]:
            lines.append("| " + " | ".join(_md(value) for value in [run["id"], result["test_case_name"], result["method"], result["endpoint"], result["status"], result["expected_status"], result["actual_status"], f"{result['response_time_ms']:.2f}", result["schema_valid"]]) + " |")
    if not any(run["results"] for run in data["runs"]):
        lines.append("| — | No executed tests | — | — | not run | — | — | — | — |")
    lines.extend(["", "## Planned test cases", "", "| Test | Category | Method | Endpoint | Expected status | Approval |", "| --- | --- | --- | --- | ---: | --- |"])
    for case in data["test_cases"]:
        lines.append("| " + " | ".join(_md(value) for value in [case["name"], case["category"], case["method"], case["endpoint"], case["expected_status"], "approved" if case["approved"] else "pending"]) + " |")
    if not data["test_cases"]:
        lines.append("| No test cases | — | — | — | — | — |")
    lines.extend(["", "## Defects", ""])
    if not data["defects"]:
        lines.append("No persisted defects.")
    for defect in data["defects"]:
        evidence = defect["evidence"]
        lines.extend([f"### {defect['title']}", "", f"- Severity: {defect['severity']}", f"- State: {defect['state']}", f"- Endpoint: `{defect['method']} {defect['endpoint']}`", f"- Expected: {_md(defect['expected_behavior'])}", f"- Actual: {_md(defect['actual_behavior'])}", f"- Evidence: run {defect['test_run_id']}, result {defect['test_result_id']}; HTTP {_md(evidence.get('actual_status'))}; {_md(evidence.get('response_time_ms'))} ms; schema valid: {_md(evidence.get('schema_valid'))}", f"- Response body: {_md(json.dumps(evidence.get('response_body'), ensure_ascii=False))}", f"- Recommendation: {_md(defect['recommendation'])}", ""])
    lines.extend(["", "Generated from persisted PROBE records. Credential-shaped fields are redacted.", ""])
    return "\n".join(lines)


def _html_json(value: Any) -> str:
    return html.escape(json.dumps(value, ensure_ascii=False, indent=2))


def render_html(data: dict[str, Any]) -> str:
    project = data["project"]
    summary = data["summary"]
    result_rows = []
    for run in data["runs"]:
        for result in run["results"]:
            result_rows.append("<tr>" + "".join(f"<td>{html.escape(str(value if value is not None else '—'))}</td>" for value in [run["id"], result["test_case_name"], result["method"], result["endpoint"], result["status"], result["expected_status"], result["actual_status"], f"{result['response_time_ms']:.2f}", result["schema_valid"]]) + "</tr>")
    if not result_rows:
        result_rows.append('<tr><td colspan="9">No test results are recorded for this report.</td></tr>')
    defect_sections = []
    for defect in data["defects"]:
        defect_sections.append(f"<article class=\"defect\"><h3>{html.escape(defect['title'])}</h3><p><b>{html.escape(defect['severity'].upper())}</b> · {html.escape(defect['state'])} · <code>{html.escape(defect['method'])} {html.escape(defect['endpoint'])}</code></p><div class=\"pair\"><section><h4>Expected</h4><p>{html.escape(defect['expected_behavior'])}</p></section><section><h4>Actual</h4><p>{html.escape(defect['actual_behavior'])}</p></section></div><p><b>Suggested action:</b> {html.escape(defect['recommendation'])}</p><p><b>Evidence:</b> run {defect['test_run_id']}, result {defect['test_result_id']}</p><details><summary>Saved request/response evidence</summary><pre>{_html_json(defect['evidence'])}</pre></details></article>")
    if not defect_sections:
        defect_sections.append("<p>No persisted defects.</p>")
    spec = data["specification"]
    spec_html = f"<p>{html.escape(spec['title'])} · version {html.escape(spec['version'])} · {summary['endpoints']} endpoints</p>" if spec else "<p>No specification imported.</p>"
    metric_cards = "".join(f"<div><small>{html.escape(label)}</small><strong>{html.escape(str(value))}</strong></div>" for label, value in [("Executed", summary["executed_tests"]), ("Passed", summary["passed"]), ("Failed", summary["failed"]), ("Errors", summary["errors"]), ("Average response", f"{summary['average_response_ms']:.2f} ms"), ("Defects", summary["defects"])])
    return f"""<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>PROBE report — {html.escape(project['name'])}</title><style>body{{font:14px/1.55 system-ui,Segoe UI,sans-serif;color:#202124;max-width:1100px;margin:32px auto;padding:0 24px}}header{{display:flex;align-items:center;justify-content:space-between;border-bottom:2px solid #6e49b8;padding-bottom:16px}}h1{{font-size:26px;margin:0}}h2{{font-size:18px;margin-top:30px}}h3{{font-size:15px;margin:0}}button{{padding:8px 13px;background:#7048bd;border:0;border-radius:5px;color:white;font-weight:600;cursor:pointer}}.muted{{color:#65666b;font-size:12px}}.metrics{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}}.metrics>div,.defect{{border:1px solid #dedee3;border-radius:6px;padding:12px}}.metrics small,.metrics strong{{display:block}}.metrics small{{color:#676870}}.metrics strong{{font-size:18px;margin-top:4px}}table{{width:100%;border-collapse:collapse;font-size:12px}}th,td{{border:1px solid #ddd;padding:7px;text-align:left;vertical-align:top}}th{{background:#f3f1f7}}code,pre{{font-family:ui-monospace,Consolas,monospace}}.pair{{display:grid;grid-template-columns:1fr 1fr;gap:10px}}.pair section{{background:#f6f6f8;padding:8px 10px;border-radius:4px}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#f5f5f6;padding:10px;border-radius:4px;font-size:11px}}.defect{{margin:10px 0;break-inside:avoid}}@media print{{body{{margin:0;max-width:none}}.no-print{{display:none!important}}.defect{{border-color:#aaa}}h2{{break-after:avoid}}}}@media(max-width:650px){{.metrics{{grid-template-columns:repeat(2,1fr)}}.pair{{grid-template-columns:1fr}}body{{padding:0 12px}}}}</style></head><body><header><div><h1>PROBE Test Report</h1><div>{html.escape(project['name'])} · generated {html.escape(data['generated_at'])}</div></div><button class=\"no-print\" onclick=\"window.print()\">Print report</button></header><h2>Project</h2><p>{html.escape(project['description'] or 'No description')}</p><p>Target: <code>{html.escape(project['base_url'] or 'Not configured')}</code></p><h2>API specification</h2>{spec_html}<h2>Execution summary</h2><div class=\"metrics\">{metric_cards}</div><h2>Test results</h2><table><thead><tr><th>Run</th><th>Test</th><th>Method</th><th>Endpoint</th><th>Status</th><th>Expected</th><th>Actual</th><th>Time</th><th>Schema</th></tr></thead><tbody>{''.join(result_rows)}</tbody></table><h2>Defect reports</h2>{''.join(defect_sections)}<p class=\"muted\">Generated from persisted PROBE records. Credential-shaped fields are redacted.</p></body></html>"""


def filename_slug(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip(".-_")
    return (slug[:64] or "project").lower()
