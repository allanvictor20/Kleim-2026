"""Orders and fulfilment (ORD-01, ORD-03, ORD-04, CUS-07, SEL-04, SEL-05, SEL-06, NFR-03, NFR-11).

Every status change goes through ``_move``: it validates against the §12.1 machine, writes history,
publishes events and applies the stock effect of the transition in the same transaction.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit
from app.cart import service as cart
from app.catalog import service as catalog
from app.core import clock
from app.core.config_store import get_config
from app.core.db import commit
from app.core.errors import DomainError, Forbidden, NotFound, validation_error
from app.core.events import bus
from app.core.pagination import PAGE_SIZE, next_offset_cursor, offset_from
from app.core.state_machine import transition
from app.identity.service import CurrentUser
from app.orders import repository
from app.orders.models import Order, OrderItem, OrderStatusHistory
from app.orders.states import ACTIVE, PRE_PICKUP, RELEASES_RESERVATION, machine
from app.pricing import service as pricing
from app.search.service import record_event
from app.stores import hours
from app.stores import service as stores

__all__ = ["Order", "PlaceOrderInput"]  # Order is part of this module's public interface

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I (Database Design §2.2)
REJECT_REASONS = {"out_of_stock", "store_closing", "other"}


def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))


@dataclass(frozen=True)
class PlaceOrderInput:
    address_id: uuid.UUID
    payment_method: str
    try_at_door: bool
    coupon_code: str | None
    expected_total: int | None
    idempotency_key: str | None


def lines_of(order: Order) -> list[tuple[uuid.UUID, int]]:
    return [(i.variant_id, i.quantity) for i in order.items if i.variant_id is not None]


async def _move(
    session: AsyncSession,
    order: Order,
    to_status: str,
    *,
    actor: uuid.UUID | None,
    reason: str | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    src = order.status

    def history(a: str | None, b: str) -> OrderStatusHistory:
        row = OrderStatusHistory(
            order_id=order.id,
            from_status=a,
            to_status=b,
            actor_user_id=actor,
            reason=reason,
            created_at=clock.now(),
        )
        order.history.append(row)
        return row

    await transition(
        session,
        machine,
        order,
        to_status,
        history=history,
        actor_user_id=actor,
        reason=reason,
        payload={
            "code": order.code,
            "store_id": str(order.store_id),
            "customer_id": str(order.customer_id),
            "payment_method": order.payment_method,
            "total": order.total,
            **(extra or {}),
        },
    )
    order.updated_at = clock.now()
    # Stock effects of the transition (Database Design §5.2).
    if to_status in RELEASES_RESERVATION:
        await catalog.release_lines(session, lines_of(order))
    elif to_status == "IN_TRANSIT" and src == "READY_FOR_PICKUP":
        await catalog.commit_lines(session, lines_of(order))


# ------------------------------------------------------------------ place order


async def place_order(session: AsyncSession, user: CurrentUser, body: PlaceOrderInput) -> Order:
    """One transaction: re-quote, reserve stock, create order and items with snapshots, history, event."""
    if body.idempotency_key:
        existing = await repository.by_idempotency_key(session, body.idempotency_key)
        if existing is not None:
            if existing.customer_id != user.id:
                raise DomainError("IDEMPOTENCY_CONFLICT", "This key was used for another request")
            return existing
    if body.payment_method not in ("cod", "mtn", "airtel"):
        raise validation_error("Choose cash on delivery, MTN MoMo or Airtel Money", payment_method="invalid")
    if body.payment_method != "cod" and not await get_config(session, "payments.mobile_money_enabled"):
        raise DomainError("PAYMENT_FAILED", "Mobile money is paused right now. Choose cash on delivery.")

    now = clock.now()
    quote = await pricing.quote(session, user.id, body.address_id, body.coupon_code, at=now)
    if body.expected_total is not None and body.expected_total != quote.total:
        raise DomainError(
            "PRICE_CHANGED",
            "The total changed. Check the new total before placing your order.",
            {"expected_total": body.expected_total, "total": quote.total},
        )
    await catalog.reserve_lines(session, [(line.variant_id, line.quantity) for line in quote.lines])

    window = int(await get_config(session, "timers.seller_response_minutes", now))
    code = new_code()
    while await repository.code_exists(session, code):
        code = new_code()
    order = Order(
        id=uuid.uuid4(),
        code=code,
        customer_id=user.id,
        store_id=quote.store.id,
        address_snapshot=quote.address.snapshot(),
        subtotal=quote.subtotal,
        delivery_fee=quote.delivery_fee,
        small_order_fee=quote.small_order_fee,
        discount_total=quote.discount,
        discount_funded_by=quote.coupon_funded_by,
        total=quote.total,
        payment_method=body.payment_method,
        payment_status="cod_due" if body.payment_method == "cod" else "not_requested",
        try_at_door=body.try_at_door,
        seller_deadline_at=hours.add_open_minutes(quote.store.opening_hours, now, window),
        idempotency_key=body.idempotency_key,
        promised_by=quote.arrives_by,
        distance_m=quote.distance_m,
        created_at=now,
        items=[
            OrderItem(
                variant_id=line.variant_id,
                product_id=line.product_id,
                category_id=line.category_id,
                product_name_snapshot=line.product_name,
                size_snapshot=line.size,
                colour_snapshot=line.colour,
                image_url_snapshot=line.image_url,
                quantity=line.quantity,
                unit_price=line.unit_price,
                returned_quantity=0,
            )
            for line in quote.lines
        ],
        history=[],
    )
    session.add(order)
    await _move(session, order, "PENDING_SELLER", actor=user.id, reason="placed")
    if quote.coupon_id:
        await pricing.redeem(session, quote.coupon_id, order.id, user.id, quote.discount)
    await cart.mark_ordered(session, user.id)
    for line in quote.lines:
        await record_event(
            session, user.id, "purchase", "product", line.product_id, {"order_id": str(order.id)}
        )
    await bus.publish(
        session,
        "order.placed",
        {
            "order_id": str(order.id),
            "code": order.code,
            "store_id": str(order.store_id),
            "customer_id": str(user.id),
            "total": order.total,
        },
    )
    try:
        await commit(session)
    except IntegrityError as exc:  # same idempotency key raced in another request
        await session.rollback()
        if body.idempotency_key:
            existing = await repository.by_idempotency_key(session, body.idempotency_key)
            if existing is not None:
                return existing
        raise DomainError("IDEMPOTENCY_CONFLICT", "This order is already being placed") from exc
    return order


# ------------------------------------------------------------------ access


async def get_order(session: AsyncSession, order_id: uuid.UUID, *, lock: bool = False) -> Order:
    order = await repository.get(session, order_id, lock=lock)
    if order is None:
        raise NotFound("Order")
    return order


async def visible_order(session: AsyncSession, user: CurrentUser, order_id: uuid.UUID) -> tuple[Order, str]:
    """Return the order and the caller's view: customer, seller or staff. Others get NOT_FOUND."""
    order = await get_order(session, order_id)
    if order.customer_id == user.id:
        return order, "customer"
    if user.has("seller") and order.store_id in await stores.owned_store_ids(session, user.id):
        return order, "seller"
    if user.is_staff:
        return order, "staff"
    raise NotFound("Order")


