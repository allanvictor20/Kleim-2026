"""Deliveries, dispatcher and offers, handover codes and try-at-door.

RID-01..04, ORD-05, UC-03, UC-06, UC-07 and ADM-03.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import asdict
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit
from app.core import clock
from app.core.config_store import get_configs
from app.core.db import commit, sessionmaker
from app.core.errors import DomainError, Forbidden, NotFound, Unauthorized, validation_error
from app.core.events import DomainEvent, bus
from app.core.geo import point_latlng, point_wkt
from app.core.redis import get_redis
from app.core.state_machine import transition
from app.delivery import codes, repository
from app.delivery.models import Delivery, DeliveryOffer, DeliveryStatusHistory, RiderProfile
from app.delivery.states import AFTER_PICKUP, FAIL_REASONS, machine
from app.identity import service as identity
from app.identity.service import CurrentUser
from app.orders import service as orders
from app.payments import service as payments
from app.pricing import service as pricing
from app.stores import service as stores

log = logging.getLogger("kleim.delivery")

DISPATCH_KEYS = [
    "timers.rider_offer_seconds",
    "dispatch.max_riders",
    "dispatch.max_minutes",
    "rider.offer_radius_km",
    "rider.location_fresh_minutes",
]


async def _move(
    session: AsyncSession,
    d: Delivery,
    to_status: str,
    *,
    actor: uuid.UUID | None,
    reason: str | None = None,
    location: tuple[float, float] | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    await transition(
        session,
        machine,
        d,
        to_status,
        history=lambda a, b: DeliveryStatusHistory(
            delivery_id=d.id,
            from_status=a,
            to_status=b,
            actor_user_id=actor,
            reason=reason,
            location=point_wkt(*location) if location else None,
            created_at=clock.now(),
        ),
        actor_user_id=actor,
        reason=reason,
        payload={
            "order_id": str(d.order_id),
            "rider_id": str(d.rider_id) if d.rider_id else None,
            **(extra or {}),
        },
    )
    d.updated_at = clock.now()


# ------------------------------------------------------------------ rider profiles


async def ensure_profile(session: AsyncSession, user_id: uuid.UUID) -> RiderProfile:
    profile = await repository.get_profile(session, user_id)
    if profile is None:
        limit = (await get_configs(session, ["rider.cash_limit"]))["rider.cash_limit"]
        profile = RiderProfile(
            user_id=user_id,
            availability_status="offline",
            vehicle_type="boda",
            cash_limit=int(limit),
            id_verified=False,
            kyc_status="not_submitted",
        )
        await repository.add(session, profile)
    return profile


async def set_availability(
    session: AsyncSession, user: CurrentUser, online: bool, location: tuple[float, float] | None
) -> RiderProfile:
    profile = await ensure_profile(session, user.id)
    profile.availability_status = "online" if online else "offline"
    if location:
        profile.current_location = point_wkt(*location)
        profile.last_location_at = clock.now()
    await bus.publish(session, "rider.availability", {"rider_id": str(user.id), "online": online})
    await commit(session)
    await session.refresh(profile)
    if online:
        await dispatch_waiting(session)
    return profile


async def update_profile(session: AsyncSession, user: CurrentUser, data: dict[str, Any]) -> RiderProfile:
    profile = await ensure_profile(session, user.id)
    for key in ("vehicle_type", "plate_number"):
        if key in data and data[key] is not None:
            setattr(profile, key, data[key])
    if data.get("kyc_documents") is not None:
        profile.kyc_documents = data["kyc_documents"]
        profile.kyc_status = "submitted"
    await commit(session)
    return profile


async def record_location(session: AsyncSession, rider_id: uuid.UUID, lat: float, lng: float) -> None:
    """Latest position on the profile (RID-01); tracking keeps the history (M8)."""
    profile = await ensure_profile(session, rider_id)
    profile.current_location = point_wkt(lat, lng)
    profile.last_location_at = clock.now()
    active = await repository.active_for_rider(session, rider_id)
    await bus.publish(
        session,
        "rider.location",
        {
            "rider_id": str(rider_id),
            "lat": lat,
            "lng": lng,
            "at": clock.now().isoformat(),
            "order_id": str(active.order_id) if active else None,
            "after_pickup": bool(active and active.status in AFTER_PICKUP),
        },
    )
    await commit(session)


async def cash_held(session: AsyncSession, rider_id: uuid.UUID) -> int:
    try:
        from app.ledger.service import rider_cash_held
    except ImportError:  # before the ledger exists (M9)
        return 0
    return await rider_cash_held(session, rider_id)


async def cod_allowed(session: AsyncSession, rider_id: uuid.UUID, cod_amount: int) -> bool:
    """Riders over their cash limit get no new COD jobs until they remit (SDD §4.5)."""
    if cod_amount <= 0:
        return True
    profile = await ensure_profile(session, rider_id)
    return await cash_held(session, rider_id) + cod_amount <= profile.cash_limit


# ------------------------------------------------------------------ creation and dispatch


async def on_order_ready(session: AsyncSession, event: DomainEvent) -> None:
    """READY_FOR_PICKUP creates the delivery with locations, fee, earning, COD amount and codes."""
    order = await orders.get_order(session, uuid.UUID(event.payload["order_id"]))
    if await repository.by_order(session, order.id) is not None:
        return
    store = await stores.get_data(session, order.store_id)
    snap = order.address_snapshot
    d = Delivery(
        id=uuid.uuid4(),
        order_id=order.id,
        pickup_location=point_wkt(store.lat, store.lng),
        dropoff_location=point_wkt(float(snap["lat"]), float(snap["lng"])),
        distance_km=Decimal(order.distance_m or 0) / 1000,
        fee=order.delivery_fee,
        rider_earning=await pricing.rider_earning_for(session, order.delivery_fee, order.created_at),
        cod_amount=order.total if order.payment_method == "cod" else 0,
        created_at=clock.now(),
    )
    d.pickup_code_hash = codes.issue(d.id, "pickup")
    d.dropoff_code_hash = codes.issue(d.id, "dropoff")
    d.return_code_hash = codes.issue(d.id, "return")
    session.add(d)
    await _move(session, d, "UNASSIGNED", actor=None, reason="ready for pickup")
    await bus.publish(session, "delivery.created", {"delivery_id": str(d.id), "order_id": str(order.id)})


async def dispatch_after_commit(event: DomainEvent) -> None:
    async with sessionmaker()() as session:
        d = await repository.get(session, uuid.UUID(event.payload["delivery_id"]), lock=True)
        if d is not None:
            await dispatch(session, d)
            await commit(session)


async def dispatch(session: AsyncSession, d: Delivery) -> DeliveryOffer | None:
    """Offer to the nearest online idle rider within range; one offer at a time (SDD UC-03)."""
    if d.status != "UNASSIGNED":
        return None
    cfg = await get_configs(session, DISPATCH_KEYS)
    previous = list(await repository.offers(session, d.id))
    now = clock.now()
    if (
        len(previous) >= int(cfg["dispatch.max_riders"])
        or d.created_at + timedelta(minutes=int(cfg["dispatch.max_minutes"])) <= now
    ):
        return None  # shown in the ops exceptions queue (M10)
    lat, lng = point_latlng(d.pickup_location) or (0.0, 0.0)
    candidates = await repository.nearby_online_riders(
        session,
        lat,
        lng,
        int(cfg["rider.offer_radius_km"]) * 1000,
        now - timedelta(minutes=int(cfg["rider.location_fresh_minutes"])),
        [o.rider_id for o in previous],
    )
    for rider_id, distance in candidates:
        try:
            rider = await identity.load_current_user(session, rider_id)
        except Unauthorized:
            continue
        if not rider.has("rider") or not await cod_allowed(session, rider_id, d.cod_amount):
            continue
        offer = DeliveryOffer(
            id=uuid.uuid4(),
            delivery_id=d.id,
            rider_id=rider_id,
            offered_at=now,
            expires_at=now + timedelta(seconds=int(cfg["timers.rider_offer_seconds"])),
        )
        await repository.add(session, offer)
        await _move(session, d, "OFFERED", actor=None, reason=f"offered ({distance / 1000:.1f} km away)")
        await bus.publish(
            session,
            "delivery.offered",
            {
                "delivery_id": str(d.id),
                "order_id": str(d.order_id),
                "rider_id": str(rider_id),
                "offer_id": str(offer.id),
                "expires_at": offer.expires_at.isoformat(),
                "earning": d.rider_earning,
                "cod_amount": d.cod_amount,
            },
        )
        return offer
    return None


async def push_offer(event: DomainEvent) -> None:
    """After commit: send the offer to the rider's WebSocket (Redis fan-out across API instances)."""
    await get_redis().publish(
        f"rider:{event.payload['rider_id']}", json.dumps({"type": "offer", **event.payload})
    )


