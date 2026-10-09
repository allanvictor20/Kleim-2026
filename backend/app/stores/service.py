"""Store profile, hours, prep time, radius, payout details and status (SEL-01)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit
from app.core.clock import now
from app.core.db import commit
from app.core.errors import Forbidden, NotFound
from app.core.events import bus
from app.core.geo import KAMPALA_CENTRE, GeoPoint, point_latlng, point_wkt
from app.core.pagination import PAGE_SIZE, next_offset_cursor, offset_from
from app.identity.service import CurrentUser
from app.stores import hours, repository
from app.stores.models import Store
from app.stores.schemas import SellerStoreOut, StoreInput, StoreOut, StorePage, StorePatch


@dataclass(frozen=True)
class StoreData:
    """What other modules may know about a store."""

    id: uuid.UUID
    owner_user_id: uuid.UUID
    name: str
    status: str
    lat: float
    lng: float
    area: str | None
    opening_hours: dict[str, Any]
    prep_minutes: int
    service_radius_km: int
    reliability_score: int
    payout_method: str | None
    payout_account: str | None

    def is_open(self, at: datetime | None = None) -> bool:
        return hours.is_open(self.opening_hours, at or now())


def to_data(s: Store) -> StoreData:
    lat, lng = point_latlng(s.location) or KAMPALA_CENTRE
    return StoreData(
        s.id,
        s.owner_user_id,
        s.name,
        s.status,
        lat,
        lng,
        s.address_text,
        s.opening_hours,
        s.prep_minutes,
        s.service_radius_km,
        s.reliability_score if s.reliability_score is not None else 100,
        s.payout_method,
        s.payout_account,
    )


def public_out(s: Store, distance_m: float | None = None) -> StoreOut:
    d = to_data(s)
    return StoreOut(
        id=s.id,
        name=s.name,
        description=s.description,
        area=s.address_text,
        status=s.status,
        is_open=d.is_open(),
        distance_km=round(distance_m / 1000, 1) if distance_m is not None else None,
        reliability_score=d.reliability_score,
        location=GeoPoint(lat=d.lat, lng=d.lng),
    )


def seller_out(s: Store) -> SellerStoreOut:
    base = public_out(s)
    return SellerStoreOut(
        **base.model_dump(),
        address_text=s.address_text,
        opening_hours=s.opening_hours,
        prep_minutes=s.prep_minutes,
        service_radius_km=s.service_radius_km,
        payout_method=s.payout_method,
        payout_account=s.payout_account,
        kyc_status=s.kyc_status,
        kyc_documents=s.kyc_documents,
    )


# ------------------------------------------------------------------ queries for other modules


async def get_data(session: AsyncSession, store_id: uuid.UUID) -> StoreData:
    store = await repository.get(session, store_id)
    if store is None:
        raise NotFound("Store")
    return to_data(store)


async def get_many(session: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, StoreData]:
    return {s.id: to_data(s) for s in await repository.get_many(session, ids)}


async def owned_store_ids(session: AsyncSession, owner_id: uuid.UUID) -> list[uuid.UUID]:
    return [s.id for s in await repository.for_owner(session, owner_id)]


async def require_owned(session: AsyncSession, user: CurrentUser, store_id: uuid.UUID) -> Store:
    """Sellers may only touch their own store (M2 rule); staff may read any."""
    store = await repository.get(session, store_id)
    if store is None:
        raise NotFound("Store")
    if store.owner_user_id != user.id:
        raise Forbidden("This is not your store")
    return store


async def default_store_for(session: AsyncSession, user: CurrentUser) -> Store:
    stores = await repository.for_owner(session, user.id)
    if not stores:
        raise NotFound("Store")
    return stores[0]


async def distance_m(session: AsyncSession, store_id: uuid.UUID, lat: float, lng: float) -> float | None:
    return await repository.distance_m(session, store_id, lat, lng)


async def active_stores(session: AsyncSession) -> list[StoreData]:
    return [to_data(s) for s in await repository.all_active(session)]


# ------------------------------------------------------------------ seller actions


async def create(session: AsyncSession, user: CurrentUser, body: StoreInput) -> Store:
    store = await repository.add(
        session,
        Store(
            owner_user_id=user.id,
            name=body.name,
            description=body.description,
            location=point_wkt(body.location.lat, body.location.lng),
            address_text=body.address_text,
            status="pending",
            opening_hours=body.opening_hours,
            prep_minutes=body.prep_minutes,
            service_radius_km=body.service_radius_km,
            payout_method=body.payout_method,
            payout_account=body.payout_account,
        ),
    )
    await bus.publish(session, "store.created", {"store_id": str(store.id), "owner_user_id": str(user.id)})
    await commit(session)
    return store


async def update(session: AsyncSession, user: CurrentUser, store_id: uuid.UUID, body: StorePatch) -> Store:
    store = await require_owned(session, user, store_id)
    data = body.model_dump(exclude_unset=True)
    before = {k: getattr(store, k) for k in ("payout_method", "payout_account")}
    if body.location is not None:
        store.location = point_wkt(body.location.lat, body.location.lng)
    for key in (
        "name",
        "description",
        "address_text",
        "opening_hours",
        "prep_minutes",
        "service_radius_km",
        "payout_method",
        "payout_account",
    ):
        if key in data and data[key] is not None:
            setattr(store, key, data[key])
    if body.kyc_documents is not None:
        store.kyc_documents = body.kyc_documents
        store.kyc_status = "submitted"
    if any(k in data for k in ("payout_method", "payout_account")):  # financial detail change is audited
        await record_audit(
            session,
            user.id,
            "store.payout_details",
            "store",
            store.id,
            before,
            {k: getattr(store, k) for k in ("payout_method", "payout_account")},
        )
    await session.flush()
    await commit(session)
    await session.refresh(store)
    return store


async def my_stores(session: AsyncSession, user: CurrentUser) -> list[Store]:
    return list(await repository.for_owner(session, user.id))


# ------------------------------------------------------------------ browse (M3)


async def browse(session: AsyncSession, origin: tuple[float, float] | None, cursor: str | None) -> StorePage:
    offset = offset_from(cursor)
    lat, lng = origin or KAMPALA_CENTRE
    rows = await repository.active_near(
        session, lat, lng, offset, PAGE_SIZE + 1, within_radius=origin is not None
    )
    has_more = len(rows) > PAGE_SIZE
    rows = rows[:PAGE_SIZE]
    return StorePage(
        items=[public_out(s, m if origin else None) for s, m in rows],
        next_cursor=next_offset_cursor(offset, len(rows), has_more),
    )


async def public_detail(
    session: AsyncSession, store_id: uuid.UUID, origin: tuple[float, float] | None = None
) -> StoreOut:
    store = await repository.get(session, store_id)
    if store is None or store.status != "active":  # pending/suspended stores never appear (M3 rule)
        raise NotFound("Store")
    distance = await repository.distance_m(session, store.id, *origin) if origin else None
    return public_out(store, distance)


# ------------------------------------------------------------------ admin and jobs


async def set_status(
    session: AsyncSession,
    store_id: uuid.UUID,
    status: str,
    actor_id: uuid.UUID | None,
    reason: str | None = None,
) -> Store:
    store = await repository.get(session, store_id)
    if store is None:
        raise NotFound("Store")
    before = {"status": store.status, "kyc_status": store.kyc_status}
    store.status = status
    if status == "active":
        store.kyc_status = "verified"
    await record_audit(
        session, actor_id, f"store.{status}", "store", store.id, before, {"status": status, "reason": reason}
    )
    await bus.publish(
        session, f"store.{status}", {"store_id": str(store.id), "owner_user_id": str(store.owner_user_id)}
    )
    return store


async def stores_with_status(session: AsyncSession, status: str) -> list[Store]:
    return list(await repository.by_status(session, status))


async def stores_of_owner(session: AsyncSession, owner_id: uuid.UUID) -> list[Store]:
    return list(await repository.for_owner(session, owner_id))


async def set_reliability(session: AsyncSession, store_id: uuid.UUID, score: int) -> None:
    store = await repository.get(session, store_id)
    if store is not None:
        store.reliability_score = max(0, min(100, score))
