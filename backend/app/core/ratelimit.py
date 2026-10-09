"""Fixed-window rate limits backed by Redis (API Specification §2.7)."""

from __future__ import annotations

from app.core.errors import DomainError
from app.core.redis import get_redis


async def hit(key: str, limit: int, window_seconds: int) -> int:
    """Count one request for ``key``; raise RATE_LIMITED once ``limit`` is exceeded."""
    redis = get_redis()
    full_key = f"rl:{key}"
    count = int(await redis.incr(full_key))
    if count == 1:
        await redis.expire(full_key, window_seconds)
    if count > limit:
        ttl = int(await redis.ttl(full_key))
        retry_after = max(ttl, 1)
        raise DomainError(
            "RATE_LIMITED",
            "Too many requests. Please wait and try again.",
            {"retry_after": retry_after},
            headers={"Retry-After": str(retry_after)},
        )
    return count


async def reset(key: str) -> None:
    await get_redis().delete(f"rl:{key}")