async def expire_offers(session: AsyncSession) -> int:
    """Every few seconds: offers past 45 s go to the next rider; idle deliveries are retried."""
    count = 0
    for offer in await repository.expired_offers(session, clock.now()):
        offer.response = "expired"
        d = await repository.get(session, offer.delivery_id, lock=True)
        if d is not None and d.status == "OFFERED":
            await _move(session, d, "UNASSIGNED", actor=None, reason="offer timed out")
            await dispatch(session, d)
        count += 1
    await commit(session)
    await dispatch_waiting(session)
    return count


async def dispatch_waiting(session: AsyncSession) -> int:
    sent = 0
    for d in await repository.with_status(session, ["UNASSIGNED"]):
        if await repository.open_offer(session, d.id) is None and await dispatch(session, d):
            sent += 1
    await commit(session)
    return sent


# ------------------------------------------------------------------ rider actions


async def _rider_delivery(session: AsyncSession, user: CurrentUser, delivery_id: uuid.UUID) -> Delivery:
    d = await repository.get(session, delivery_id, lock=True)
    if d is None:
        raise NotFound("Delivery")
    if d.rider_id != user.id:
        raise Forbidden("This delivery belongs to another rider")
    return d


async def accept_offer(session: AsyncSession, user: CurrentUser, delivery_id: uuid.UUID) -> Delivery:
    d = await repository.get(session, delivery_id, lock=True)
    if d is None:
        raise NotFound("Delivery")
    offer = await repository.open_offer(session, d.id)
    if offer is None or offer.rider_id != user.id or d.status != "OFFERED":
        raise DomainError(
            "INVALID_TRANSITION", "This offer is no longer available", {"from": d.status, "to": "ACCEPTED"}
        )
    if offer.expires_at <= clock.now():
        raise DomainError(
            "INVALID_TRANSITION", "This offer has expired", {"from": d.status, "to": "ACCEPTED"}
        )
    if await repository.active_for_rider(session, user.id) is not None:
        raise DomainError("RIDER_BUSY", "Finish your current delivery first")
    if not await cod_allowed(session, user.id, d.cod_amount):
        raise DomainError("CASH_LIMIT_REACHED", "You hold too much cash. Remit cash before taking COD jobs.")
    offer.response = "accepted"
    d.rider_id = user.id
    d.assigned_at = clock.now()
    await _move(session, d, "ACCEPTED", actor=user.id)
    await commit(session)
    return d


