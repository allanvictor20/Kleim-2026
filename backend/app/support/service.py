"""Support tickets with refund decisions, and reviews (CUS-06, CUS-08, ADM-03)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit
from app.core import clock, ratelimit
from app.core.db import commit
from app.core.errors import DomainError, NotFound, validation_error
from app.core.events import bus
from app.identity.service import CurrentUser
from app.orders import service as orders
from app.payments import service as payments
from app.support.models import TICKET_STATUSES, Review, SupportTicket

REVIEWABLE = ("DELIVERED", "PARTIALLY_DELIVERED")


# ------------------------------------------------------------------ tickets


async def open_ticket(
    session: AsyncSession, user: CurrentUser, order_id: uuid.UUID | None, type_: str, description: str | None
) -> SupportTicket:
    if order_id is not None:
        order = await orders.get_order(session, order_id)
        if order.customer_id != user.id and not user.is_staff:
            raise NotFound("Order")
    await ratelimit.hit(f"tickets:{user.id}", 10, 3600)
    ticket = SupportTicket(
        id=uuid.uuid4(),
        order_id=order_id,
        opened_by=user.id,
        type=type_,
        description=description,
        status="open",
        created_at=clock.now(),
    )
    session.add(ticket)
    await session.flush()
    await bus.publish(
        session,
        "ticket.opened",
        {"ticket_id": str(ticket.id), "order_id": str(order_id) if order_id else None, "type": type_},
    )
    await commit(session)
    return ticket


async def my_tickets(session: AsyncSession, user: CurrentUser) -> Sequence[SupportTicket]:
    return (
        await session.scalars(
            select(SupportTicket)
            .where(SupportTicket.opened_by == user.id)
            .order_by(SupportTicket.created_at.desc())
        )
    ).all()


async def list_tickets(session: AsyncSession, status: str | None) -> Sequence[SupportTicket]:
    stmt = select(SupportTicket).order_by(SupportTicket.created_at).limit(300)  # oldest first for the inbox
    if status:
        stmt = stmt.where(SupportTicket.status == status)
    return (await session.scalars(stmt)).all()


async def get_ticket(session: AsyncSession, ticket_id: uuid.UUID) -> SupportTicket:
    ticket = await session.get(SupportTicket, ticket_id)
    if ticket is None:
        raise NotFound("Ticket")
    return ticket


async def update_ticket(
    session: AsyncSession, ticket_id: uuid.UUID, data: dict[str, Any], actor: CurrentUser
) -> SupportTicket:
    """Assign, change status, record the resolution and an optional refund decision (audited)."""
    ticket = await get_ticket(session, ticket_id)
    before = {
        "status": ticket.status,
        "assigned_to": str(ticket.assigned_to) if ticket.assigned_to else None,
        "resolution": ticket.resolution,
    }
    if "status" in data and data["status"] is not None:
        if data["status"] not in TICKET_STATUSES:
            raise validation_error("Unknown status", status="open, in_progress, resolved or closed")
        ticket.status = data["status"]
    if data.get("assign_to_me"):
        ticket.assigned_to = actor.id
        if ticket.status == "open":
            ticket.status = "in_progress"
    if "assigned_to" in data and data["assigned_to"] is not None:
        ticket.assigned_to = data["assigned_to"]
    if data.get("resolution"):
        ticket.resolution = data["resolution"]
    refund_amount = data.get("refund_amount")
    if refund_amount:
        if ticket.order_id is None:
            raise validation_error("A refund needs an order", refund_amount="ticket has no order")
        if ticket.refund_id is not None:
            raise DomainError("CONFLICT", "This ticket already has a refund")
        order = await orders.get_order(session, ticket.order_id)
        if refund_amount > order.total:
            raise validation_error("Refund cannot exceed the order total", refund_amount=f"max {order.total}")
        refund = await payments.record_refund(
            session, order.id, int(refund_amount), f"support ticket: {ticket.type}", actor.id
        )
        ticket.refund_id = refund.id
    if ticket.status == "resolved" and not ticket.resolution:
        raise validation_error("Write the resolution before resolving", resolution="required")
    await record_audit(
        session,
        actor.id,
        "ticket.update",
        "ticket",
        ticket.id,
        before,
        {
            "status": ticket.status,
            "assigned_to": str(ticket.assigned_to) if ticket.assigned_to else None,
            "resolution": ticket.resolution,
            "refund_id": str(ticket.refund_id) if ticket.refund_id else None,
        },
    )
    await commit(session)
    return ticket


async def open_ticket_count(session: AsyncSession) -> int:
    return int(
        await session.scalar(select(func.count()).where(SupportTicket.status.in_(("open", "in_progress"))))
        or 0
    )


# ------------------------------------------------------------------ reviews


async def create_review(
    session: AsyncSession,
    user: CurrentUser,
    order_id: uuid.UUID,
    product_id: uuid.UUID | None,
    rating: int,
    comment: str | None,
) -> Review:
    order = await orders.get_order(session, order_id)
    if order.customer_id != user.id:
        raise NotFound("Order")
    if order.status not in REVIEWABLE:
        raise DomainError(
            "INVALID_TRANSITION",
            "You can review once your order is delivered",
            {"from": order.status, "to": "REVIEWED"},
        )
    if product_id is not None:
        item = next((i for i in order.items if i.product_id == product_id), None)
        if item is None or item.returned_quantity >= item.quantity:  # only items you kept
            raise validation_error("Review items you kept", product_id="not kept in this order")
    existing = await session.scalar(
        select(Review).where(
            Review.order_id == order_id,
            Review.product_id == product_id if product_id else Review.product_id.is_(None),
        )
    )
    if existing is not None:
        raise DomainError("CONFLICT", "You already reviewed this")
    await ratelimit.hit(f"reviews:{user.id}", 20, 86400)
    review = Review(
        id=uuid.uuid4(),
        customer_id=user.id,
        order_id=order_id,
        product_id=product_id,
        store_id=order.store_id,
        rating=rating,
        comment=comment,
        status="visible",
        created_at=clock.now(),
    )
    session.add(review)
    await commit(session)
    return review


async def store_reviews(session: AsyncSession, store_id: uuid.UUID) -> tuple[list[Review], float | None]:
    rows = list(
        (
            await session.scalars(
                select(Review)
                .where(Review.store_id == store_id, Review.status == "visible")
                .order_by(Review.created_at.desc())
                .limit(50)
            )
        ).all()
    )
    avg = await session.scalar(
        select(func.avg(Review.rating)).where(Review.store_id == store_id, Review.status == "visible")
    )
    return rows, round(float(avg), 1) if avg is not None else None


async def moderate_review(
    session: AsyncSession, review_id: uuid.UUID, visible: bool, reason: str, actor: uuid.UUID
) -> Review:
    review = await session.get(Review, review_id)
    if review is None:
        raise NotFound("Review")
    before = {"status": review.status}
    review.status = "visible" if visible else "hidden"
    await record_audit(
        session,
        actor,
        "review.moderate",
        "review",
        review.id,
        before,
        {"status": review.status, "reason": reason},
    )
    await commit(session)
    return review


async def recent_reviews(session: AsyncSession) -> Sequence[Review]:
    return (await session.scalars(select(Review).order_by(Review.created_at.desc()).limit(100))).all()
