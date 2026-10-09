from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.geo import point_wkt
from app.pricing.models import Coupon, CouponRedemption, DeliveryZone


async def zone_containing(session: AsyncSession, lat: float, lng: float) -> DeliveryZone | None:
    pin = func.ST_GeogFromText(point_wkt(lat, lng))
    return await session.scalar(
        select(DeliveryZone)
        .where(DeliveryZone.active.is_(True), func.ST_Covers(DeliveryZone.area, pin))
        .order_by(DeliveryZone.surcharge, DeliveryZone.name)
        .limit(1)
    )


async def zones(session: AsyncSession) -> Sequence[DeliveryZone]:
    return (await session.scalars(select(DeliveryZone).order_by(DeliveryZone.name))).all()


async def get_zone(session: AsyncSession, zone_id: uuid.UUID) -> DeliveryZone | None:
    return await session.get(DeliveryZone, zone_id)


async def coupon_by_code(session: AsyncSession, code: str) -> Coupon | None:
    return await session.scalar(select(Coupon).where(func.upper(Coupon.code) == code.strip().upper()))


async def coupons(session: AsyncSession) -> Sequence[Coupon]:
    return (await session.scalars(select(Coupon).order_by(Coupon.code))).all()


async def get_coupon(session: AsyncSession, coupon_id: uuid.UUID) -> Coupon | None:
    return await session.get(Coupon, coupon_id)


async def redemption_counts(
    session: AsyncSession, coupon_id: uuid.UUID, user_id: uuid.UUID
) -> tuple[int, int]:
    total = await session.scalar(select(func.count()).where(CouponRedemption.coupon_id == coupon_id))
    mine = await session.scalar(
        select(func.count()).where(
            CouponRedemption.coupon_id == coupon_id, CouponRedemption.user_id == user_id
        )
    )
    return int(total or 0), int(mine or 0)


async def add(session: AsyncSession, obj: object) -> None:
    session.add(obj)
    await session.flush()
