"""Every error response carries code, message and request_id (SDD §15.1)."""

import httpx
from fastapi import FastAPI
from pydantic import BaseModel

from app.core.errors import DomainError, install_error_handlers
from app.core.middleware import RequestIdMiddleware


def _app() -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)
    app.add_middleware(RequestIdMiddleware)

    class Body(BaseModel):
        qty: int

    @app.post("/stock")
    async def stock(body: Body) -> dict[str, int]:
        raise DomainError("OUT_OF_STOCK", "Selected size is no longer available", {"variant_id": "v1"})

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("unexpected")

    return app


async def _client() -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=_app(), raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://t")


async def test_domain_error_shape() -> None:
    async with await _client() as c:
        r = await c.post("/stock", json={"qty": 1})
    assert r.status_code == 409
    err = r.json()["error"]
    assert err["code"] == "OUT_OF_STOCK"
    assert err["message"] == "Selected size is no longer available"
    assert err["details"] == {"variant_id": "v1"}
    assert err["request_id"].startswith("req_")
    assert r.headers["x-request-id"] == err["request_id"]


async def test_validation_error_shape() -> None:
    async with await _client() as c:
        r = await c.post("/stock", json={"qty": "many"})
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert err["details"]["fields"][0]["field"] == "qty"


async def test_unknown_route_is_not_found() -> None:
    async with await _client() as c:
        r = await c.get("/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"


async def test_unhandled_error_is_internal_error() -> None:
    async with await _client() as c:
        r = await c.get("/boom")
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "INTERNAL_ERROR"


async def test_incoming_request_id_is_kept() -> None:
    async with await _client() as c:
        r = await c.get("/nope", headers={"x-request-id": "req_abc123"})
    assert r.json()["error"]["request_id"] == "req_abc123"