async def decline_offer(session: AsyncSession, user: CurrentUser, delivery_id: uuid.UUID) -> None:
    d = await repository.get(session, delivery_id, lock=True)
    offer = await repository.open_offer(session, delivery_id) if d else None
    if d is None or offer is None or offer.rider_id != user.id:
        raise NotFound("Offer")
    offer.response = "declined"
    await _move(session, d, "UNASSIGNED", actor=user.id, reason="rider declined")
    await dispatch(session, d)
    await commit(session)


async def arrive(session: AsyncSession, user: CurrentUser, delivery_id: uuid.UUID, stage: str) -> Delivery:
    d = await _rider_delivery(session, user, delivery_id)
    if stage == "pickup":
        await _move(session, d, "AT_PICKUP", actor=user.id)
    elif stage == "dropoff":
        if d.status == "PICKED_UP":
            await _move(session, d, "EN_ROUTE", actor=user.id)
        await _move(session, d, "AT_DROPOFF", actor=user.id)
        d.arrived_dropoff_at = clock.now()
    else:
        raise validation_error("Stage is pickup or dropoff", stage="pickup or dropoff")
    await commit(session)
    return d


async def pickup(session: AsyncSession, user: CurrentUser, delivery_id: uuid.UUID, code: str) -> Delivery:
    """Seller's pickup code → PICKED_UP → EN_ROUTE; order IN_TRANSIT and reservation becomes a sale."""
    d = await _rider_delivery(session, user, delivery_id)
    machine.check(d.status, "PICKED_UP")
    await codes.verify(d.id, "pickup", d.pickup_code_hash, code)
    await _move(session, d, "PICKED_UP", actor=user.id, reason="pickup code confirmed")
    d.picked_up_at = clock.now()
    await orders.system_transition(
        session, d.order_id, "IN_TRANSIT", actor=user.id, reason="picked up by rider"
    )
    await _move(session, d, "EN_ROUTE", actor=user.id)
    await commit(session)
    return d


