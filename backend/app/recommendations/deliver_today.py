"""“Need it today” engine (SDD §17, GEO-02). ``compute`` is pure; the async helpers load inputs.

Steps:
1. Stock was confirmed within the freshness window (labels only; an order has already reserved stock).
2. The store is open now and response window + preparation finish before it closes.
3. The address is inside an active zone and within the store's radius.
4. Travel = road distance ÷ boda speed for the time of day (peak windows are slower).
5. Promise = now + seller response window + prep + rider pickup buffer + travel.
6. “Arrives today” only if the promise is before the delivery cut-off (EAT).
7. Recomputed at checkout (pricing.quote calls ``promise_at``); missed promises notify the customer.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import EAT, now
from app.core.config_store import get_configs
from app.core.geo import KAMPALA_CENTRE
from app.stores import hours as store_hours
from app.stores import service as stores

CONFIG_KEYS = [
    "timers.seller_response_minutes",
    "deliver_today.cutoff",
    "deliver_today.speed_kmh",
    "deliver_today.peak_speed_kmh",
    "deliver_today.peak_hours",
    "deliver_today.pickup_buffer_minutes",
    "stock.freshness_hours",
    "delivery.road_factor_pct",
]


@dataclass(frozen=True)
class Rules:
    response_minutes: int = 10
    pickup_buffer_minutes: int = 15
    speed_kmh: float = 20
    peak_speed_kmh: float = 12
    peak_hours: tuple[tuple[str, str], ...] = (("07:00", "09:30"), ("17:00", "19:30"))
    cutoff: str = "20:00"
    freshness_hours: int = 48
    road_factor_pct: int = 130

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> Rules:
        return cls(
            response_minutes=int(cfg["timers.seller_response_minutes"]),
            pickup_buffer_minutes=int(cfg["deliver_today.pickup_buffer_minutes"]),
            speed_kmh=float(cfg["deliver_today.speed_kmh"]),
            peak_speed_kmh=float(cfg["deliver_today.peak_speed_kmh"]),
            peak_hours=tuple((str(a), str(b)) for a, b in cfg["deliver_today.peak_hours"]),
            cutoff=str(cfg["deliver_today.cutoff"]),
            freshness_hours=int(cfg["stock.freshness_hours"]),
            road_factor_pct=int(cfg["delivery.road_factor_pct"]),
        )


@dataclass(frozen=True)
class Promise:
    arrives_by: datetime
    today: bool
    reason: (
        str | None
    )  # why it is not today: stock_unconfirmed, store_closed, store_closing, outside_area, cutoff

    @property
    def label(self) -> str:
        return label_for(self.arrives_by, self.today)


class StoreLike(Protocol):
    @property
    def opening_hours(self) -> dict[str, Any]: ...

    @property
    def prep_minutes(self) -> int: ...


def _hhmm(value: str) -> time:
    h, m = value.split(":")
    return time(int(h), int(m))


def in_peak(at: datetime, rules: Rules) -> bool:
    t = at.astimezone(EAT).time()
    return any(_hhmm(a) <= t < _hhmm(b) for a, b in rules.peak_hours)


def travel_minutes(distance_m: float, depart: datetime, rules: Rules) -> int:
    speed = rules.peak_speed_kmh if in_peak(depart, rules) else rules.speed_kmh
    return max(1, math.ceil(distance_m / 1000 / speed * 60))


def _round_up(at: datetime, minutes: int = 5) -> datetime:
    extra = (-at.minute) % minutes
    rounded = at.replace(second=0, microsecond=0) + timedelta(minutes=extra)
    return rounded if rounded >= at else rounded + timedelta(minutes=minutes)


def compute(
    at: datetime,
    opening_hours: dict[str, Any],
    prep_minutes: int,
    road_distance_m: float,
    rules: Rules,
    *,
    stock_confirmed_at: datetime | None = None,
    check_freshness: bool = False,
    in_area: bool = True,
) -> Promise:
    """The promise for an order placed at ``at`` (aware datetime)."""
    reason: str | None = None
    if check_freshness and (
        stock_confirmed_at is None or at - stock_confirmed_at > timedelta(hours=rules.freshness_hours)
    ):
        reason = "stock_unconfirmed"
    if not in_area:
        reason = reason or "outside_area"
    is_open = store_hours.is_open(opening_hours, at)
    if not is_open:
        reason = reason or "store_closed"
    # Seller response and preparation count only while the store is open (SDD §12.3).
    ready = store_hours.add_open_minutes(opening_hours, at, rules.response_minutes + prep_minutes)
    closing = store_hours.closing_time(opening_hours, at)
    if is_open and (closing is None or ready > closing):
        reason = reason or "store_closing"
    depart = ready + timedelta(minutes=rules.pickup_buffer_minutes)
    arrives = _round_up(depart + timedelta(minutes=travel_minutes(road_distance_m, depart, rules)))
    local_at = at.astimezone(EAT)
    cutoff = datetime.combine(local_at.date(), _hhmm(rules.cutoff), EAT)
    if arrives > cutoff:
        reason = reason or "cutoff"
    return Promise(arrives_by=arrives.astimezone(at.tzinfo), today=reason is None, reason=reason)


def label_for(arrives_by: datetime, today: bool, at: datetime | None = None) -> str:
    """'today 5:40 pm', 'later today 9:50 am', 'tomorrow' or a weekday ('Sat').

    Only a promise that passes every check starts with 'today'; search filters on that prefix.
    """
    local = arrives_by.astimezone(EAT)
    hour = local.strftime("%I").lstrip("0") or "12"
    clock_text = f"{hour}:{local.strftime('%M')} {'am' if local.hour < 12 else 'pm'}"
    if today:
        return f"today {clock_text}"
    base = (at or now()).astimezone(EAT).date()
    if local.date() == base:
        return f"later today {clock_text}"
    if local.date() == base + timedelta(days=1):
        return "tomorrow"
    return local.strftime("%a")


# ------------------------------------------------------------------ loaders


async def rules(session: AsyncSession, at: datetime | None = None) -> Rules:
    return Rules.from_config(await get_configs(session, CONFIG_KEYS, at))


async def promise_at(session: AsyncSession, store: StoreLike, distance_m: int, at: datetime) -> Promise:
    """Checkout promise from the billable (road) distance (pricing.quote; recomputed at order time)."""
    return compute(at, store.opening_hours, store.prep_minutes, distance_m, await rules(session, at))


async def promise_for_store(
    session: AsyncSession, store_id: uuid.UUID, origin: tuple[float, float] | None
) -> Promise | None:
    """Arrives-by on product detail; distance from the chosen address or Kampala centre."""
    store = await stores.get_data(session, store_id)
    lat, lng = origin or KAMPALA_CENTRE
    straight = await stores.distance_m(session, store_id, lat, lng)
    if straight is None:
        return None
    r = await rules(session)
    in_area = await _in_area(session, origin, straight, store.service_radius_km)
    return compute(
        now(),
        store.opening_hours,
        store.prep_minutes,
        straight * r.road_factor_pct / 100,
        r,
        in_area=in_area,
    )


async def _in_area(
    session: AsyncSession, origin: tuple[float, float] | None, straight_m: float, radius_km: int
) -> bool:
    if straight_m > radius_km * 1000:
        return False
    if origin is None:
        return True
    from app.pricing import service as pricing

    return await pricing.zone_for_point(session, origin[0], origin[1]) is not None


class RowLike(Protocol):
    product_id: uuid.UUID
    store_id: uuid.UUID
    distance_m: float | None
    stock_confirmed_at: datetime | None


async def arrival_labels(
    session: AsyncSession,
    store_ids: set[uuid.UUID],
    origin: tuple[float, float] | None,
    rows: list[Any],
) -> dict[uuid.UUID, str | None]:
    """Label per product id (and per store id for store-level callers) for result cards (GEO-02)."""
    if not rows and not store_ids:
        return {}
    at = now()
    r = await rules(session, at)
    data = await stores.get_many(session, list(store_ids))
    zone_ok = True
    if origin is not None:
        from app.pricing import service as pricing

        zone_ok = await pricing.zone_for_point(session, origin[0], origin[1]) is not None
    out: dict[uuid.UUID, str | None] = {}
    for row in rows:
        store = data.get(row.store_id)
        if store is None or row.distance_m is None:
            continue
        in_area = zone_ok and row.distance_m <= store.service_radius_km * 1000
        p = compute(
            at,
            store.opening_hours,
            store.prep_minutes,
            row.distance_m * r.road_factor_pct / 100,
            r,
            stock_confirmed_at=row.stock_confirmed_at,
            check_freshness=True,
            in_area=in_area,
        )
        out[row.product_id] = label_for(p.arrives_by, p.today, at=at)
        if p.today or row.store_id not in out:
            out[row.store_id] = out[row.product_id]
    return out
