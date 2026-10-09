"""Live order timelines over Server-Sent Events and rider location history (TRK-01, CUS-05, NFR-04).

Each order has a Redis Stream ``order:{id}:events``. Every API instance appends to it after commit and
any instance can serve the SSE connection, replaying from ``Last-Event-ID`` after a reconnect.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import commit
from app.core.events import DomainEvent
from app.core.geo import point_wkt
from app.core.redis import get_redis
from app.tracking.models import RiderLocation

STREAM_MAXLEN = 500
STREAM_TTL = 3 * 86400
KEEPALIVE_SECONDS = 15
RETENTION_DAYS = 30


def stream_key(order_id: str | uuid.UUID, scope: str = "order") -> str:
    return f"{scope}:{order_id}:events"


async def append(
    order_id: str | uuid.UUID, event_type: str, data: dict[str, Any], scope: str = "order"
) -> str:
    redis = get_redis()
    key = stream_key(order_id, scope)
    entry_id = await redis.xadd(
        key,
        {"type": event_type, "data": json.dumps(data, default=str)},
        maxlen=STREAM_MAXLEN,
        approximate=True,
    )
    await redis.expire(key, STREAM_TTL)
    return str(entry_id)


def sse(entry_id: str, event_type: str, data: str) -> str:
    return f"id: {entry_id}\nevent: {event_type}\ndata: {data}\n\n"


async def stream(
    order_id: uuid.UUID, last_event_id: str | None, is_disconnected: Any, scope: str = "order"
) -> AsyncIterator[str]:
    """Replay what the client missed, then block for new entries; comment lines keep proxies open."""
    redis = get_redis()
    key = stream_key(order_id, scope)
    cursor = last_event_id or "0-0"
    yield "retry: 3000\n\n"
    if last_event_id:
        for entry_id, fields in await redis.xrange(key, min=f"({last_event_id}", max="+"):
            cursor = str(entry_id)
            yield sse(cursor, fields["type"], fields["data"])
    else:
        latest = await redis.xrevrange(key, count=1)
        cursor = str(latest[0][0]) if latest else "0-0"
    while not await is_disconnected():
        result = await redis.xread({key: cursor}, block=KEEPALIVE_SECONDS * 1000, count=20)
        if not result:
            yield ": keep-alive\n\n"
            continue
        for _key, entries in result:
            for entry_id, fields in entries:
                cursor = str(entry_id)
                yield sse(cursor, fields["type"], fields["data"])


# ------------------------------------------------------------------ event handlers (after commit)


async def on_order_status(event: DomainEvent) -> None:
    p = event.payload
    data = {
        "order_id": p["order_id"],
        "status": p["to_status"],
        "from": p.get("from_status"),
        "reason": p.get("reason"),
        "at": event.at,
    }
    await append(p["order_id"], "order.status", data)
    if p.get("store_id"):  # the seller dashboard listens to one stream per store
        await append(p["store_id"], "order.status", {**data, "code": p.get("code")}, scope="store")


async def on_delivery_status(event: DomainEvent) -> None:
    p = event.payload
    await append(
        p["order_id"],
        "delivery.status",
        {"order_id": p["order_id"], "status": p["to_status"], "at": event.at},
    )


async def on_rider_location(event: DomainEvent) -> None:
    """Customers see the rider only after pickup (TRK-01)."""
    p = event.payload
    if p.get("order_id") and p.get("after_pickup"):
        await append(p["order_id"], "rider.location", {"lat": p["lat"], "lng": p["lng"], "at": p["at"]})


async def record_history(session: AsyncSession, event: DomainEvent) -> None:
    """In the location transaction: keep the trail for 30 days."""
    p = event.payload
    session.add(
        RiderLocation(
            rider_id=uuid.UUID(p["rider_id"]), location=point_wkt(p["lat"], p["lng"]), recorded_at=clock.now()
        )
    )


async def prune_locations(session: AsyncSession) -> int:
    result = await session.execute(
        delete(RiderLocation).where(RiderLocation.recorded_at < clock.now() - timedelta(days=RETENTION_DAYS))
    )
    await commit(session)
    return int(getattr(result, "rowcount", 0) or 0)
