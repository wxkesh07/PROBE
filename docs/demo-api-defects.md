# Demo API behavior and intentional defects

The local demonstration service at `demo_api/main.py` runs on loopback port `8001`. It contains deterministic sample users and products in memory. Restarting the service resets those records. The fixed token is for this demo only and provides no real security.

## Start and authenticate

From the repository root:

```powershell
python -m uvicorn demo_api.main:app --reload --port 8001
```

The service health check is `GET http://127.0.0.1:8001/health`. Obtain the demo bearer token using `POST /auth/token`, or use the documented fixed token `probe-demo-token`. Protected routes require `Authorization: Bearer probe-demo-token`.

Import [`examples/demo-api.openapi.json`](../examples/demo-api.openapi.json) into a PROBE project and configure its base URL as `http://127.0.0.1:8001`.

## Intentional functional defects

| ID | Reproduction | Specification expectation | Actual deterministic behavior |
| --- | --- | --- | --- |
| D-01 | `POST /users` with a valid user body and auth | `201 Created` | Returns `200 OK` with the created user. |
| D-02 | `GET /users/2` with auth | User response includes `id`, `name`, `email`, and `active` | Returns `200 OK` but omits required `email`. |
| D-03 | `GET /products/2` with auth | `price` is a number | Returns `price: "free"` (string). |
| D-04 | `POST /products` with `{"name":"Free sample","price":0,"stock":1}` and auth | `price` must be greater than zero | Accepts zero and returns `201 Created`. |
| D-05 | `GET /products/1?crash=true` with auth | Normal product response or a documented client error | Returns `500` with a deterministic demonstration error body. |

The OpenAPI operations include descriptions and `x-probe-demo-defect` annotations. These are intentional functional contract mismatches, not security vulnerability claims. Defect tests assert the actual HTTP evidence independently from the published contract.

## Scope

The service includes user and product list, create, read, update, and delete operations plus simulated bearer authentication. State is in-memory, there are no external integrations, and the token is not suitable for any non-demo use.
