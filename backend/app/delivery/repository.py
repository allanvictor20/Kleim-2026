from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import Float, cast, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.geo import point_wkt
from app.delivery.models import Delivery, DeliveryOffer, RiderProfile
from app.delivery.states import RIDER_ACTIVE


async def add(session: AsyncSession, obj: object) -> None:
    session.add(obj)
    await session.flush()


async def get(session: AsyncSession, delivery_id: uuid.UUID, *, lock: bool = False) -> Delivery | None:
    if lock:
        return await session.scalar(select(Delivery).where(Delivery.id == delivery_id).with_for_update())
    return await session.get(Delivery, delivery_id)


async def by_order(session: AsyncSession, order_id: uuid.UUID) -> Delivery | None:
    return await session.scalar(select(Delivery).where(Delivery.order_id == order_id))


async def by_orders(session: AsyncSession, order_ids: Sequence[uuid.UUID]) -> Sequence[Delivery]:
    if not order_ids:
        return []
    return (await session.scalars(select(Delivery).where(Delivery.order_id.in_(order_ids)))).all()


async def active_for_rider(session: AsyncSession, rider_id: uuid.UUID) -> Delivery | None:
    return await session.scalar(
        select(Delivery).where(Delivery.rider_id == rider_id, Delivery.status.in_(RIDER_ACTIVE)).limit(1)
    )


async def recent_for_rider(session: AsyncSession, rider_id: uuid.UUID, limit: int = 20) -> Sequence[Delivery]:
    return (
        await session.scalars(
            select(Delivery)
            .where(Delivery.rider_id == rider_id)
            .order_by(Delivery.created_at.desc())
            .limit(limit)
        )
    ).all()


async def with_status(session: AsyncSession, statuses: Sequence[str], limit: int = 200) -> Sequence[Delivery]:
    return (
        await session.scalars(
            select(Delivery).where(Delivery.status.in_(statuses)).order_by(Delivery.created_at).limit(limit)
        )
    ).all()


async def get_profile(
    session: AsyncSession, user_id: uuid.UUID, *, lock: bool = False
) -> RiderProfile | None:
    if lock:
        return await session.scalar(
            select(RiderProfile).where(RiderProfile.user_id == user_id).with_for_update()
        )
    return await session.get(RiderProfile, user_id)


async def profiles(session: AsyncSession, user_ids: Sequence[uuid.UUID]) -> Sequence[RiderProfile]:
    if not user_ids:
        return []
    return (await session.scalars(select(RiderProfile).where(RiderProfile.user_id.in_(user_ids)))).all()


async def open_offer(session: AsyncSession, delivery_id: uuid.UUID) -> DeliveryOffer | None:
    return await session.scalar(
        select(DeliveryOffer).where(
            DeliveryOffer.delivery_id == delivery_id, DeliveryOffer.response.is_(None)
        )
    )


async def open_offer_for_rider(session: AsyncSession, rider_id: uuid.UUID) -> DeliveryOffer | None:
    return await session.scalar(
        select(DeliveryOffer).where(DeliveryOffer.rider_id == rider_id, DeliveryOffer.response.is_(None))
    )


async def offers(session: AsyncSession, delivery_id: uuid.UUID) -> Sequence[DeliveryOffer]:
    return (
        await session.scalars(
            select(DeliveryOffer)
            .where(DeliveryOffer.delivery_id == delivery_id)
            .order_by(DeliveryOffer.offered_at)
        )
    ).all()


async def expired_offers(session: AsyncSession, at: datetime) -> Sequence[DeliveryOffer]:
    return (
        await session.scalars(
            select(DeliveryOffer)
            .where(DeliveryOffer.response.is_(None), DeliveryOffer.expires_at <= at)
            .with_for_update(skip_locked=True)
        )
    ).all()


async def nearby_online_riders(
    session: AsyncSession,
    lat: float,
    lng: float,
    radius_m: float,
    fresh_since: datetime,
    exclude: Sequence[uuid.UUID],
    limit: int = 10,
) -> list[tuple[uuid.UUID, float]]:
    """Online, idle riders with a fresh location near the pickup, nearest first (PostGIS)."""
    pin = func.ST_GeogFromText(point_wkt(lat, lng))
    distance = cast(func.ST_Distance(RiderProfile.current_location, pin), Float)
    busy = exists().where(Delivery.rider_id == RiderProfile.user_id, Delivery.status.in_(RIDER_ACTIVE))
    offered = exists().where(DeliveryOffer.rider_id == RiderProfile.user_id, DeliveryOffer.response.is_(None))
    stmt = (
        select(RiderProfile.user_id, distance)
        .where(
            RiderProfile.availability_status == "online",
            RiderProfile.current_location.is_not(None),
            RiderProfile.last_location_at >= fresh_since,
            func.ST_DWithin(RiderProfile.current_location, pin, radius_m),
            ~busy,
            ~offered,
        )
        .order_by(distance)
        .limit(limit)
    )
    if exclude:
        stmt = stmt.where(RiderProfile.user_id.not_in(exclude))
    return [(r[0], float(r[1])) for r in (await session.execute(stmt)).all()]


async def online_riders(session: AsyncSession) -> Sequence[RiderProfile]:
    return (
        await session.scalars(select(RiderProfile).where(RiderProfile.availability_status == "online"))
    ).all()


async def riders_by_kyc(session: AsyncSession, status: str | None = None) -> Sequence[RiderProfile]:
    stmt = select(RiderProfile)
    if status:
        stmt = stmt.where(RiderProfile.kyc_status == status)
    return (await session.scalars(stmt)).all()
