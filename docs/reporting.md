# Report exports

Open **Reports** in the left navigation, choose a project, and select **All project history** or one persisted run. Export JSON, CSV, Markdown, or printable HTML. The same export endpoint is available as `GET /api/projects/{project_id}/reports/{json|csv|markdown|html}` with optional `run_id`.

Reports are generated on demand from SQLite. They include project metadata, latest imported specification summary and endpoint count, test-case definitions, run totals, request/response evidence, validation outcomes, and evidence-linked defect records. A run-scoped report contains only that run's relevant test cases and defects.

Raw imported specification text and provider secrets are excluded. Credential-shaped headers, parameters, and body fields are redacted. CSV cells beginning with spreadsheet formula characters are prefixed to prevent formula execution. Printable HTML escapes all stored text, includes standalone print CSS, and has a **Print report** control.

Exports are downloads, not separately persisted report objects. Re-exporting reflects the project's current saved test and defect state.
