"""SSE replay from Last-Event-ID and event formatting (ADR-009)."""

import json
import uuid

from app.tracking.service import append, stream


async def _collect(order_id: uuid.UUID, last: str | None) -> list[str]:
    calls = {"n": 0}

    async def disconnected() -> bool:  # stop after the replay part
        calls["n"] += 1
        return True

    return [chunk async for chunk in stream(order_id, last, disconnected)]


async def test_reconnect_resumes_after_last_event_id() -> None:
    order_id = uuid.uuid4()
    first = await append(order_id, "order.status", {"status": "PENDING_SELLER"})
    await append(order_id, "order.status", {"status": "PREPARING"})
    await append(order_id, "rider.location", {"lat": 0.33, "lng": 32.57})
    chunks = await _collect(order_id, first)
    events = [c for c in chunks if c.startswith("id:")]
    assert len(events) == 2
    assert (
        "event: order.status" in events[0]
        and json.loads(events[0].split("data: ")[1])["status"] == "PREPARING"
    )
    assert "event: rider.location" in events[1]


async def test_fresh_connection_starts_at_the_end() -> None:
    order_id = uuid.uuid4()
    await append(order_id, "order.status", {"status": "PENDING_SELLER"})
    chunks = await _collect(order_id, None)
    assert chunks == ["retry: 3000\n\n"]
