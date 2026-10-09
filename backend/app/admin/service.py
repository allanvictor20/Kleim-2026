"""Administration and operations (ADM-01..04, AUD-01): approvals, moderation, exceptions, configuration.

Every action writes an audit entry with before and after values.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import service as audit
from app.catalog import service as catalog
from app.core import clock
from app.core.config_store import CONFIG_SPECS, get_configs, set_config, validate_value
from app.core.db import commit
from app.core.errors import NotFound, validation_error
from app.delivery import service as delivery
from app.identity import service as identity
from app.orders import service as orders
from app.payments import service as payments
from app.payouts import service as payouts
from app.stores import service as stores

STUCK_STATUSES = ["PENDING_SELLER", "AWAITING_PAYMENT", "PREPARING", "READY_FOR_PICKUP", "IN_TRANSIT"]


# ------------------------------------------------------------------ approvals (ADM-01)


async def pending_sellers(session: AsyncSession) -> list[dict[str, Any]]:
    """Seller applicants with their stores and KYC documents, oldest first."""
    out = []
    seen: set[uuid.UUID] = set()
    for user, role in await identity.users_with_role(session, "seller", "pending"):
        seen.add(user.id)
        out.append(
            {
                "user_id": user.id,
                "phone": user.phone,
                "role_status": role.status,
                "applied_at": role.created_at,
                "stores": [stores.seller_out(s) for s in await stores.stores_of_owner(session, user.id)],
            }
        )
    for store in await stores.stores_with_status(
        session, "pending"
    ):  # approved sellers opening another store
        if store.owner_user_id in seen:
            continue
        owner = await identity.get_user(session, store.owner_user_id)
        out.append(
            {
                "user_id": owner.id,
                "phone": owner.phone,
                "role_status": "approved",
                "applied_at": store.created_at,
                "stores": [stores.seller_out(store)],
            }
        )
    return out


async def decide_seller(
    session: AsyncSession, user_id: uuid.UUID, approve: bool, reason: str | None, actor: uuid.UUID
) -> None:
    """Approval activates the role and the seller's stores; suspension pauses both."""
    await identity.set_role_status(session, user_id, "seller", "approved" if approve else "suspended", actor)
    for store in await stores.stores_of_owner(session, user_id):
        if approve and store.status == "pending":
            await stores.set_status(session, store.id, "active", actor, reason)
        elif not approve and store.status != "suspended":
            await stores.set_status(session, store.id, "suspended", actor, reason)
    await commit(session)


async def decide_store(
    session: AsyncSession, store_id: uuid.UUID, status: str, reason: str | None, actor: uuid.UUID
) -> None:
    if status not in ("active", "suspended"):
        raise validation_error("Status is active or suspended", status="active or suspended")
    await stores.set_status(session, store_id, status, actor, reason)
    await commit(session)


async def pending_riders(session: AsyncSession) -> list[dict[str, Any]]:
    applicants = await identity.users_with_role(session, "rider", "pending")
    profiles = {p.user_id: p for p in await delivery.rider_profiles(session, [u.id for u, _r in applicants])}
    out = []
    for user, role in applicants:
        p = profiles.get(user.id)
        out.append(
            {
                "user_id": user.id,
                "phone": user.phone,
                "applied_at": role.created_at,
                "vehicle_type": p.vehicle_type if p else None,
                "plate_number": p.plate_number if p else None,
                "kyc_documents": p.kyc_documents if p else None,
                "kyc_status": p.kyc_status if p else "not_submitted",
            }
        )
    return out


async def decide_rider(
    session: AsyncSession, user_id: uuid.UUID, approve: bool, reason: str | None, actor: uuid.UUID
) -> None:
    await identity.set_role_status(session, user_id, "rider", "approved" if approve else "suspended", actor)
    await delivery.set_rider_verified(session, user_id, approve)
    await commit(session)


async def moderate_product(
    session: AsyncSession, product_id: uuid.UUID, action: str, reason: str, actor: uuid.UUID
) -> Any:
    return await catalog.moderate(session, product_id, action, reason, actor)