async def complete(
    session: AsyncSession,
    user: CurrentUser,
    delivery_id: uuid.UUID,
    code: str,
    returned: dict[uuid.UUID, tuple[int, str | None]],
) -> Delivery:
    """Drop-off code plus item outcomes: the customer pays only for what they keep (ORD-05)."""
    d = await _rider_delivery(session, user, delivery_id)
    if d.status != "AT_DROPOFF":
        raise DomainError(
            "INVALID_TRANSITION", "Tap Arrived at the customer first", {"from": d.status, "to": "DELIVERED"}
        )
    await codes.verify(d.id, "dropoff", d.dropoff_code_hash, code)
    order = await orders.get_order(session, d.order_id, lock=True)
    if not order.try_at_door and any(q for q, _r in returned.values()):
        raise validation_error("This order wasn’t try-at-door; all items are delivered", items="no returns")
    await orders.record_item_outcomes(session, order, returned)
    settlement = await pricing.settle_order(
        session,
        lines=[
            (i.unit_price, i.quantity, i.quantity - i.returned_quantity, i.category_id) for i in order.items
        ],
        delivery_fee=order.delivery_fee,
        small_order_fee=order.small_order_fee,
        discount=order.discount_total,
        discount_funded_by=order.discount_funded_by or "platform",
        ordered_at=order.created_at,
    )
    order.commission_amount = settlement.commission
    kept_any = settlement.kept_subtotal > 0
    returned_any = settlement.returned_value > 0
    d.delivered_at = clock.now()
    if order.payment_method == "cod":
        d.cash_collected = settlement.customer_total
        order.payment_status = "collected" if settlement.customer_total else "not_charged"
    else:
        d.cash_collected = 0
        paid = await payments.paid_amount(session, order.id)
        refund = paid - settlement.customer_total
        if refund > 0:
            await payments.record_refund(session, order.id, refund, "items returned at the door", None)
            order.payment_status = "refunded" if not kept_any else "partially_refunded"
    if not kept_any:
        await _move(session, d, "RETURNING", actor=user.id, reason="all items returned at the door")
        order_status = "RETURNED"
    elif returned_any:
        await _move(session, d, "PARTIALLY_DELIVERED", actor=user.id)
        order_status = "PARTIALLY_DELIVERED"
    else:
        await _move(session, d, "DELIVERED", actor=user.id)
        order_status = "DELIVERED"
    await orders.system_transition(session, order.id, order_status, actor=user.id)
    await bus.publish(
        session,
        "delivery.completed",
        {
            "delivery_id": str(d.id),
            "order_id": str(order.id),
            "rider_id": str(user.id),
            "store_id": str(order.store_id),
            "customer_id": str(order.customer_id),
            "payment_method": order.payment_method,
            "cash_collected": d.cash_collected,
            "rider_earning": d.rider_earning,
            "settlement": asdict(settlement),
            "order_status": order_status,
        },
    )
    await commit(session)
    return d


async def fail(
    session: AsyncSession, user: CurrentUser, delivery_id: uuid.UUID, reason: str, note: str | None
) -> Delivery:
    """Customer unreachable, refused or unsafe: delivery FAILED, order DELIVERY_FAILED; ops decide (UC-07)."""
    if reason not in FAIL_REASONS:
        raise validation_error("Choose a reason", reason="unreachable, refused, unsafe or other")
    d = await _rider_delivery(session, user, delivery_id)
    if d.status not in ("PICKED_UP", "EN_ROUTE", "AT_DROPOFF"):
        raise DomainError(
            "INVALID_TRANSITION", "Only a delivery on its way can fail", {"from": d.status, "to": "FAILED"}
        )
    d.failure_reason = reason if not note else f"{reason}: {note[:200]}"
    await _move(session, d, "FAILED", actor=user.id, reason=d.failure_reason)
    await orders.system_transition(session, d.order_id, "DELIVERY_FAILED", actor=user.id, reason=reason)
    await commit(session)
    return d


