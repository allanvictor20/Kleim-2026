"""A repeated Idempotency-Key returns the same response without running the handler twice (NFR-11)."""

import uuid

import httpx
from fastapi import FastAPI

from app.core.errors import install_error_handlers
from app.core.idempotency import IdempotencyMiddleware


def _app(counter: list[int]) -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)
    app.add_middleware(IdempotencyMiddleware)

    @app.post("/api/v1/orders", status_code=201)
    async def place(body: dict[str, object]) -> dict[str, object]:
        counter.append(1)
        return {"order": len(counter), "echo": body}

    return app


async def test_same_key_replays_response() -> None:
    counter: list[int] = []
    key = str(uuid.uuid4())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(counter)), base_url="http://t") as c:
        first = await c.post("/api/v1/orders", json={"a": 1}, headers={"Idempotency-Key": key})
        second = await c.post("/api/v1/orders", json={"a": 1}, headers={"Idempotency-Key": key})
    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert second.headers.get("idempotent-replayed") == "true"
    assert len(counter) == 1


async def test_same_key_different_body_conflicts() -> None:
    counter: list[int] = []
    key = str(uuid.uuid4())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(counter)), base_url="http://t") as c:
        await c.post("/api/v1/orders", json={"a": 1}, headers={"Idempotency-Key": key})
        r = await c.post("/api/v1/orders", json={"a": 2}, headers={"Idempotency-Key": key})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    assert len(counter) == 1


async def test_missing_key_is_rejected() -> None:
    counter: list[int] = []
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(counter)), base_url="http://t") as c:
        r = await c.post("/api/v1/orders", json={"a": 1})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert counter == []


async def test_different_keys_run_twice() -> None:
    counter: list[int] = []
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(counter)), base_url="http://t") as c:
        await c.post("/api/v1/orders", json={"a": 1}, headers={"Idempotency-Key": str(uuid.uuid4())})
        await c.post("/api/v1/orders", json={"a": 1}, headers={"Idempotency-Key": str(uuid.uuid4())})
    assert len(counter) == 2