async def moderation_queue(session: AsyncSession) -> list[Any]:
    """Newest listings from active stores for review (photo guidelines, SDD §19)."""
    store_ids = [s.id for s in await stores.active_stores(session)]
    products = await catalog.products_for_store_ids(session, store_ids)
    return sorted(products, key=lambda p: p.created_at, reverse=True)[:100]


# ------------------------------------------------------------------ exceptions queue (ADM-02)


def _item(
    kind: str,
    title: str,
    detail: str,
    since: datetime,
    *,
    order_id: uuid.UUID | None = None,
    delivery_id: uuid.UUID | None = None,
    target_id: uuid.UUID,
    actions: list[str],
) -> dict[str, Any]:
    return {
        "type": kind,
        "title": title,
        "detail": detail,
        "since": since,
        "order_id": order_id,
        "delivery_id": delivery_id,
        "target_id": target_id,
        "actions": actions,
    }


async def exceptions(session: AsyncSession) -> list[dict[str, Any]]:
    """Live conditions that need a person, oldest first. Each clears when the condition does."""
    now = clock.now()
    cfg = await get_configs(
        session, ["dispatch.max_riders", "dispatch.max_minutes", "timers.payment_window_minutes"]
    )
    dismissed = await audit.dismissed_targets(session, "exception.dismiss", now - timedelta(days=7))
    items: list[dict[str, Any]] = []

    for o in await orders.orders_with_status(session, ["EXPIRED"], updated_before=None):
        if o.updated_at >= now - timedelta(hours=24) and o.id not in dismissed:
            items.append(
                _item(
                    "order_expired",
                    f"Order #{o.code} expired",
                    "The store didn’t respond in time. Offer the customer a similar item.",
                    o.updated_at,
                    order_id=o.id,
                    target_id=o.id,
                    actions=["dismiss"],
                )
            )

    for o in await orders.orders_with_status(
        session, STUCK_STATUSES, updated_before=now - timedelta(minutes=30)
    ):
        if o.id not in dismissed:
            items.append(
                _item(
                    "order_stuck",
                    f"Order #{o.code} stuck in {o.status}",
                    "No change for 30 minutes.",
                    o.updated_at,
                    order_id=o.id,
                    target_id=o.id,
                    actions=["cancel", "dismiss"],
                )
            )

    for d in await delivery.deliveries_with_status(session, ["UNASSIGNED"]):
        offers = await delivery.offers_for(session, d.id)
        too_many = len(offers) >= int(cfg["dispatch.max_riders"])
        too_long = d.created_at + timedelta(minutes=int(cfg["dispatch.max_minutes"])) <= now
        if (too_many or too_long) and d.id not in dismissed:
            items.append(
                _item(
                    "no_rider",
                    "No rider found",
                    f"{len(offers)} riders offered so far.",
                    d.created_at,
                    order_id=d.order_id,
                    delivery_id=d.id,
                    target_id=d.id,
                    actions=["assign", "dismiss"],
                )
            )

    for d in await delivery.deliveries_with_status(session, ["FAILED"]):
        items.append(
            _item(
                "delivery_failed",
                "Delivery failed",
                d.failure_reason or "No reason given",
                d.updated_at,
                order_id=d.order_id,
                delivery_id=d.id,
                target_id=d.id,
                actions=["reattempt", "return"],
            )
        )

    for p in await payments.stuck_payments(session, int(cfg["timers.payment_window_minutes"]) + 5):
        if p.id not in dismissed:
            items.append(
                _item(
                    "payment_stuck",
                    "Payment stuck",
                    f"{p.method.upper()} attempt {p.attempt} still pending after the window.",
                    p.created_at,
                    order_id=p.order_id,
                    target_id=p.id,
                    actions=["dismiss"],
                )
            )

    for r in await payouts.cash_overdue(session):
        if r["rider_id"] not in dismissed:
            items.append(
                _item(
                    "cod_overdue",
                    "Rider cash overdue",
                    f"Holds UGX {r['cash_held']:,} past the remittance deadline.",
                    now,
                    target_id=r["rider_id"],
                    actions=["dismiss"],
                )
            )

    active = await delivery.deliveries_with_status(
        session,
        ["ACCEPTED", "AT_PICKUP", "PICKED_UP", "EN_ROUTE", "AT_DROPOFF", "RETURNING", "PARTIALLY_DELIVERED"],
    )
    for d, kind in await delivery.locked_codes(session, active):
        items.append(
            _item(
                "code_locked",
                f"{kind.capitalize()} code locked",
                "Too many wrong codes. Verify by phone, then reissue.",
                d.updated_at,
                order_id=d.order_id,
                delivery_id=d.id,
                target_id=d.id,
                actions=[f"reissue_{kind}"],
            )
        )

    since = now - timedelta(hours=24)
    rejections: dict[uuid.UUID, int] = {}
    store_ids = [s.id for s in await stores.active_stores(session)]
    for _oid, store_id, _src, dst, _at, _reason, _created in await orders.store_history(
        session, store_ids, since
    ):
        if dst == "REJECTED":
            rejections[store_id] = rejections.get(store_id, 0) + 1
    names = await stores.get_many(session, list(rejections))
    for store_id, count in rejections.items():
        if count >= 3 and store_id not in dismissed:
            items.append(
                _item(
                    "repeated_rejections",
                    f"{names[store_id].name} rejected {count} orders",
                    "Check stock accuracy with the store.",
                    since,
                    target_id=store_id,
                    actions=["dismiss"],
                )
            )
    return sorted(items, key=lambda i: i["since"])


