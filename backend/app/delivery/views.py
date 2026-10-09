"""Rider job cards and the delivery part of order responses.

Privacy (SDD §21): phone numbers only while the delivery is active; the pickup code only to the
seller once the rider is at the store; the drop-off code only to the customer while in transit;
the rider's position only after pickup (TRK-01).
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config_store import get_config
from app.core.geo import GeoPoint, point_latlng
from app.delivery import codes, repository
from app.delivery.models import Delivery
from app.delivery.schemas import DeliveryJob, JobItem, Stop
from app.delivery.states import AFTER_PICKUP, NEXT_ACTION, RIDER_ACTIVE
from app.identity import service as identity
from app.orders import service as orders
from app.orders.schemas import DeliveryInfo, RiderInfo
from app.orders.service import Order
from app.profiles import service as profiles
from app.stores import service as stores


def _point(value: Any) -> GeoPoint:
    lat, lng = point_latlng(value) or (0.0, 0.0)
    return GeoPoint(lat=lat, lng=lng)


async def job(session: AsyncSession, d: Delivery, offer_expires_at: Any = None) -> DeliveryJob:
    order = await orders.get_order(session, d.order_id)
    store = await stores.get_data(session, order.store_id)
    active = d.status in RIDER_ACTIVE
    phones = await identity.phones_for(session, [store.owner_user_id]) if active else {}
    snap = order.address_snapshot
    return DeliveryJob(
        id=d.id,
        order_id=order.id,
        order_code=order.code,
        status=d.status,
        title=NEXT_ACTION.get(d.status if not offer_expires_at else "OFFERED", d.status),
        pickup=Stop(
            name=store.name,
            area=store.area,
            location=_point(d.pickup_location),
            phone=phones.get(store.owner_user_id),
        ),
        dropoff=Stop(
            name=snap.get("label") or "Customer",
            area=snap.get("area"),
            landmark=snap.get("landmark") if active or offer_expires_at else None,
            notes=snap.get("notes") if active else None,
            location=_point(d.dropoff_location),
            phone=snap.get("contact_phone") if active else None,
        ),
        items=[
            JobItem(
                id=i.id,
                product_name=i.product_name_snapshot,
                size=i.size_snapshot,
                colour=i.colour_snapshot,
                quantity=i.quantity,
                unit_price=i.unit_price,
                returned_quantity=i.returned_quantity,
            )
            for i in order.items
        ],
        try_at_door=order.try_at_door,
        distance_km=float(d.distance_km or 0),
        fee=d.fee,
        earning=d.rider_earning,
        cod_amount=d.cod_amount,
        cash_collected=d.cash_collected,
        offer_expires_at=offer_expires_at,
        arrived_dropoff_at=d.arrived_dropoff_at,
        try_on_minutes=int(await get_config(session, "timers.try_on_minutes")),
        failure_reason=d.failure_reason,
    )


async def rider_info(
    session: AsyncSession, d: Delivery, show_phone: bool, show_location: bool
) -> RiderInfo | None:
    if d.rider_id is None:
        return None
    profile = await repository.get_profile(session, d.rider_id)
    names = await profiles.display_names(session, [d.rider_id])
    phones = await identity.phones_for(session, [d.rider_id]) if show_phone else {}
    lat_lng = point_latlng(profile.current_location) if profile and show_location else None
    return RiderInfo(
        name=names.get(d.rider_id) or "Your rider",
        phone=phones.get(d.rider_id),
        vehicle=profile.vehicle_type if profile else None,
        plate=profile.plate_number if profile else None,
        lat=lat_lng[0] if lat_lng else None,
        lng=lat_lng[1] if lat_lng else None,
        location_at=profile.last_location_at if profile and lat_lng else None,
    )


async def order_extension(session: AsyncSession, order: Order, view: str) -> dict[str, Any]:
    d = await repository.by_order(session, order.id)
    if d is None:
        return {}
    active = d.status in RIDER_ACTIVE
    info = DeliveryInfo(
        id=d.id,
        status=d.status,
        rider=await rider_info(
            session,
            d,
            show_phone=active and view in ("customer", "seller", "staff"),
            show_location=d.status in AFTER_PICKUP or view == "staff",
        ),
        cod_amount=d.cod_amount,
        failure_reason=d.failure_reason if view in ("staff", "customer") else None,
    )
    if view == "seller" and d.status == "AT_PICKUP":
        info.pickup_code = codes.reveal(d.id, "pickup", d.pickup_code_hash)
    if view == "seller" and d.status in ("PARTIALLY_DELIVERED", "RETURNING"):
        info.return_code = codes.reveal(d.id, "return", d.return_code_hash)
    if view == "customer" and order.status == "IN_TRANSIT":
        info.dropoff_code = codes.reveal(d.id, "dropoff", d.dropoff_code_hash)
    return {"delivery": info}


async def recent_jobs(session: AsyncSession, rider_id: uuid.UUID) -> list[DeliveryJob]:
    return [await job(session, d) for d in await repository.recent_for_rider(session, rider_id)]
