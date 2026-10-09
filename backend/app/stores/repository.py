import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.geo import point_wkt
from app.stores.models import Store


async def get(session: AsyncSession, store_id: uuid.UUID) -> Store | None:
    return await session.get(Store, store_id)


async def get_many(session: AsyncSession, ids: Sequence[uuid.UUID]) -> Sequence[Store]:
    if not ids:
        return []
    return (await session.scalars(select(Store).where(Store.id.in_(ids)))).all()


async def for_owner(session: AsyncSession, owner_id: uuid.UUID) -> Sequence[Store]:
    return (
        await session.scalars(select(Store).where(Store.owner_user_id == owner_id).order_by(Store.created_at))
    ).all()


async def add(session: AsyncSession, store: Store) -> Store:
    session.add(store)
    await session.flush()
    await session.refresh(store)
    return store


async def by_status(session: AsyncSession, status: str, limit: int = 200) -> Sequence[Store]:
    return (
        await session.scalars(
            select(Store).where(Store.status == status).order_by(Store.created_at).limit(limit)
        )
    ).all()


async def active_near(
    session: AsyncSession, lat: float, lng: float, offset: int, limit: int, within_radius: bool
) -> list[tuple[Store, float]]:
    """Active stores ordered by distance; optionally only those whose radius covers the point."""
    pin = func.ST_GeogFromText(point_wkt(lat, lng))
    distance = func.ST_Distance(Store.location, pin)
    stmt: Any = select(Store, distance.label("m")).where(Store.status == "active")
    if within_radius:
        stmt = stmt.where(func.ST_DWithin(Store.location, pin, Store.service_radius_km * 1000))
    rows = (await session.execute(stmt.order_by(distance).offset(offset).limit(limit))).all()
    return [(s, float(m)) for s, m in rows]


async def distance_m(session: AsyncSession, store_id: uuid.UUID, lat: float, lng: float) -> float | None:
    pin = func.ST_GeogFromText(point_wkt(lat, lng))
    value = await session.scalar(select(func.ST_Distance(Store.location, pin)).where(Store.id == store_id))
    return float(value) if value is not None else None


async def all_active(session: AsyncSession) -> Sequence[Store]:
    return (await session.scalars(select(Store).where(Store.status == "active"))).all()
