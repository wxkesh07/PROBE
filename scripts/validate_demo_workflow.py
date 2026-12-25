"""Run the bundled five-defect workflow through live PROBE and demo services."""
from pathlib import Path
import sys
import uuid

import httpx

ROOT = Path(__file__).resolve().parents[1]
PROBE_URL = "http://127.0.0.1:8000"
DEMO_URL = "http://127.0.0.1:8001"


def main() -> int:
    spec_path = ROOT / "examples" / "demo-api.openapi.json"
    try:
        demo_health = httpx.get(f"{DEMO_URL}/health", timeout=2.0)
        probe_health = httpx.get(f"{PROBE_URL}/api/health", timeout=2.0)
    except httpx.RequestError as exc:
        print(f"Both local services must be running: {exc}", file=sys.stderr)
        return 2
    if demo_health.status_code != 200 or probe_health.status_code != 200:
        print("A local service health check failed", file=sys.stderr)
        return 2

    project_id: int | None = None
    try:
        with httpx.Client(base_url=PROBE_URL, timeout=10.0) as client:
            project_response = client.post("/api/projects", json={
                "name": f"PROBE live validation {uuid.uuid4().hex[:8]}",
                "description": "Temporary project created by scripts/validate_demo_workflow.py",
                "base_url": DEMO_URL,
            })
            project_response.raise_for_status()
            project_id = project_response.json()["id"]
            import_response = client.post("/api/specifications/import", json={
                "project_id": project_id,
                "source_name": spec_path.name,
                "content": spec_path.read_text(encoding="utf-8"),
            })
            import_response.raise_for_status()
            print(f"Imported {import_response.json()['title']}: {import_response.json()['endpoint_count']} endpoints")

            seed_response = client.post(f"/api/projects/{project_id}/tests/demo-defects")
            seed_response.raise_for_status()
            cases = seed_response.json()
            for case in cases:
                mutates = case["method"] in {"POST", "PUT", "PATCH", "DELETE"}
                approval = client.post(f"/api/tests/{case['id']}/approve", json={"confirm_mutation": mutates})
                approval.raise_for_status()
            print(f"Approved {len(cases)} checks; mutation confirmation supplied for write methods")

            run_response = client.post("/api/test-runs", json={"project_id": project_id, "test_case_ids": [case["id"] for case in cases]})
            run_response.raise_for_status()
            run_id = run_response.json()["id"]
            persisted_response = client.get(f"/api/test-runs/{run_id}")
            persisted_response.raise_for_status()
            run = persisted_response.json()
            print(f"Run #{run['id']}: {run['passed']} passed, {run['failed']} failed, {run['errors']} errors")
            for result in run["results"]:
                case = next(item for item in cases if item["id"] == result["test_case_id"])
                print(f"{case['name']}: expected {result['expected_status']}, actual {result['actual_status']}, schema_valid={result['schema_valid']} — {result['message']}")

            expected = {
                "Demo defect D-01 · create status": (200, True),
                "Demo defect D-02 · required response field": (200, False),
                "Demo defect D-03 · response data type": (200, False),
                "Demo defect D-04 · exclusive price boundary": (201, None),
                "Demo defect D-05 · unexpected server error": (500, False),
            }
            observed = {next(item["name"] for item in cases if item["id"] == result["test_case_id"]): (result["actual_status"], result["schema_valid"]) for result in run["results"]}
            if observed != expected or run["failed"] != 5 or run["errors"] != 0:
                print("Observed results do not match all five documented defect expectations", file=sys.stderr)
                return 1
            print("All five documented defects reproduced through the live PROBE test runner.")
            return 0
    finally:
        if project_id is not None:
            try:
                httpx.delete(f"{PROBE_URL}/api/projects/{project_id}", timeout=5.0)
            except httpx.RequestError:
                print(f"Could not remove temporary project {project_id}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
