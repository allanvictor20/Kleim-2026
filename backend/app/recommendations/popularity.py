"""Popularity with time decay from interaction_events (M11), cached in Redis by an hourly job.

Each event adds its weight × 0.5^(age / half-life); scores are normalised to 0..1 by the top product.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Iterable
from datetime import datetime
from typing import Any, cast

from app.core.redis import get_redis

KEY = "kleim:popularity"
TTL_SECONDS = 3 * 3600  # stale scores disappear if the job stops
HALF_LIFE_DAYS = 7.0
EVENT_WEIGHTS = {"view": 1.0, "click": 1.0, "favourite": 3.0, "add_to_cart": 4.0, "purchase": 8.0}


def decayed_scores(events: Iterable[tuple[uuid.UUID, str, datetime]], at: datetime) -> dict[uuid.UUID, float]:
    """Pure: raw decayed totals normalised so the most popular product scores 1.0."""
    raw: dict[uuid.UUID, float] = {}
    for product_id, kind, created in events:
        age_days = max(0.0, (at - created).total_seconds() / 86400)
        raw[product_id] = raw.get(product_id, 0.0) + EVENT_WEIGHTS.get(kind, 0.0) * 0.5 ** (
            age_days / HALF_LIFE_DAYS
        )
    top = max(raw.values(), default=0.0)
    return {k: round(v / top, 4) for k, v in raw.items()} if top > 0 else {}


async def store_scores(scores: dict[uuid.UUID, float]) -> None:
    redis = get_redis()
    async with redis.pipeline(transaction=True) as pipe:
        pipe.delete(KEY)
        if scores:
            pipe.hset(KEY, mapping={str(k): str(v) for k, v in scores.items()})
            pipe.expire(KEY, TTL_SECONDS)
        await pipe.execute()


async def scores(product_ids: list[uuid.UUID]) -> dict[uuid.UUID, float]:
    if not product_ids:
        return {}
    values = await cast(Awaitable[list[Any]], get_redis().hmget(KEY, [str(p) for p in product_ids]))
    return {p: float(v) for p, v in zip(product_ids, values, strict=True) if v is not None}
