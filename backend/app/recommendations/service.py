"""Fashion intelligence (M11): feeds, style quiz, reliability, popularity, stock freshness, promises.

Reads other modules only through their services; the scorer and the deliver-today engine are pure.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog import service as catalog
from app.catalog.schemas import ProductSummary
from app.core import clock
from app.core.config_store import get_configs
from app.core.db import commit
from app.core.events import bus
from app.core.redis import get_redis
from app.identity.service import CurrentUser
from app.orders import service as orders
from app.profiles import service as profiles
from app.recommendations import popularity, reliability
from app.search import service as search
from app.stores import service as stores

PROMISE_GRACE_MINUTES = 5
LIVE_STATUSES = [
    "PENDING_SELLER",
    "ACCEPTED",
    "AWAITING_PAYMENT",
    "CONFIRMED",
    "PREPARING",
    "READY_FOR_PICKUP",
    "IN_TRANSIT",
]
HISTORY_DAYS = 30


# ------------------------------------------------------------------ feeds (REC-01, REC-02)


async def feed(
    session: AsyncSession,
    user: CurrentUser | None,
    origin: tuple[float, float] | None,
    *,
    occasion: str | None = None,
    size: str | None = None,
    budget_max: int | None = None,
    deliver_today: bool = False,
    limit: int = 20,
) -> list[ProductSummary]:
    """“Picked for you”: hard filters first (SDD §16.1), then the weighted score with reasons."""
    # The usual size raises size_confidence in the score; only an explicit size filters (hard filter).
    return await search.recommended(session, user, origin, occasion, budget_max, size, deliver_today, limit)


async def save_quiz(session: AsyncSession, user: CurrentUser, answers: dict[str, Any]) -> Any:
    return await profiles.save_style_quiz(session, user.id, **answers)


# ------------------------------------------------------------------ seller view (SEL-09, SEL-10)


async def seller_reliability(session: AsyncSession, user: CurrentUser) -> list[dict[str, Any]]:
    """Reliability card and stock-freshness panel for each of the seller's stores."""
    store_ids = await stores.owned_store_ids(session, user.id)
    now = clock.now()
    cfg = await get_configs(session, ["timers.seller_response_minutes", "stock.freshness_hours"])
    history = await orders.store_history(session, store_ids, now - timedelta(days=HISTORY_DAYS))
    computed = reliability.compute(history, int(cfg["timers.seller_response_minutes"]))
    products = await catalog.products_for_store_ids(session, store_ids)
    fresh_after = now - timedelta(hours=int(cfg["stock.freshness_hours"]))
    today_start = clock.now_eat().replace(hour=0, minute=0, second=0, microsecond=0)
    data = await stores.get_many(session, store_ids)
    out = []
    for sid in store_ids:
        mine = [p for p in products if p.store_id == sid and p.status == "active"]
        r = computed.get(sid)
        confirmed = [p.stock_confirmed_at for p in mine if p.stock_confirmed_at]
        out.append(
            {
                "store_id": sid,
                "store_name": data[sid].name if sid in data else "",
                "score": data[sid].reliability_score if sid in data else 100,
                "orders": r.orders if r else 0,
                "acceptance_rate": round(r.acceptance_rate, 3) if r else None,
                "median_response_minutes": r.median_response_minutes if r else None,
                "stock_rejections": r.stock_rejections if r else 0,
                "expired": r.expired if r else 0,
                "active_products": len(mine),
                "stale_products": sum(
                    1 for p in mine if not p.stock_confirmed_at or p.stock_confirmed_at < fresh_after
                ),
                "confirmed_today": bool(mine)
                and all(p.stock_confirmed_at and p.stock_confirmed_at >= today_start for p in mine),
                "last_confirmed_at": max(confirmed) if confirmed else None,
            }
        )
    return out


# ------------------------------------------------------------------ jobs


async def _once(key: str, ttl_seconds: int) -> bool:
    return bool(await get_redis().set(key, "1", nx=True, ex=ttl_seconds))


async def send_stock_reminders(session: AsyncSession) -> int:
    """Daily (SEL-09): stores with listings not confirmed today get SMS + in-app, once per day."""
    hours_since_midnight = int(
        (clock.now_eat() - clock.now_eat().replace(hour=0, minute=0)).total_seconds() // 3600
    )
    due = await catalog.stores_needing_stock_confirmation(session, max(1, hours_since_midnight))
    active = {s.id for s in await stores.active_stores(session)}
    day = clock.now_eat().date().isoformat()
    sent = 0
    for store_id in due:
        if store_id in active and await _once(f"kleim:stock_reminder:{store_id}:{day}", 26 * 3600):
            await bus.publish(session, "stock.confirm_reminder", {"store_id": str(store_id)})
            sent += 1
    await commit(session)
    return sent


async def refresh_reliability(session: AsyncSession) -> dict[uuid.UUID, int]:
    """Nightly (SEL-10): stores with decisions in the last 30 days get a new score."""
    store_ids = [s.id for s in await stores.active_stores(session)]
    window = int(
        (await get_configs(session, ["timers.seller_response_minutes"]))["timers.seller_response_minutes"]
    )
    history = await orders.store_history(session, store_ids, clock.now() - timedelta(days=HISTORY_DAYS))
    scores = {sid: r.score for sid, r in reliability.compute(history, window).items()}
    for sid, score in scores.items():
        await stores.set_reliability(session, sid, score)
    await commit(session)
    return scores


async def refresh_popularity(session: AsyncSession) -> int:
    """Hourly: time-decayed popularity cached for ranking."""
    scores = popularity.decayed_scores(await search.popularity_inputs(session, HISTORY_DAYS), clock.now())
    await popularity.store_scores(scores)
    return len(scores)


async def notify_missed_promises(session: AsyncSession) -> int:
    """Proactively tell customers when an arrives-by time passes (SDD §17 step 7), once per order."""
    cutoff = clock.now() - timedelta(minutes=PROMISE_GRACE_MINUTES)
    sent = 0
    for order in await orders.orders_with_status(session, LIVE_STATUSES):
        if (
            order.promised_by
            and order.promised_by < cutoff
            and await _once(f"kleim:promise_missed:{order.id}", 3 * 86400)
        ):
            await bus.publish(session, "promise.missed", {"order_id": str(order.id)})
            sent += 1
    await commit(session)
    return sent