async def _seller_order(session: AsyncSession, user: CurrentUser, order_id: uuid.UUID) -> Order:
    order = await get_order(session, order_id, lock=True)
    if order.store_id not in await stores.owned_store_ids(session, user.id):
        raise Forbidden("This order belongs to another store")
    return order


# ------------------------------------------------------------------ customer actions


async def cancel_by_customer(session: AsyncSession, user: CurrentUser, order_id: uuid.UUID) -> Order:
    order = await get_order(session, order_id, lock=True)
    if order.customer_id != user.id:
        raise NotFound("Order")
    if order.status != "PENDING_SELLER":  # free cancellation only before acceptance (CUS-07)
        raise DomainError(
            "INVALID_TRANSITION",
            "The store has already confirmed this order. Contact support to cancel.",
            {"from": order.status, "to": "CANCELLED_BY_CUSTOMER"},
        )
    await _move(session, order, "CANCELLED_BY_CUSTOMER", actor=user.id, reason="customer cancelled")
    await commit(session)
    return order


# ------------------------------------------------------------------ seller actions


async def _expire_if_late(session: AsyncSession, order: Order) -> bool:
    if (
        order.status == "PENDING_SELLER"
        and order.seller_deadline_at
        and order.seller_deadline_at <= clock.now()
    ):
        await _move(session, order, "EXPIRED", actor=None, reason="no response from store")
        await commit(session)
        return True
    return False


async def accept(session: AsyncSession, user: CurrentUser, order_id: uuid.UUID) -> Order:
    """COD: ACCEPTED → CONFIRMED → PREPARING.

    Mobile money stays ACCEPTED; the payments module then requests the money (PAY-03).
    """
    order = await _seller_order(session, user, order_id)
    if await _expire_if_late(session, order):
        raise DomainError("SELLER_DEADLINE_PASSED", "This order expired before it was accepted")
    await _move(session, order, "ACCEPTED", actor=user.id)
    if order.payment_method == "cod":
        await _move(session, order, "CONFIRMED", actor=None, reason="cash on delivery")
        await _move(session, order, "PREPARING", actor=None)
    await commit(session)
    return order