async def return_items(
    session: AsyncSession, user: CurrentUser, delivery_id: uuid.UUID, code: str
) -> Delivery:
    """Store confirms receipt with the return code; returned items go back into stock."""
    d = await _rider_delivery(session, user, delivery_id)
    if d.status not in ("PARTIALLY_DELIVERED", "RETURNING"):
        raise DomainError(
            "INVALID_TRANSITION",
            "Nothing to return on this delivery",
            {"from": d.status, "to": "RETURNED_TO_SELLER"},
        )
    await codes.verify(d.id, "return", d.return_code_hash, code)
    if d.status == "PARTIALLY_DELIVERED":
        await _move(session, d, "RETURNING", actor=user.id)
    await _move(session, d, "RETURNED_TO_SELLER", actor=user.id, reason="return code confirmed")
    order = await orders.get_order(session, d.order_id, lock=True)
    await orders.restock_returned(session, order)
    await bus.publish(
        session,
        "delivery.returned",
        {"delivery_id": str(d.id), "order_id": str(order.id), "store_id": str(order.store_id)},
    )
    await commit(session)
    return d


# ------------------------------------------------------------------ operations (ADM-03)


async def assign(
    session: AsyncSession, delivery_id: uuid.UUID, rider_id: uuid.UUID, actor: uuid.UUID
) -> Delivery:
    """Manual assignment or reassignment before pickup. Audited."""
    d = await repository.get(session, delivery_id, lock=True)
    if d is None:
        raise NotFound("Delivery")
    rider = await identity.load_current_user(session, rider_id)
    if not rider.has("rider"):
        raise validation_error("That user is not an approved rider", rider_id="not a rider")
    current = await repository.active_for_rider(session, rider_id)
    if current is not None and current.id != d.id:
        raise DomainError("RIDER_BUSY", "That rider already has an active delivery")
    before = {"status": d.status, "rider_id": str(d.rider_id) if d.rider_id else None}
    offer = await repository.open_offer(session, d.id)
    if offer is not None:
        offer.response = "withdrawn"
    if d.status in ("ACCEPTED", "AT_PICKUP"):
        await _move(session, d, "UNASSIGNED", actor=actor, reason="reassigned by operations")
    elif d.status == "OFFERED":
        await _move(session, d, "UNASSIGNED", actor=actor, reason="offer withdrawn by operations")
    await ensure_profile(session, rider_id)
    d.rider_id = rider_id
    d.assigned_at = clock.now()
    await _move(session, d, "ACCEPTED", actor=actor, reason="assigned by operations")
    await record_audit(
        session,
        actor,
        "delivery.assign",
        "delivery",
        d.id,
        before,
        {"status": d.status, "rider_id": str(rider_id)},
    )
    await commit(session)
    return d


async def ops_reattempt(
    session: AsyncSession, delivery_id: uuid.UUID, actor: uuid.UUID, reason: str
) -> Delivery:
    d = await repository.get(session, delivery_id, lock=True)
    if d is None:
        raise NotFound("Delivery")
    await _move(session, d, "EN_ROUTE", actor=actor, reason=reason or "reattempt")
    await orders.system_transition(
        session, d.order_id, "IN_TRANSIT", actor=actor, reason="delivery reattempt"
    )
    await record_audit(
        session,
        actor,
        "delivery.reattempt",
        "delivery",
        d.id,
        {"status": "FAILED"},
        {"status": "EN_ROUTE", "reason": reason},
    )
    await commit(session)
    return d


