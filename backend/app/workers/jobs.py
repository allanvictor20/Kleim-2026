"""Background jobs and cron schedules (SDD §8 background tier, §12.3 timers).

Each job opens its own session and calls a module service; services commit their own work.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from arq import cron
from arq.cron import CronJob
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import sessionmaker

Job = Callable[..., Awaitable[Any]]


async def with_session[T](fn: Callable[[AsyncSession], Awaitable[T]]) -> T:
    async with sessionmaker()() as session:
        return await fn(session)


async def heartbeat(ctx: dict[str, Any]) -> str:
    async with sessionmaker()() as session:
        await session.connection()
    return "ok"


# ------------------------------------------------------------------ M5 orders


async def expire_unanswered_orders(ctx: dict[str, Any]) -> int:
    from app.orders.service import expire_unanswered

    return await with_session(expire_unanswered)


# ------------------------------------------------------------------ M6 payments


async def reconcile_payments(ctx: dict[str, Any]) -> dict[str, int]:
    from app.payments.service import reconcile

    return await with_session(reconcile)


# ------------------------------------------------------------------ M7 delivery


async def expire_rider_offers(ctx: dict[str, Any]) -> int:
    from app.delivery.service import expire_offers

    return await with_session(expire_offers)


FUNCTIONS: list[Job] = [heartbeat, expire_unanswered_orders, reconcile_payments, expire_rider_offers]
CRON_JOBS: list[CronJob] = [
    cron(heartbeat, minute=set(range(0, 60, 5)), run_at_startup=False),
    cron(expire_unanswered_orders, second={0, 30}, run_at_startup=True),
    cron(reconcile_payments, second={15}, run_at_startup=False),
    cron(expire_rider_offers, second=set(range(0, 60, 5)), run_at_startup=False),
]
