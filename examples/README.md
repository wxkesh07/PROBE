# Bundled API examples

`demo-api.openapi.json` is generated from the bundled demo API's OpenAPI document after PROBE-specific defect annotations and the intended product price boundary are applied. `demo_api/tests/test_demo_api.py` checks that the checked-in document matches `demo_api.main:app.openapi()` and can be imported by PROBE's parser.
