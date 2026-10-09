"""Background jobs and cron schedules. Modules add their jobs here as they are built."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from arq import cron
from arq.cron import CronJob

from app.core.db import sessionmaker

Job = Callable[..., Awaitable[Any]]


async def heartbeat(ctx: dict[str, Any]) -> str:
    async with sessionmaker()() as session:
        await session.connection()
    return "ok"


FUNCTIONS: list[Job] = [heartbeat]
CRON_JOBS: list[CronJob] = [cron(heartbeat, minute=set(range(0, 60, 5)), run_at_startup=False)]