async def dismiss(
    session: AsyncSession, kind: str, target_id: uuid.UUID, note: str, actor: uuid.UUID
) -> None:
    await audit.record_audit(session, actor, "exception.dismiss", kind, target_id, None, {"note": note})
    await commit(session)


async def live_orders(session: AsyncSession) -> list[Any]:
    return await orders.orders_with_status(
        session, [*STUCK_STATUSES, "ACCEPTED", "CONFIRMED", "DELIVERY_FAILED"]
    )


# ------------------------------------------------------------------ configuration (ADM-04)


async def config_view(session: AsyncSession) -> list[dict[str, Any]]:
    values = await get_configs(session, list(CONFIG_SPECS))
    return [
        {
            "key": key,
            "value": values[key],
            "default": spec.default,
            "kind": spec.kind,
            "group": spec.group,
            "description": spec.description,
            "minimum": spec.minimum,
            "maximum": spec.maximum,
        }
        for key, spec in CONFIG_SPECS.items()
    ]


async def update_config(
    session: AsyncSession, changes: dict[str, Any], effective_from: datetime | None, actor: uuid.UUID
) -> list[dict[str, Any]]:
    """Validated, versioned and audited; applies to orders placed after ``effective_from`` (M10 rule)."""
    when = effective_from or clock.now()
    if when < clock.now() - timedelta(minutes=1):
        raise validation_error("Changes cannot apply to the past", effective_from="must be now or later")
    current = await get_configs(session, list(changes))
    for key, value in changes.items():
        validate_value(key, value)
    for key, value in changes.items():
        await set_config(session, key, value, effective_from=when, updated_by=actor)
        await audit.record_audit(
            session,
            actor,
            "config.update",
            "fee_config",
            uuid.uuid5(uuid.NAMESPACE_URL, key),
            {"key": key, "value": current[key]},
            {"key": key, "value": value, "effective_from": when.isoformat()},
        )
    await commit(session)
    return await config_view(session)


async def get_audit(session: AsyncSession, **filters: Any) -> list[Any]:
    return list(await audit.search(session, **filters))


async def staff_user(session: AsyncSession, user_id: uuid.UUID) -> Any:
    user = await identity.get_user(session, user_id)
    if user is None:
        raise NotFound("User")
    return user