async def reject(
    session: AsyncSession, user: CurrentUser, order_id: uuid.UUID, reason: str, note: str | None
) -> Order:
    if reason not in REJECT_REASONS:
        raise validation_error("Choose a reason", reason="out_of_stock, store_closing or other")
    order = await _seller_order(session, user, order_id)
    if await _expire_if_late(session, order):
        raise DomainError("SELLER_DEADLINE_PASSED", "This order already expired")
    await _move(
        session,
        order,
        "REJECTED",
        actor=user.id,
        reason=reason if not note else f"{reason}: {note[:200]}",
        extra={"reject_reason": reason},
    )
    await commit(session)
    return order


async def mark_ready(session: AsyncSession, user: CurrentUser, order_id: uuid.UUID) -> Order:
    """PREPARING → READY_FOR_PICKUP; the delivery module creates the delivery in the same transaction."""
    order = await _seller_order(session, user, order_id)
    await _move(session, order, "READY_FOR_PICKUP", actor=user.id)
    await commit(session)
    return order


# ------------------------------------------------------------------ system and ops transitions


async def system_transition(
    session: AsyncSession,
    order_id: uuid.UUID,
    to_status: str,
    *,
    actor: uuid.UUID | None = None,
    reason: str | None = None,
    extra: dict[str, Any] | None = None,
) -> Order:
    """For payments and delivery modules; runs inside the caller's transaction (no commit)."""
    order = await get_order(session, order_id, lock=True)
    await _move(session, order, to_status, actor=actor, reason=reason, extra=extra)
    return order


async def set_payment_status(session: AsyncSession, order_id: uuid.UUID, status: str) -> None:
    order = await get_order(session, order_id)
    order.payment_status = status


async def switch_to_cod(session: AsyncSession, order: Order, actor: uuid.UUID) -> None:
    """Customer chooses cash after a failed prompt; AWAITING_PAYMENT → CONFIRMED → PREPARING."""
    order.payment_method = "cod"
    order.payment_status = "cod_due"
    await _move(session, order, "CONFIRMED", actor=actor, reason="switched to cash on delivery")
    await _move(session, order, "PREPARING", actor=None)


async def ops_cancel(session: AsyncSession, order_id: uuid.UUID, reason: str, actor: uuid.UUID) -> Order:
    """Operations cancel any pre-pickup order with a reason (ADM-03). Audited."""
    if len(reason.strip()) < 3:
        raise validation_error("Give a reason", reason="required")
    order = await get_order(session, order_id, lock=True)
    if order.status not in PRE_PICKUP:
        raise DomainError(
            "INVALID_TRANSITION",
            "Orders can only be cancelled before pickup",
            {"from": order.status, "to": "CANCELLED"},
        )
    before = {"status": order.status}
    await _move(session, order, "CANCELLED", actor=actor, reason=reason, extra={"by": "ops"})
    await record_audit(
        session, actor, "order.cancel", "order", order.id, before, {"status": "CANCELLED", "reason": reason}
    )
    await commit(session)
    return order


async def record_item_outcomes(
    session: AsyncSession, order: Order, returned: dict[uuid.UUID, tuple[int, str | None]]
) -> None:
    """Door outcomes per order item: returned quantity and reason; the rest is kept (ORD-05)."""
    for item in order.items:
        qty, reason = returned.get(item.id, (0, None))
        if not 0 <= qty <= item.quantity:
            raise validation_error("Returned quantity is out of range", items=str(item.id))
        item.returned_quantity = qty
        item.return_reason = reason
        item.outcome = "returned" if qty == item.quantity else "kept"
        if qty:
            await record_event(
                session,
                order.customer_id,
                "returned_at_door",
                "product",
                item.product_id,
                {"order_id": str(order.id), "quantity": qty, "reason": reason},
            )


async def restock_returned(session: AsyncSession, order: Order) -> None:
    """Returned items go back into stock once the store confirms the return code."""
    await catalog.restock_lines(
        session,
        [(i.variant_id, i.returned_quantity) for i in order.items if i.variant_id and i.returned_quantity],
    )


# ------------------------------------------------------------------ jobs


async def expire_unanswered(session: AsyncSession) -> int:
    """Every 30 s: unanswered orders past their window expire and release stock (UC-05)."""
    count = 0
    for order in await repository.due_for_expiry(session, clock.now()):
        await _move(session, order, "EXPIRED", actor=None, reason="no response from store")
        count += 1
    await commit(session)
    return count


