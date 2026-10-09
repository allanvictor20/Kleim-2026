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


# ------------------------------------------------------------------ M8 tracking and notifications


async def send_notification(ctx: dict[str, Any], notification_id: str) -> str:
    """SMS and push with exponential backoff; failures never touch the order (NFR-02)."""
    import uuid

    from arq import Retry

    from app.notifications.service import send

    try:
        return await with_session(lambda s: send(s, uuid.UUID(notification_id)))
    except Exception as exc:
        tries = int(ctx.get("job_try", 1))
        raise Retry(defer=min(300, 5 * 2**tries)) from exc


async def remind_sellers(ctx: dict[str, Any]) -> int:
    from app.notifications.service import seller_reminders

    return await with_session(seller_reminders)


async def prune_rider_locations(ctx: dict[str, Any]) -> int:
    from app.tracking.service import prune_locations

    return await with_session(prune_locations)


async def prune_otp_codes(ctx: dict[str, Any]) -> int:
    from app.identity.service import prune_otps

    return await with_session(prune_otps)


# ------------------------------------------------------------------ M9 ledger and payouts


async def weekly_payout_batch(ctx: dict[str, Any]) -> int:
    from app.payouts.service import create_batch

    _batch, payouts = await with_session(lambda s: create_batch(s, None))
    return len(payouts)


async def ledger_balance_check(ctx: dict[str, Any]) -> int:
    """Nightly: any transaction that does not sum to zero is an incident (Database Design §5.4)."""
    import logging

    from app.ledger.service import unbalanced_transactions

    bad = await with_session(unbalanced_transactions)
    if bad:
        logging.getLogger("kleim.ledger").error("Unbalanced ledger transactions: %s", [str(b) for b in bad])
    return len(bad)


# ------------------------------------------------------------------ M11 fashion intelligence


async def stock_confirmation_reminders(ctx: dict[str, Any]) -> int:
    from app.recommendations.service import send_stock_reminders

    return await with_session(send_stock_reminders)


async def reliability_scores(ctx: dict[str, Any]) -> int:
    from app.recommendations.service import refresh_reliability

    return len(await with_session(refresh_reliability))


async def popularity_scores(ctx: dict[str, Any]) -> int:
    from app.recommendations.service import refresh_popularity

    return await with_session(refresh_popularity)


async def missed_promises(ctx: dict[str, Any]) -> int:
    from app.recommendations.service import notify_missed_promises

    return await with_session(notify_missed_promises)


FUNCTIONS: list[Job] = [
    heartbeat,
    expire_unanswered_orders,
    reconcile_payments,
    expire_rider_offers,
    send_notification,
    remind_sellers,
    prune_rider_locations,
    prune_otp_codes,
    weekly_payout_batch,
    ledger_balance_check,
    stock_confirmation_reminders,
    reliability_scores,
    popularity_scores,
    missed_promises,
]
CRON_JOBS: list[CronJob] = [
    cron(heartbeat, minute=set(range(0, 60, 5)), run_at_startup=False),
    cron(expire_unanswered_orders, second={0, 30}, run_at_startup=True),
    cron(reconcile_payments, second={15}, run_at_startup=False),
    cron(expire_rider_offers, second=set(range(0, 60, 5)), run_at_startup=False),
    cron(remind_sellers, second={20, 50}, run_at_startup=False),
    cron(prune_rider_locations, hour={0}, minute={30}, run_at_startup=False),  # 03:30 EAT
    cron(prune_otp_codes, hour={0}, minute={40}, run_at_startup=False),
    cron(weekly_payout_batch, weekday={0}, hour={3}, minute={0}, run_at_startup=False),  # Monday 06:00 EAT
    cron(ledger_balance_check, hour={23}, minute={0}, run_at_startup=False),  # 02:00 EAT
    cron(stock_confirmation_reminders, hour={6}, minute={0}, run_at_startup=False),  # 09:00 EAT daily
    cron(reliability_scores, hour={0}, minute={10}, run_at_startup=False),  # 03:10 EAT nightly
    cron(popularity_scores, minute={5}, run_at_startup=True),  # hourly
    cron(missed_promises, minute=set(range(0, 60, 5)), run_at_startup=False),
]
