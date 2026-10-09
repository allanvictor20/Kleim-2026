"""Business configuration stored in ``fee_configs`` (ADM-04).

Values are never hard-coded in services: read them with ``get_config`` / ``get_configs``. Each key
has a spec with its default (Implementation Plan Appendix C), type and bounds so the admin config
editor (M10) can validate changes. Rows carry ``effective_from``; a change applies to orders placed
after that moment.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, String, select
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import now
from app.core.db import Base, uuid_pk
from app.core.errors import validation_error


class FeeConfig(Base):
    __tablename__ = "fee_configs"
    __table_args__ = (Index("ix_fee_configs_key_effective_from", "key", "effective_from"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    key: Mapped[str] = mapped_column(String, nullable=False)
    value: Mapped[Any] = mapped_column(JSONB, nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", use_alter=True), nullable=True
    )


@dataclass(frozen=True)
class ConfigSpec:
    default: Any
    kind: str  # int | float | bool | str | time | json
    description: str
    minimum: float | None = None
    maximum: float | None = None
    group: str = "general"


CONFIG_SPECS: dict[str, ConfigSpec] = {
    # Delivery pricing (SDD §14; Appendix C #2)
    "delivery.base_fee": ConfigSpec(2500, "int", "Base delivery fee (UGX)", 0, 50000, "fees"),
    "delivery.per_km": ConfigSpec(1000, "int", "Fee per road kilometre (UGX)", 0, 10000, "fees"),
    "delivery.min_fee": ConfigSpec(3000, "int", "Minimum delivery fee (UGX)", 0, 50000, "fees"),
    "delivery.max_fee": ConfigSpec(15000, "int", "Maximum delivery fee (UGX)", 0, 100000, "fees"),
    "delivery.rounding": ConfigSpec(500, "int", "Round delivery fee to this step (UGX)", 1, 5000, "fees"),
    "delivery.road_factor_pct": ConfigSpec(
        130, "int", "Straight-line to road distance factor (%)", 100, 250, "fees"
    ),
    "small_order.threshold": ConfigSpec(
        20000, "int", "Subtotal below which the small-order fee applies", 0, 1_000_000, "fees"
    ),
    "small_order.fee": ConfigSpec(1000, "int", "Small-order fee (UGX, 0 = off)", 0, 20000, "fees"),
    "return_trip.fee": ConfigSpec(0, "int", "Return-at-door trip fee (free during pilot)", 0, 20000, "fees"),
    # Commission and earnings (SDD §4.1; Appendix C #1)
    "commission.default_bps": ConfigSpec(
        1200, "int", "Default commission (basis points)", 0, 5000, "commission"
    ),
    "commission.category_bps": ConfigSpec(
        {}, "json", "Commission per category slug (basis points)", group="commission"
    ),
    "rider.delivery_share_bps": ConfigSpec(
        8000, "int", "Rider share of delivery fee (basis points)", 0, 10000, "commission"
    ),
    "rider.cash_limit": ConfigSpec(
        200000, "int", "Default COD cash a rider may hold (UGX)", 0, 5_000_000, "riders"
    ),
    "rider.offer_radius_km": ConfigSpec(
        8, "int", "Max distance from store to offer a job (km)", 1, 50, "riders"
    ),
    "rider.location_fresh_minutes": ConfigSpec(
        10, "int", "Rider location older than this is ignored", 1, 120, "riders"
    ),
    "cod.overdue_days": ConfigSpec(2, "int", "Unremitted COD cash alert after N days", 1, 30, "riders"),
    # Timers (SDD §12.3)
    "timers.seller_response_minutes": ConfigSpec(
        10, "int", "Seller response window (store hours only)", 1, 60, "timers"
    ),
    "timers.seller_reminder_minutes": ConfigSpec(
        3, "int", "Remind seller this many minutes before timeout", 1, 30, "timers"
    ),
    "timers.payment_window_minutes": ConfigSpec(10, "int", "Mobile-money payment window", 1, 60, "timers"),
    "payments.max_prompts": ConfigSpec(3, "int", "Max payment prompts per order", 1, 10, "payments"),
    "payments.mobile_money_enabled": ConfigSpec(
        True, "bool", "Accept MTN MoMo and Airtel Money", group="payments"
    ),
    "timers.rider_offer_seconds": ConfigSpec(45, "int", "Rider job offer window", 10, 300, "timers"),
    "dispatch.max_riders": ConfigSpec(5, "int", "Riders offered before an ops exception", 1, 50, "timers"),
    "dispatch.max_minutes": ConfigSpec(
        10, "int", "Minutes without a rider before an ops exception", 1, 120, "timers"
    ),
    "timers.try_on_minutes": ConfigSpec(10, "int", "Try-at-door wait", 1, 60, "timers"),
    "timers.unreachable_minutes": ConfigSpec(10, "int", "Customer unreachable wait", 1, 60, "timers"),
    "payout.hold_hours": ConfigSpec(
        48, "int", "Seller payout holding period after delivery", 0, 720, "payouts"
    ),
    "payout.minimum": ConfigSpec(10000, "int", "Minimum payout amount (UGX)", 0, 1_000_000, "payouts"),
    # Discovery (SDD §16, §17)
    "ranking.weights": ConfigSpec(
        {
            "style": 0.25,
            "occasion": 0.20,
            "size": 0.15,
            "colour": 0.08,
            "distance": 0.10,
            "popularity": 0.07,
            "price": 0.05,
            "reliability": 0.07,
            "freshness": 0.03,
        },
        "json",
        "Ranking weights (SDD §16.2)",
        group="discovery",
    ),
    "deliver_today.cutoff": ConfigSpec(
        "20:00", "time", "Latest promised delivery time (EAT)", group="discovery"
    ),
    "deliver_today.speed_kmh": ConfigSpec(
        20, "int", "Average boda speed off-peak (km/h)", 5, 60, "discovery"
    ),
    "deliver_today.peak_speed_kmh": ConfigSpec(
        12, "int", "Average boda speed at peak (km/h)", 3, 60, "discovery"
    ),
    "deliver_today.peak_hours": ConfigSpec(
        [["07:00", "09:30"], ["17:00", "19:30"]], "json", "Peak traffic windows (EAT)", group="discovery"
    ),
    "deliver_today.pickup_buffer_minutes": ConfigSpec(15, "int", "Rider pickup buffer", 0, 120, "discovery"),
    "stock.freshness_hours": ConfigSpec(
        48, "int", "Stock confirmation counts as fresh for N hours", 1, 720, "discovery"
    ),
}


def validate_value(key: str, value: Any) -> Any:
    spec = CONFIG_SPECS.get(key)
    if spec is None:
        raise validation_error("Unknown setting", key=f"{key} is not a known setting")
    kind = spec.kind
    ok = (
        (kind == "int" and isinstance(value, int) and not isinstance(value, bool))
        or (kind == "float" and isinstance(value, int | float) and not isinstance(value, bool))
        or (kind == "bool" and isinstance(value, bool))
        or (kind == "str" and isinstance(value, str))
        or (kind == "json" and isinstance(value, dict | list))
        or (kind == "time" and isinstance(value, str) and _is_hhmm(value))
    )
    if not ok:
        raise validation_error("Invalid setting value", key=f"{key} must be {kind}")
    if kind in ("int", "float"):
        if spec.minimum is not None and value < spec.minimum:
            raise validation_error("Value too small", key=f"{key} must be at least {spec.minimum}")
        if spec.maximum is not None and value > spec.maximum:
            raise validation_error("Value too large", key=f"{key} must be at most {spec.maximum}")
    if key == "ranking.weights" and not all(isinstance(v, int | float) and v >= 0 for v in value.values()):
        raise validation_error("Invalid weights", key="weights must be non-negative numbers")
    return value


def _is_hhmm(value: str) -> bool:
    parts = value.split(":")
    return (
        len(parts) == 2
        and all(p.isdigit() for p in parts)
        and 0 <= int(parts[0]) < 24
        and 0 <= int(parts[1]) < 60
    )


async def get_configs(session: AsyncSession, keys: list[str], at: datetime | None = None) -> dict[str, Any]:
    """Values effective at ``at`` (default now); missing keys fall back to their default."""
    moment = at or now()
    rows = (
        await session.execute(
            select(FeeConfig.key, FeeConfig.value)
            .where(FeeConfig.key.in_(keys), FeeConfig.effective_from <= moment)
            .order_by(FeeConfig.key, FeeConfig.effective_from.desc())
            .distinct(FeeConfig.key)
        )
    ).all()
    found = {k: v for k, v in rows}
    return {k: found.get(k, CONFIG_SPECS[k].default if k in CONFIG_SPECS else None) for k in keys}


async def get_config(session: AsyncSession, key: str, at: datetime | None = None) -> Any:
    return (await get_configs(session, [key], at))[key]


async def set_config(
    session: AsyncSession,
    key: str,
    value: Any,
    *,
    effective_from: datetime | None = None,
    updated_by: uuid.UUID | None = None,
) -> FeeConfig:
    """Append a new version of a setting; history is kept (never updated in place)."""
    row = FeeConfig(
        key=key,
        value=validate_value(key, value),
        effective_from=effective_from or now(),
        updated_by=updated_by,
    )
    session.add(row)
    await session.flush()
    return row
