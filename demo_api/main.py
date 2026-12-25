"""Local API with predictable sample data and documented demonstration defects."""
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

app = FastAPI(
    title="PROBE Demonstration API",
    version="1.0.0",
    description="Local-only API for demonstrating PROBE's specification and test workflow. See x-probe-demo-defect extensions for intentional defects.",
)
bearer = HTTPBearer(auto_error=False, scheme_name="DemoBearerAuth", description="Use the token returned by POST /auth/token.")

DEMO_TOKEN = "probe-demo-token"
users: dict[int, dict] = {
    1: {"id": 1, "name": "Avery Stone", "email": "avery@example.test", "active": True},
    2: {"id": 2, "name": "Jordan Lee", "email": "jordan@example.test", "active": True},
}
products: dict[int, dict] = {
    1: {"id": 1, "name": "Desk Lamp", "price": 34.5, "stock": 12},
    2: {"id": 2, "name": "Sample Cable", "price": 8.99, "stock": 20},
}
next_user_id = 3
next_product_id = 3


class TokenRead(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    email: str | None = Field(default=None, min_length=3, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    active: bool | None = None


class UserRead(BaseModel):
    id: int
    name: str
    email: str
    active: bool


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    # Deliberately permits zero at runtime. The published OpenAPI contract below
    # says price must be greater than zero so PROBE can detect the mismatch.
    price: float
    stock: int = Field(default=0, ge=0)


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    price: float | None = None
    stock: int | None = Field(default=None, ge=0)


class ProductRead(BaseModel):
    id: int
    name: str
    price: float
    stock: int


async def require_demo_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> None:
    if credentials is None or credentials.scheme.lower() != "bearer" or credentials.credentials != DEMO_TOKEN:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Provide the demo bearer token", headers={"WWW-Authenticate": "Bearer"})


@app.get("/health", tags=["system"], response_model=dict[str, str])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "probe-demo-api"}


@app.post("/auth/token", tags=["authentication"], response_model=TokenRead)
def issue_demo_token() -> TokenRead:
    """Issue a fixed demonstration token. This is not real authentication."""
    return TokenRead(access_token=DEMO_TOKEN)


@app.get("/users", tags=["users"], response_model=list[UserRead], dependencies=[Depends(require_demo_token)])
def list_users() -> list[dict]:
    return list(users.values())


@app.post(
    "/users",
    tags=["users"],
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_demo_token)],
    description="Known demo defect D-01: the contract declares 201 Created, but this operation returns 200 OK.",
)
def create_user(payload: UserCreate) -> JSONResponse:
    """Known defect D-01: returns 200 even though the declared contract is 201."""
    global next_user_id
    item = {"id": next_user_id, **payload.model_dump(), "active": True}
    next_user_id += 1
    users[item["id"]] = item
    return JSONResponse(status_code=status.HTTP_200_OK, content=item)


@app.get(
    "/users/{user_id}",
    tags=["users"],
    response_model=UserRead,
    dependencies=[Depends(require_demo_token)],
    description="Known demo defect D-02: user 2 omits the required email field in its response.",
)
def get_user(user_id: int) -> UserRead | JSONResponse:
    item = users.get(user_id)
    if item is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user_id == 2:
        # JSONResponse intentionally bypasses response-model validation to keep
        # the known defect observable as actual HTTP evidence.
        return JSONResponse(content={"id": 2, "name": item["name"], "active": item["active"]})
    return UserRead(**item)


@app.put("/users/{user_id}", tags=["users"], response_model=UserRead, dependencies=[Depends(require_demo_token)])
def update_user(user_id: int, payload: UserUpdate) -> dict:
    item = users.get(user_id)
    if item is None:
        raise HTTPException(status_code=404, detail="User not found")
    item.update(payload.model_dump(exclude_unset=True))
    return item


@app.delete("/users/{user_id}", tags=["users"], status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_demo_token)])
def delete_user(user_id: int) -> Response:
    if users.pop(user_id, None) is None:
        raise HTTPException(status_code=404, detail="User not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/products", tags=["products"], response_model=list[ProductRead], dependencies=[Depends(require_demo_token)])
def list_products() -> list[dict]:
    return list(products.values())


@app.post("/products", tags=["products"], response_model=ProductRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_demo_token)], description="Known demo defect D-04: the contract requires price > 0, but runtime accepts 0.")
def create_product(payload: ProductCreate) -> dict:
    """Known defect D-04: zero price passes the runtime boundary check."""
    global next_product_id
    if payload.price < 0:
        raise HTTPException(status_code=422, detail="Price cannot be negative")
    item = {"id": next_product_id, **payload.model_dump()}
    next_product_id += 1
    products[item["id"]] = item
    return item


@app.get("/products/{product_id}", tags=["products"], response_model=ProductRead, dependencies=[Depends(require_demo_token)], description="Known demo defects: product 2 returns a string price (D-03); ?crash=true returns an unexpected 500 response (D-05).")
def get_product(product_id: int, crash: bool = Query(default=False)) -> ProductRead | JSONResponse:
    """Known defects D-03 and D-05 provide deterministic response failures."""
    if crash:
        return JSONResponse(status_code=500, content={"detail": "Demonstration server failure (D-05)"})
    item = products.get(product_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Product not found")
    if product_id == 2:
        return JSONResponse(content={**item, "price": "free"})
    return ProductRead(**item)


@app.put("/products/{product_id}", tags=["products"], response_model=ProductRead, dependencies=[Depends(require_demo_token)])
def update_product(product_id: int, payload: ProductUpdate) -> dict:
    item = products.get(product_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Product not found")
    item.update(payload.model_dump(exclude_unset=True))
    return item


@app.delete("/products/{product_id}", tags=["products"], status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_demo_token)])
def delete_product(product_id: int) -> Response:
    if products.pop(product_id, None) is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def reset_demo_data() -> None:
    """Restore deterministic in-memory records for tests and live demos."""
    global next_user_id, next_product_id
    users.clear()
    users.update({
        1: {"id": 1, "name": "Avery Stone", "email": "avery@example.test", "active": True},
        2: {"id": 2, "name": "Jordan Lee", "email": "jordan@example.test", "active": True},
    })
    products.clear()
    products.update({
        1: {"id": 1, "name": "Desk Lamp", "price": 34.5, "stock": 12},
        2: {"id": 2, "name": "Sample Cable", "price": 8.99, "stock": 20},
    })
    next_user_id = 3
    next_product_id = 3


def custom_openapi() -> dict:
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(title=app.title, version=app.version, description=app.description, routes=app.routes)
    product_schema = schema["components"]["schemas"].get("ProductCreate", {})
    # Advertise the intended contract. The implementation intentionally accepts
    # zero; this lets the response demonstrate a spec/behavior mismatch.
    product_schema.setdefault("properties", {}).setdefault("price", {}).pop("minimum", None)
    product_schema["properties"]["price"]["exclusiveMinimum"] = 0
    schema["paths"]["/products"]["post"]["x-probe-demo-defect"] = "D-04"
    schema["paths"]["/products/{product_id}"]["get"]["x-probe-demo-defects"] = ["D-03", "D-05"]
    schema["paths"]["/users"]["post"]["x-probe-demo-defect"] = "D-01"
    schema["paths"]["/users/{user_id}"]["get"]["x-probe-demo-defect"] = "D-02"
    app.openapi_schema = schema
    return schema


app.openapi = custom_openapi
