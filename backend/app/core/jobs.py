"""Enqueue background jobs on the ARQ worker. Tests swap the backend for a recorder."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any, Protocol

from arq import ArqRedis, create_pool
from arq.connections import RedisSettings

from app.core.config import settings

log = logging.getLogger("kleim.jobs")


class JobBackend(Protocol):
    async def enqueue(self, name: str, *args: Any, defer_by: timedelta | None = None) -> None: ...


class ArqBackend:
    def __init__(self) -> None:
        self._pool: ArqRedis | None = None

    async def enqueue(self, name: str, *args: Any, defer_by: timedelta | None = None) -> None:
        if self._pool is None:
            self._pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        await self._pool.enqueue_job(name, *args, _defer_by=defer_by)


class RecordingBackend:
    """Collects enqueued jobs; used by tests."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    async def enqueue(self, name: str, *args: Any, defer_by: timedelta | None = None) -> None:
        self.calls.append((name, args))

    def names(self) -> list[str]:
        return [c[0] for c in self.calls]


_backend: JobBackend = ArqBackend()


def set_backend(backend: JobBackend) -> None:
    global _backend
    _backend = backend


async def enqueue(name: str, *args: Any, defer_by: timedelta | None = None) -> None:
    """Fire-and-forget: a queue outage is logged, never raised to the caller (NFR-02)."""
    try:
        await _backend.enqueue(name, *args, defer_by=defer_by)
    except Exception:
        log.exception("Could not enqueue job", extra={"data": {"job": name}})
