"""Address book with pin validation and zone lookup (ADDR-01, ADDR-02)."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.addresses import repository
from app.addresses.models import Address
from app.addresses.schemas import AddressInput, AddressOut, AddressPatch
from app.core.db import commit
from app.core.errors import NotFound
from app.core.events import bus
from app.core.geo import GeoPoint, point_latlng, point_wkt


@dataclass(frozen=True)
class AddressData:
    """What other modules (search, pricing, orders) may know about an address."""

    id: uuid.UUID
    user_id: uuid.UUID
    label: str
    lat: float
    lng: float
    area: str
    landmark: str | None
    notes: str | None
    contact_phone: str

    def snapshot(self) -> dict[str, Any]:
        return {
            "address_id": str(self.id),
            "label": self.label,
            "lat": self.lat,
            "lng": self.lng,
            "area": self.area,
            "landmark": self.landmark,
            "notes": self.notes,
            "contact_phone": self.contact_phone,
        }


def _clean_phone(phone: str) -> str:
    digits = re.sub(r"\s", "", phone)
    if digits.startswith("0"):
        digits = "+256" + digits[1:]
    if not digits.startswith("+"):
        digits = "+" + digits
    return digits


def to_data(a: Address) -> AddressData:
    lat, lng = point_latlng(a.location) or (0.0, 0.0)
    return AddressData(a.id, a.user_id, a.label, lat, lng, a.area, a.landmark, a.notes, a.contact_phone)


async def zone_name_for(session: AsyncSession, lat: float, lng: float) -> str | None:
    """Active delivery zone containing the point (zones are owned by pricing, M4)."""
    try:
        from app.pricing.service import zone_for_point  # deferred: pricing depends on addresses
    except ImportError:  # before M4 there are no zones
        return None
    zone = await zone_for_point(session, lat, lng)
    return zone.name if zone else None


async def to_out(session: AsyncSession, a: Address, default_id: uuid.UUID | None = None) -> AddressOut:
    d = to_data(a)
    return AddressOut(
        id=a.id,
        label=a.label,
        location=GeoPoint(lat=d.lat, lng=d.lng),
        area=a.area,
        landmark=a.landmark,
        notes=a.notes,
        contact_phone=a.contact_phone,
        zone=await zone_name_for(session, d.lat, d.lng),
        is_default=a.id == default_id,
    )


async def list_addresses(session: AsyncSession, user_id: uuid.UUID) -> list[Address]:
    return list(await repository.list_for_user(session, user_id))


async def _owned(session: AsyncSession, user_id: uuid.UUID, address_id: uuid.UUID) -> Address:
    address = await repository.get(session, address_id)
    if address is None or address.user_id != user_id:  # never reveal other users' addresses
        raise NotFound("Address")
    return address


async def get_owned(session: AsyncSession, user_id: uuid.UUID, address_id: uuid.UUID) -> AddressData:
    return to_data(await _owned(session, user_id, address_id))


async def create(session: AsyncSession, user_id: uuid.UUID, body: AddressInput) -> Address:
    first = await repository.count_for_user(session, user_id) == 0
    address = await repository.add(
        session,
        Address(
            user_id=user_id,
            label=body.label,
            location=point_wkt(body.location.lat, body.location.lng),
            area=body.area,
            landmark=body.landmark,
            notes=body.notes,
            contact_phone=_clean_phone(body.contact_phone),
        ),
    )
    await bus.publish(
        session, "address.created", {"user_id": str(user_id), "address_id": str(address.id), "first": first}
    )
    await commit(session)
    return address


async def update(
    session: AsyncSession, user_id: uuid.UUID, address_id: uuid.UUID, body: AddressPatch
) -> Address:
    address = await _owned(session, user_id, address_id)
    data = body.model_dump(exclude_unset=True)
    if "location" in data and body.location is not None:
        address.location = point_wkt(body.location.lat, body.location.lng)
    for key in ("label", "area", "landmark", "notes"):
        if key in data:
            setattr(address, key, data[key])
    if body.contact_phone:
        address.contact_phone = _clean_phone(body.contact_phone)
    await session.flush()
    await commit(session)
    await session.refresh(address)
    return address


async def delete(session: AsyncSession, user_id: uuid.UUID, address_id: uuid.UUID) -> None:
    address = await _owned(session, user_id, address_id)
    await repository.delete(session, address)
    await bus.publish(session, "address.deleted", {"user_id": str(user_id), "address_id": str(address_id)})
    await commit(session)
