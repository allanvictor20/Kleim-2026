"""Quote, zones, coupons and settlement: the only place money is calculated (ORD-02, SDD §11.1)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.addresses import service as addresses
from app.addresses.service import AddressData
from app.audit.service import record_audit
from app.cart import service as cart
from app.catalog import service as catalog
from app.core.clock import now
from app.core.config_store import get_config, get_configs
from app.core.db import commit
from app.core.errors import DomainError, NotFound, validation_error
from app.core.geo import haversine_m, polygon_ring, polygon_wkt
from app.integrations.maps import get_maps
from app.pricing import calc, repository
from app.pricing.models import Coupon, CouponRedemption, DeliveryZone
from app.stores import service as stores
from app.stores.service import StoreData

FEE_KEYS = [
    "delivery.base_fee",
    "delivery.per_km",
    "delivery.min_fee",
    "delivery.max_fee",
    "delivery.rounding",
    "delivery.road_factor_pct",
    "small_order.threshold",
    "small_order.fee",
]


@dataclass(frozen=True)
class QuoteLine:
    variant_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    size: str
    colour: str
    quantity: int
    unit_price: int
    snapshot_price: int
    available: int
    image_url: str | None
    category_id: uuid.UUID | None


@dataclass(frozen=True)
class Quote:
    store: StoreData
    address: AddressData
    lines: list[QuoteLine]
    subtotal: int
    delivery_fee: int
    small_order_fee: int
    discount: int
    total: int
    distance_m: int
    zone_id: uuid.UUID
    zone_name: str
    arrives_by: datetime
    arrives_today: bool
    coupon_id: uuid.UUID | None = None
    coupon_funded_by: str | None = None
    warnings: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ zones


async def zone_for_point(session: AsyncSession, lat: float, lng: float) -> DeliveryZone | None:
    return await repository.zone_containing(session, lat, lng)


async def list_zones(session: AsyncSession) -> list[DeliveryZone]:
    return list(await repository.zones(session))


def zone_ring(zone: DeliveryZone) -> list[tuple[float, float]]:
    return polygon_ring(zone.area)


async def save_zone(
    session: AsyncSession,
    *,
    zone_id: uuid.UUID | None,
    name: str,
    ring: list[tuple[float, float]],
    surcharge: int,
    active: bool,
    actor_id: uuid.UUID | None,
) -> DeliveryZone:
    """Admin zone editor (ADM-04); audited. A zone needs at least three corners."""
    if len(ring) < 3:
        raise validation_error("Draw at least three corners", area="needs 3 or more points")
    if surcharge < 0:
        raise validation_error("Surcharge cannot be negative", surcharge="must be 0 or more")
    if zone_id:
        zone = await repository.get_zone(session, zone_id)
        if zone is None:
            raise NotFound("Zone")
        before: dict[str, Any] | None = {
            "name": zone.name,
            "surcharge": zone.surcharge,
            "active": zone.active,
        }
    else:
        zone = DeliveryZone(name=name, area=polygon_wkt(ring), surcharge=surcharge, active=active)
        session.add(zone)
        before = None
    zone.name, zone.surcharge, zone.active = name, surcharge, active
    zone.area = polygon_wkt(ring)
    await session.flush()
    await record_audit(
        session,
        actor_id,
        "zone.save",
        "delivery_zone",
        zone.id,
        before,
        {"name": name, "surcharge": surcharge, "active": active, "corners": len(ring)},
    )
    await commit(session)
    await session.refresh(zone)
    return zone


# ------------------------------------------------------------------ distance and fees


async def distance_between(store: StoreData, lat: float, lng: float, road_factor_pct: int) -> int:
    straight = haversine_m((store.lat, store.lng), (lat, lng))
    road = await get_maps().road_distance_m((store.lat, store.lng), (lat, lng))
    return calc.billable_distance_m(road, straight, road_factor_pct)


def rules_from(cfg: dict[str, Any]) -> calc.DeliveryRules:
    return calc.DeliveryRules(
        base_fee=int(cfg["delivery.base_fee"]),
        per_km=int(cfg["delivery.per_km"]),
        min_fee=int(cfg["delivery.min_fee"]),
        max_fee=int(cfg["delivery.max_fee"]),
        rounding=int(cfg["delivery.rounding"]),
        road_factor_pct=int(cfg["delivery.road_factor_pct"]),
    )


async def _arrival(
    session: AsyncSession, store: StoreData, distance_m: int, at: datetime
) -> tuple[datetime, bool]:
    try:
        from app.recommendations.deliver_today import promise_at
    except ImportError:
        minutes = (
            int(await get_config(session, "timers.seller_response_minutes", at)) + store.prep_minutes + 15
        )
        eta = at + timedelta(minutes=minutes + max(5, distance_m // 333))  # about 20 km/h
        return eta, eta.date() == at.date()
    promise = await promise_at(session, store, distance_m, at)
    return promise.arrives_by, promise.today


# ------------------------------------------------------------------ coupons


def _rules(c: Coupon) -> calc.CouponRules:
    return calc.CouponRules(
        code=c.code,
        type=c.type,
        value=c.value,
        min_subtotal=c.min_subtotal,
        funded_by=c.funded_by,
        max_uses=c.max_uses,
        per_user_limit=c.per_user_limit,
        starts_at=c.starts_at,
        ends_at=c.ends_at,
        active=c.active,
    )


async def apply_coupon(
    session: AsyncSession, code: str, user_id: uuid.UUID, subtotal: int, at: datetime
) -> tuple[Coupon, int]:
    coupon = await repository.coupon_by_code(session, code)
    if coupon is None:
        raise DomainError("COUPON_INVALID", "We don’t recognise that code", {"reason": "unknown"})
    uses, mine = await repository.redemption_counts(session, coupon.id, user_id)
    try:
        return coupon, calc.coupon_discount(_rules(coupon), subtotal, at=at, uses=uses, uses_by_user=mine)
    except calc.CouponRejected as exc:
        raise DomainError("COUPON_INVALID", exc.reason, {"reason": exc.reason}) from exc


async def redeem(
    session: AsyncSession, coupon_id: uuid.UUID, order_id: uuid.UUID, user_id: uuid.UUID, amount: int
) -> None:
    await repository.add(
        session, CouponRedemption(coupon_id=coupon_id, order_id=order_id, user_id=user_id, amount=amount)
    )


async def list_coupons(session: AsyncSession) -> list[Coupon]:
    return list(await repository.coupons(session))


async def create_coupon(session: AsyncSession, data: dict[str, Any], actor_id: uuid.UUID) -> Coupon:
    """PROMO-01: percent (basis points) or fixed UGX, min spend, window, usage limits. Audited."""
    if await repository.coupon_by_code(session, data["code"]):
        raise validation_error("That code already exists", code="already exists")
    if data["type"] == "percent" and not 0 < data["value"] <= 10000:
        raise validation_error("Percent coupons are 1–10000 basis points", value="out of range")
    coupon = Coupon(**{**data, "code": data["code"].strip().upper(), "active": True})
    await repository.add(session, coupon)
    await record_audit(
        session,
        actor_id,
        "coupon.create",
        "coupon",
        coupon.id,
        None,
        {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in data.items()},
    )
    await commit(session)
    return coupon


async def set_coupon_active(
    session: AsyncSession, coupon_id: uuid.UUID, active: bool, actor_id: uuid.UUID
) -> Coupon:
    coupon = await repository.get_coupon(session, coupon_id)
    if coupon is None:
        raise NotFound("Coupon")
    before = {"active": coupon.active}
    coupon.active = active
    await record_audit(
        session,
        actor_id,
        "coupon.active" if active else "coupon.deactivate",
        "coupon",
        coupon.id,
        before,
        {"active": active},
    )
    await commit(session)
    return coupon


# ------------------------------------------------------------------ quote


async def quote(
    session: AsyncSession,
    user_id: uuid.UUID,
    address_id: uuid.UUID,
    coupon_code: str | None,
    *,
    at: datetime | None = None,
    lock: bool = False,
) -> Quote:
    """Re-checks stock and prices every time (M4 rule). Raises OUTSIDE_SERVICE_AREA, OUT_OF_STOCK,
    COUPON_INVALID; a price change since adding is reported in ``warnings``."""
    moment = at or now()
    lines_in_cart = await cart.active_lines(session, user_id)
    if not lines_in_cart:
        raise validation_error("Your bag is empty", cart="empty")
    store_id = lines_in_cart[0].store_id
    store = await stores.get_data(session, store_id)
    if store.status != "active":
        raise DomainError("STORE_NOT_ACTIVE", "This store isn’t taking orders right now")
    address = await addresses.get_owned(session, user_id, address_id)
    zone = await zone_for_point(session, address.lat, address.lng)
    if zone is None:
        raise DomainError(
            "OUTSIDE_SERVICE_AREA",
            "We don’t deliver to this address yet. Choose an address inside our zones.",
            {"address_id": str(address_id)},
        )
    cfg = await get_configs(session, FEE_KEYS, moment)
    rules = rules_from(cfg)
    distance = await distance_between(store, address.lat, address.lng, rules.road_factor_pct)
    if haversine_m((store.lat, store.lng), (address.lat, address.lng)) > store.service_radius_km * 1000:
        raise DomainError(
            "OUTSIDE_SERVICE_AREA",
            f"{store.name} doesn’t deliver this far. Try a closer store or address.",
            {"store_id": str(store.id)},
        )

    infos = await catalog.variant_infos(session, [line.variant_id for line in lines_in_cart])
    lines: list[QuoteLine] = []
    warnings: list[str] = []
    for line in lines_in_cart:
        info = infos.get(line.variant_id)
        if info is None or not info.purchasable or info.available < line.quantity:
            raise DomainError(
                "OUT_OF_STOCK",
                f"{info.product_name if info else 'An item'} is no longer available in that quantity",
                {"variant_id": str(line.variant_id), "available": info.available if info else 0},
            )
        if info.unit_price != line.unit_price_snapshot:
            warnings.append(f"PRICE_CHANGED:{line.variant_id}")
        lines.append(
            QuoteLine(
                variant_id=line.variant_id,
                product_id=info.product_id,
                product_name=info.product_name,
                size=info.size,
                colour=info.colour,
                quantity=line.quantity,
                unit_price=info.unit_price,
                snapshot_price=line.unit_price_snapshot,
                available=info.available,
                image_url=info.image_url,
                category_id=info.category_id,
            )
        )
    subtotal = sum(line.unit_price * line.quantity for line in lines)
    fee = calc.delivery_fee(distance, rules, zone.surcharge)
    coupon: Coupon | None = None
    discount = 0
    if coupon_code:
        coupon, discount = await apply_coupon(session, coupon_code, user_id, subtotal, moment)
    t = calc.totals(
        subtotal,
        fee,
        discount,
        small_order_threshold=int(cfg["small_order.threshold"]),
        small_order_fee=int(cfg["small_order.fee"]),
    )
    arrives_by, today = await _arrival(session, store, distance, moment)
    return Quote(
        store=store,
        address=address,
        lines=lines,
        subtotal=t.subtotal,
        delivery_fee=t.delivery_fee,
        small_order_fee=t.small_order_fee,
        discount=t.discount,
        total=t.total,
        distance_m=distance,
        zone_id=zone.id,
        zone_name=zone.name,
        arrives_by=arrives_by,
        arrives_today=today,
        coupon_id=coupon.id if coupon else None,
        coupon_funded_by=coupon.funded_by if coupon else None,
        warnings=warnings,
    )


# ------------------------------------------------------------------ settlement (M7, M9)


async def commission_bps(
    session: AsyncSession, category_ids: list[uuid.UUID | None], at: datetime
) -> list[int]:
    """Commission per line from fee_configs at the order time: category slug override, else default."""
    cfg = await get_configs(session, ["commission.default_bps", "commission.category_bps"], at)
    default = int(cfg["commission.default_bps"])
    by_slug: dict[str, int] = {k: int(v) for k, v in (cfg["commission.category_bps"] or {}).items()}
    slugs = await catalog.category_slugs(session)
    out = []
    for cid in category_ids:
        slug = slugs.get(cid) if cid else None
        out.append(by_slug.get(slug, default) if slug else default)
    return out


async def settle_order(
    session: AsyncSession,
    *,
    lines: list[tuple[int, int, int, uuid.UUID | None]],
    delivery_fee: int,
    small_order_fee: int,
    discount: int,
    discount_funded_by: str,
    ordered_at: datetime,
) -> calc.Settlement:
    """``lines`` = (unit_price, quantity, kept_quantity, category_id). Config is read as of order time
    so later setting changes never affect existing orders (M10 rule)."""
    bps = await commission_bps(session, [c for _p, _q, _k, c in lines], ordered_at)
    cfg = await get_configs(session, ["rider.delivery_share_bps", "return_trip.fee"], ordered_at)
    return calc.settle(
        [calc.SettleLine(p, q, k, b) for (p, q, k, _c), b in zip(lines, bps, strict=True)],
        delivery_fee=delivery_fee,
        small_order_fee=small_order_fee,
        discount=discount,
        discount_funded_by=discount_funded_by,
        rider_share_bps=int(cfg["rider.delivery_share_bps"]),
        return_trip_fee=int(cfg["return_trip.fee"]),
    )


async def rider_earning_for(session: AsyncSession, delivery_fee: int, at: datetime) -> int:
    return calc.apply_bps(delivery_fee, int(await get_config(session, "rider.delivery_share_bps", at)))
