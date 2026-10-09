"""Idempotency-Key middleware (NFR-11, API Specification §2.4).

For the configured routes, the first response for (caller, route, key) is stored in Redis for
24 hours and replayed for repeats. Reusing a key with a different body returns
IDEMPOTENCY_CONFLICT. A missing key on these routes is a VALIDATION_ERROR.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

import jwt
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings
from app.core.errors import error_body
from app.core.redis import get_redis

TTL_SECONDS = 24 * 60 * 60
IDEMPOTENT_ROUTES: list[tuple[str, re.Pattern[str]]] = [
    ("POST", re.compile(r"^/api/v1/orders$")),
    ("POST", re.compile(r"^/api/v1/orders/[0-9a-fA-F-]{36}/pay$")),
]


def _caller(headers: dict[bytes, bytes]) -> str:
    auth = headers.get(b"authorization", b"").decode()
    if auth.lower().startswith("bearer "):
        try:
            claims = jwt.decode(auth[7:], settings.jwt_secret, algorithms=["HS256"])
            return str(claims.get("sub", "anon"))
        except jwt.PyJWTError:
            return "invalid"
    return "anon"


async def _send_json(send: Send, status: int, body: dict[str, Any]) -> None:
    raw = json.dumps(body).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(raw)).encode())],
        }
    )
    await send({"type": "http.response.body", "body": raw})


class IdempotencyMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not any(
            scope["method"] == m and p.match(scope["path"]) for m, p in IDEMPOTENT_ROUTES
        ):
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        key = headers.get(b"idempotency-key", b"").decode().strip()
        if not key or len(key) > 100:
            await _send_json(
                send,
                422,
                error_body(
                    "VALIDATION_ERROR",
                    "Idempotency-Key header is required",
                    {"fields": [{"field": "Idempotency-Key", "message": "required"}]},
                ),
            )
            return

        chunks: list[bytes] = []
        more = True
        while more:
            message = await receive()
            chunks.append(message.get("body", b""))
            more = message.get("more_body", False)
        body = b"".join(chunks)
        body_hash = hashlib.sha256(body).hexdigest()
        redis_key = f"idem:{_caller(headers)}:{scope['method']}:{scope['path']}:{key}"
        redis = get_redis()

        stored = await redis.get(redis_key)
        if stored:
            record = json.loads(stored)
            if record.get("hash") != body_hash:
                await _send_json(
                    send,
                    409,
                    error_body("IDEMPOTENCY_CONFLICT", "This key was used with a different request"),
                )
                return
            if record.get("state") == "pending":
                await _send_json(
                    send, 409, error_body("IDEMPOTENCY_CONFLICT", "The original request is still running")
                )
                return
            await send(
                {
                    "type": "http.response.start",
                    "status": record["status"],
                    "headers": [(k.encode(), v.encode()) for k, v in record["headers"]]
                    + [(b"idempotent-replayed", b"true")],
                }
            )
            await send({"type": "http.response.body", "body": record["body"].encode()})
            return

        claimed = await redis.set(
            redis_key, json.dumps({"hash": body_hash, "state": "pending"}), ex=TTL_SECONDS, nx=True
        )
        if not claimed:
            await _send_json(
                send, 409, error_body("IDEMPOTENCY_CONFLICT", "The original request is still running")
            )
            return

        delivered = False

        async def replay_receive() -> Message:
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        status = 500
        resp_headers: list[tuple[str, str]] = []
        resp_body: list[bytes] = []

        async def capture_send(message: Message) -> None:
            nonlocal status, resp_headers
            if message["type"] == "http.response.start":
                status = message["status"]
                resp_headers = [
                    (k.decode(), v.decode())
                    for k, v in message.get("headers", [])
                    if k.lower() in (b"content-type", b"location")
                ]
            elif message["type"] == "http.response.body":
                resp_body.append(message.get("body", b""))
            await send(message)

        try:
            await self.app(scope, replay_receive, capture_send)
        finally:
            if status < 500:
                record = {
                    "hash": body_hash,
                    "state": "done",
                    "status": status,
                    "headers": resp_headers,
                    "body": b"".join(resp_body).decode(),
                }
                await redis.set(redis_key, json.dumps(record), ex=TTL_SECONDS)
            else:  # let the client retry a server failure with the same key
                await redis.delete(redis_key)