async def orders_needing_reminder(session: AsyncSession) -> list[Order]:
    minutes = int(await get_config(session, "timers.seller_reminder_minutes"))
    due = list(await repository.due_for_reminder(session, clock.now() + timedelta(minutes=minutes)))
    for order in due:
        order.seller_reminded = True
    return due


# ------------------------------------------------------------------ queries


async def customer_orders(
    session: AsyncSession, user: CurrentUser, cursor: str | None
) -> tuple[list[Order], str | None]:
    offset = offset_from(cursor)
    rows = list(await repository.for_customer(session, user.id, offset, PAGE_SIZE + 1))
    return rows[:PAGE_SIZE], next_offset_cursor(offset, min(len(rows), PAGE_SIZE), len(rows) > PAGE_SIZE)


SELLER_GROUPS: dict[str, list[str]] = {
    "needs_action": ["PENDING_SELLER"],
    "active": [
        "ACCEPTED",
        "AWAITING_PAYMENT",
        "CONFIRMED",
        "PREPARING",
        "READY_FOR_PICKUP",
        "IN_TRANSIT",
        "DELIVERY_FAILED",
    ],
    "done": [
        "DELIVERED",
        "PARTIALLY_DELIVERED",
        "RETURNED",
        "REJECTED",
        "EXPIRED",
        "CANCELLED_BY_CUSTOMER",
        "PAYMENT_FAILED",
        "CANCELLED",
    ],
}


async def seller_orders(
    session: AsyncSession,
    user: CurrentUser,
    store_id: uuid.UUID | None,
    status: str | None,
    group: str | None,
    cursor: str | None,
) -> tuple[list[Order], str | None]:
    owned = await stores.owned_store_ids(session, user.id)
    if store_id is not None:
        if store_id not in owned:
            raise Forbidden("This is not your store")
        owned = [store_id]
    statuses = [status] if status else SELLER_GROUPS.get(group or "")
    offset = offset_from(cursor)
    rows = list(await repository.for_stores(session, owned, statuses, offset, PAGE_SIZE + 1))
    return rows[:PAGE_SIZE], next_offset_cursor(offset, min(len(rows), PAGE_SIZE), len(rows) > PAGE_SIZE)


COUNTED = [
    "ACCEPTED",
    "AWAITING_PAYMENT",
    "CONFIRMED",
    "PREPARING",
    "READY_FOR_PICKUP",
    "IN_TRANSIT",
    "DELIVERED",
    "PARTIALLY_DELIVERED",
    "DELIVERY_FAILED",
]


def period_start(period: str, at: datetime) -> datetime:
    local = at.astimezone(clock.EAT).replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "week":
        local -= timedelta(days=local.weekday())
    elif period == "month":
        local = local.replace(day=1)
    return local


async def analytics(
    session: AsyncSession, user: CurrentUser, store_id: uuid.UUID | None, period: str
) -> dict[str, Any]:
    """Sales totals, order counts, acceptance rate and best sellers (SEL-06)."""
    owned = await stores.owned_store_ids(session, user.id)
    sid = store_id or (owned[0] if owned else None)
    if sid is None or sid not in owned:
        raise Forbidden("This is not your store")
    since = period_start(period, clock.now())
    sales, count = await repository.sales_summary(session, sid, since, COUNTED)
    counts = await repository.status_counts(session, sid, since)
    answered = counts.get("ACCEPTED", 0) + counts.get("REJECTED", 0) + counts.get("EXPIRED", 0)
    return {
        "period": period,
        "sales_total": sales,
        "orders_count": count,
        "acceptance_rate": round(counts.get("ACCEPTED", 0) / answered, 3) if answered else None,
        "rejected": counts.get("REJECTED", 0),
        "expired": counts.get("EXPIRED", 0),
        "best_sellers": await repository.best_sellers(session, sid, since, COUNTED),
    }


async def store_history(
    session: AsyncSession, store_ids: list[uuid.UUID], since: datetime
) -> list[tuple[uuid.UUID, uuid.UUID, str | None, str, datetime, str | None, datetime]]:
    """Read model for reliability scoring (M11)."""
    return list(await repository.history_between(session, store_ids, since))


async def orders_with_status(
    session: AsyncSession, statuses: list[str], *, updated_before: datetime | None = None
) -> list[Order]:
    return list(await repository.with_status(session, statuses, updated_before=updated_before))


async def get_many(session: AsyncSession, ids: list[uuid.UUID]) -> list[Order]:
    return list(await repository.get_many(session, ids))


def is_active(order: Order) -> bool:
    return order.status in ACTIVE
