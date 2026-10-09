"""Notifications: route domain events to in-app, SMS and push per the SDD §18 matrix (NOT-01, SEL-07).

Routing runs after commit and sending runs in the worker with retries, so a failed SMS never blocks or
undoes an order transition (NFR-02).
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock, jobs
from app.core.config_store import get_config
from app.core.db import commit, sessionmaker
from app.core.errors import NotFound
from app.core.events import DomainEvent, bus
from app.core.pagination import PAGE_SIZE, next_offset_cursor, offset_from
from app.identity import service as identity
from app.integrations.push import get_push
from app.integrations.sms import get_sms
from app.notifications.models import Notification, NotificationSetting, PushToken
from app.notifications.routing import MATRIX, Message, render

log = logging.getLogger("kleim.notifications")
MAX_ATTEMPTS = 5

EVENT_ALIASES = {"user.role_approved": "role.approved"}


async def _context(session: AsyncSession, event_name: str, payload: dict[str, Any]) -> dict[str, Any]:
    from app.delivery import service as delivery
    from app.orders import service as orders
    from app.payments import service as payments
    from app.stores import service as stores

    ctx: dict[str, Any] = dict(payload)
    order_id = payload.get("order_id")
    if order_id:
        order = await orders.get_order(session, uuid.UUID(order_id))
        store = await stores.get_data(session, order.store_id)
        d = await delivery.by_order(session, order.id)
        ctx.update(
            code=order.code,
            store_name=store.name,
            customer_id=str(order.customer_id),
            seller_id=str(store.owner_user_id),
            rider_id=payload.get("rider_id") or (str(d.rider_id) if d and d.rider_id else None),
            promised_by=order.promised_by.isoformat() if order.promised_by else None,
            items=", ".join(
                f"{i.quantity}x {i.product_name_snapshot} {i.size_snapshot}" for i in order.items
            )[:120],
            window=await get_config(session, "timers.seller_response_minutes"),
            earning=d.rider_earning if d else 0,
        )
        if event_name == "order.in_transit":
            ctx["dropoff_code"] = await delivery.dropoff_code_for(session, order.id)
        if event_name in ("order.delivered", "order.partially_delivered", "order.returned"):
            if order.payment_method == "cod":
                ctx["amount_paid"] = d.cash_collected if d and d.cash_collected else 0
            else:
                refunds = sum(r.amount for r in await payments.refunds_for_order(session, order.id))
                ctx["amount_paid"] = await payments.paid_amount(session, order.id) - refunds
    if payload.get("store_id") and not ctx.get("seller_id"):
        store = await stores.get_data(session, uuid.UUID(payload["store_id"]))
        ctx.update(seller_id=str(store.owner_user_id), store_name=store.name)
    return ctx


def _recipient(audience: str, ctx: dict[str, Any]) -> uuid.UUID | None:
    key = {"customer": "customer_id", "seller": "seller_id", "rider": "rider_id", "self": "user_id"}[audience]
    value = ctx.get(key) or (ctx.get("beneficiary_id") if audience in ("seller", "rider") else None)
    return uuid.UUID(str(value)) if value else None


async def _muted(session: AsyncSession, user_id: uuid.UUID) -> bool:
    setting = await session.get(NotificationSetting, user_id)
    return bool(setting and setting.mute_push)


async def _has_push(session: AsyncSession, user_id: uuid.UUID) -> bool:
    return bool(await session.scalar(select(func.count()).where(PushToken.user_id == user_id)))


async def route(session: AsyncSession, event_name: str, payload: dict[str, Any]) -> list[Notification]:
    """Create one notification per recipient and channel; SMS and push are queued for the worker."""
    name = EVENT_ALIASES.get(event_name, event_name)
    routes = MATRIX.get(name)
    if not routes:
        return []
    if name == "payout.paid":
        routes = tuple(r for r in routes if r.audience == payload.get("beneficiary_type"))
    ctx = await _context(session, name, payload)
    created: list[Notification] = []
    for r in routes:
        user_id = _recipient(r.audience, ctx)
        if user_id is None:
            continue
        msg: Message = render(name, r.audience, ctx)
        for channel in r.channels:
            status = "sent" if channel == "in_app" else "queued"
            if channel == "push" and (
                (not r.critical and await _muted(session, user_id)) or not await _has_push(session, user_id)
            ):
                status = "skipped"
            if channel == "sms" and not msg.sms:
                continue
            n = Notification(
                id=uuid.uuid4(),
                user_id=user_id,
                channel=channel,
                type=name,
                title=msg.title,
                body=msg.sms if channel == "sms" and msg.sms else msg.body,
                data=msg.data,
                status=status,
                created_at=clock.now(),
            )
            session.add(n)
            created.append(n)
    await commit(session)
    for n in created:
        if n.status == "queued":
            await jobs.enqueue("send_notification", str(n.id))
    return created


async def on_event(event: DomainEvent) -> None:
    """After-commit entry point: never raises into the caller (NFR-02)."""
    try:
        async with sessionmaker()() as session:
            await route(session, event.name, event.payload)
    except Exception:
        log.exception("Notification routing failed", extra={"data": {"event": event.name}})


async def send(session: AsyncSession, notification_id: uuid.UUID) -> str:
    """Worker job body. Returns the final status; raises to let ARQ retry with backoff."""
    n = await session.get(Notification, notification_id)
    if n is None or n.status != "queued":
        return n.status if n else "missing"
    n.attempts += 1
    try:
        if n.channel == "sms":
            phone = (await identity.phones_for(session, [n.user_id])).get(n.user_id)
            if not phone:
                n.status = "failed"
            else:
                await get_sms().send(phone, n.body)
                n.status = "sent"
        elif n.channel == "push":
            tokens = (
                await session.scalars(select(PushToken.token).where(PushToken.user_id == n.user_id))
            ).all()
            data = {k: str(v) for k, v in (n.data or {}).items() if v is not None}
            sent = [await get_push().send(t, n.title or "Kleim", n.body, data) for t in tokens]
            n.status = "sent" if any(sent) else "failed"
    except Exception:
        n.status = "queued" if n.attempts < MAX_ATTEMPTS else "failed"
        await commit(session)
        if n.status == "queued":
            raise
        return "failed"
    await commit(session)
    return n.status


# ------------------------------------------------------------------ inbox


async def inbox(
    session: AsyncSession, user_id: uuid.UUID, cursor: str | None
) -> tuple[list[Notification], str | None, int]:
    offset = offset_from(cursor)
    rows = list(
        (
            await session.scalars(
                select(Notification)
                .where(Notification.user_id == user_id, Notification.channel == "in_app")
                .order_by(Notification.created_at.desc(), Notification.id)
                .offset(offset)
                .limit(PAGE_SIZE + 1)
            )
        ).all()
    )
    unread = await session.scalar(
        select(func.count()).where(
            Notification.user_id == user_id, Notification.channel == "in_app", Notification.read_at.is_(None)
        )
    )
    return (
        rows[:PAGE_SIZE],
        next_offset_cursor(offset, min(len(rows), PAGE_SIZE), len(rows) > PAGE_SIZE),
        int(unread or 0),
    )


async def mark_read(session: AsyncSession, user_id: uuid.UUID, notification_id: uuid.UUID | None) -> None:
    stmt = update(Notification).where(Notification.user_id == user_id, Notification.read_at.is_(None))
    if notification_id is not None:
        n = await session.get(Notification, notification_id)
        if n is None or n.user_id != user_id:
            raise NotFound("Notification")
        stmt = stmt.where(Notification.id == notification_id)
    await session.execute(stmt.values(read_at=clock.now()))
    await commit(session)


async def register_push_token(session: AsyncSession, user_id: uuid.UUID, token: str, platform: str) -> None:
    existing = await session.scalar(select(PushToken).where(PushToken.token == token))
    if existing is None:
        session.add(PushToken(user_id=user_id, token=token, platform=platform, created_at=clock.now()))
    else:
        existing.user_id = user_id
    await commit(session)


async def settings_for(session: AsyncSession, user_id: uuid.UUID) -> NotificationSetting:
    setting = await session.get(NotificationSetting, user_id)
    if setting is None:
        setting = NotificationSetting(user_id=user_id, mute_push=False)
        session.add(setting)
        await session.flush()
    return setting


async def update_settings(session: AsyncSession, user_id: uuid.UUID, mute_push: bool) -> NotificationSetting:
    setting = await settings_for(session, user_id)
    setting.mute_push = mute_push
    await commit(session)
    return setting


# ------------------------------------------------------------------ jobs


async def seller_reminders(session: AsyncSession) -> int:
    """3 minutes before the seller window closes, remind by SMS (SEL-07)."""
    from app.orders import service as orders

    due = await orders.orders_needing_reminder(session)
    for order in due:
        await bus.publish(
            session, "seller.reminder", {"order_id": str(order.id), "store_id": str(order.store_id)}
        )
    await commit(session)
    return len(due)


def register(bus_: Any) -> None:
    for name in [*MATRIX.keys(), *EVENT_ALIASES.keys()]:
        bus_.after_commit(name, on_event)