async def ops_return(
    session: AsyncSession, delivery_id: uuid.UUID, actor: uuid.UUID, reason: str
) -> Delivery:
    """After a failed delivery, send everything back to the store; nothing is charged."""
    d = await repository.get(session, delivery_id, lock=True)
    if d is None:
        raise NotFound("Delivery")
    await _move(session, d, "RETURNING", actor=actor, reason=reason or "return to store")
    order = await orders.get_order(session, d.order_id, lock=True)
    await orders.record_item_outcomes(
        session, order, {i.id: (i.quantity, "delivery failed") for i in order.items}
    )
    await orders.system_transition(session, order.id, "RETURNED", actor=actor, reason="delivery failed")
    order.payment_status = "not_charged" if order.payment_method == "cod" else order.payment_status
    if order.payment_method != "cod":
        paid = await payments.paid_amount(session, order.id)
        if paid:
            await payments.record_refund(session, order.id, paid, "delivery failed", actor)
            order.payment_status = "refunded"
    await record_audit(
        session,
        actor,
        "delivery.return",
        "delivery",
        d.id,
        {"status": "FAILED"},
        {"status": "RETURNING", "reason": reason},
    )
    await bus.publish(
        session,
        "delivery.completed",
        {
            "delivery_id": str(d.id),
            "order_id": str(order.id),
            "rider_id": str(d.rider_id) if d.rider_id else None,
            "store_id": str(order.store_id),
            "customer_id": str(order.customer_id),
            "payment_method": order.payment_method,
            "cash_collected": 0,
            "rider_earning": d.rider_earning,
            "settlement": None,
            "order_status": "RETURNED",
        },
    )
    await commit(session)
    return d


async def reissue_code(
    session: AsyncSession, delivery_id: uuid.UUID, kind: str, actor: uuid.UUID
) -> Delivery:
    """New code after identity is verified by phone; unlocks attempts. Audited (ADR-012)."""
    if kind not in codes.KINDS:
        raise validation_error("Unknown code", kind="pickup, dropoff or return")
    d = await repository.get(session, delivery_id, lock=True)
    if d is None:
        raise NotFound("Delivery")
    setattr(d, f"{kind}_code_hash", codes.issue(d.id, kind))
    await codes.unlock(d.id, kind)
    await record_audit(session, actor, "delivery.reissue_code", "delivery", d.id, None, {"kind": kind})
    await bus.publish(
        session,
        "delivery.code_reissued",
        {"delivery_id": str(d.id), "order_id": str(d.order_id), "kind": kind},
    )
    await commit(session)
    return d


async def cancel_for_order(session: AsyncSession, event: DomainEvent) -> None:
    """An order cancelled by operations before pickup cancels its delivery."""
    d = await repository.by_order(session, uuid.UUID(event.payload["order_id"]))
    if d is not None and machine.can(d.status, "CANCELLED"):
        offer = await repository.open_offer(session, d.id)
        if offer is not None:
            offer.response = "withdrawn"
        await _move(session, d, "CANCELLED", actor=None, reason=event.payload.get("reason"))


# ------------------------------------------------------------------ queries


async def get_delivery(session: AsyncSession, delivery_id: uuid.UUID) -> Delivery:
    d = await repository.get(session, delivery_id)
    if d is None:
        raise NotFound("Delivery")
    return d


async def by_order(session: AsyncSession, order_id: uuid.UUID) -> Delivery | None:
    return await repository.by_order(session, order_id)


async def deliveries_with_status(session: AsyncSession, statuses: list[str]) -> list[Delivery]:
    return list(await repository.with_status(session, statuses))


async def offers_for(session: AsyncSession, delivery_id: uuid.UUID) -> list[DeliveryOffer]:
    return list(await repository.offers(session, delivery_id))


async def rider_profiles(session: AsyncSession, user_ids: list[uuid.UUID]) -> list[RiderProfile]:
    return list(await repository.profiles(session, user_ids))


async def online_riders(session: AsyncSession) -> list[RiderProfile]:
    return list(await repository.online_riders(session))


async def set_rider_verified(session: AsyncSession, rider_id: uuid.UUID, verified: bool) -> None:
    profile = await ensure_profile(session, rider_id)
    profile.id_verified = verified
    profile.kyc_status = "verified" if verified else profile.kyc_status


async def locked_codes(session: AsyncSession, deliveries: list[Delivery]) -> list[tuple[Delivery, str]]:
    out = []
    for d in deliveries:
        for kind in codes.KINDS:
            if await codes.is_locked(d.id, kind):
                out.append((d, kind))
    return out


def since(minutes: int) -> datetime:
    return clock.now() - timedelta(minutes=minutes)


async def dropoff_code_for(session: AsyncSession, order_id: uuid.UUID) -> str | None:
    """For the customer's 'on the way' SMS only (the customer gives this code)."""
    d = await repository.by_order(session, order_id)
    return codes.reveal(d.id, "dropoff", d.dropoff_code_hash) if d else None
