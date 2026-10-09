from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.orders.models import Order, OrderItem, OrderStatusHistory


async def get(session: AsyncSession, order_id: uuid.UUID, *, lock: bool = False) -> Order | None:
    if lock:
        return await session.scalar(select(Order).where(Order.id == order_id).with_for_update())
    return await session.get(Order, order_id)


async def get_many(session: AsyncSession, ids: Sequence[uuid.UUID]) -> Sequence[Order]:
    if not ids:
        return []
    return (await session.scalars(select(Order).where(Order.id.in_(ids)))).all()


async def by_idempotency_key(session: AsyncSession, key: str) -> Order | None:
    return await session.scalar(select(Order).where(Order.idempotency_key == key))


async def code_exists(session: AsyncSession, code: str) -> bool:
    return await session.scalar(select(Order.id).where(Order.code == code)) is not None


async def add(session: AsyncSession, order: Order) -> Order:
    session.add(order)
    await session.flush()
    return order


async def for_customer(
    session: AsyncSession, customer_id: uuid.UUID, offset: int, limit: int
) -> Sequence[Order]:
    return (
        await session.scalars(
            select(Order)
            .where(Order.customer_id == customer_id)
            .order_by(Order.created_at.desc(), Order.id)
            .offset(offset)
            .limit(limit)
        )
    ).all()


async def for_stores(
    session: AsyncSession,
    store_ids: Sequence[uuid.UUID],
    statuses: Sequence[str] | None,
    offset: int,
    limit: int,
) -> Sequence[Order]:
    stmt = select(Order).where(Order.store_id.in_(store_ids))
    if statuses:
        stmt = stmt.where(Order.status.in_(statuses))
    stmt = stmt.order_by(Order.seller_deadline_at.asc().nulls_last(), Order.created_at.desc(), Order.id)
    return (await session.scalars(stmt.offset(offset).limit(limit))).all()


async def due_for_expiry(session: AsyncSession, at: datetime, limit: int = 100) -> Sequence[Order]:
    return (
        await session.scalars(
            select(Order)
            .where(Order.status == "PENDING_SELLER", Order.seller_deadline_at <= at)
            .order_by(Order.seller_deadline_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    ).all()


async def due_for_reminder(session: AsyncSession, at: datetime, limit: int = 100) -> Sequence[Order]:
    return (
        await session.scalars(
            select(Order)
            .where(
                Order.status == "PENDING_SELLER",
                Order.seller_reminded.is_(False),
                Order.seller_deadline_at <= at,
            )
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    ).all()


async def with_status(
    session: AsyncSession,
    statuses: Sequence[str],
    *,
    updated_before: datetime | None = None,
    limit: int = 500,
) -> Sequence[Order]:
    stmt = select(Order).where(Order.status.in_(statuses))
    if updated_before is not None:
        stmt = stmt.where(Order.updated_at < updated_before)
    return (await session.scalars(stmt.order_by(Order.updated_at).limit(limit))).all()


async def history_between(
    session: AsyncSession, store_ids: Sequence[uuid.UUID], since: datetime
) -> Sequence[tuple[uuid.UUID, uuid.UUID, str | None, str, datetime, str | None, datetime]]:
    """(order_id, store_id, from, to, at, reason, order created_at) transitions since a date."""
    rows = await session.execute(
        select(
            OrderStatusHistory.order_id,
            Order.store_id,
            OrderStatusHistory.from_status,
            OrderStatusHistory.to_status,
            OrderStatusHistory.created_at,
            OrderStatusHistory.reason,
            Order.created_at,
        )
        .join(Order, Order.id == OrderStatusHistory.order_id)
        .where(Order.store_id.in_(store_ids), OrderStatusHistory.created_at >= since)
        .order_by(OrderStatusHistory.id)
    )
    return [tuple(r) for r in rows]  # type: ignore[misc]


async def sales_summary(
    session: AsyncSession, store_id: uuid.UUID, since: datetime, counted: Sequence[str]
) -> tuple[int, int]:
    row = (
        await session.execute(
            select(func.coalesce(func.sum(Order.subtotal), 0), func.count(Order.id)).where(
                Order.store_id == store_id, Order.created_at >= since, Order.status.in_(counted)
            )
        )
    ).one()
    return int(row[0]), int(row[1])


async def best_sellers(
    session: AsyncSession, store_id: uuid.UUID, since: datetime, counted: Sequence[str], limit: int = 5
) -> list[dict[str, Any]]:
    units = func.sum(OrderItem.quantity - OrderItem.returned_quantity).label("units")
    rows = await session.execute(
        select(OrderItem.product_id, OrderItem.product_name_snapshot, units)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.store_id == store_id, Order.created_at >= since, Order.status.in_(counted))
        .group_by(OrderItem.product_id, OrderItem.product_name_snapshot)
        .order_by(units.desc())
        .limit(limit)
    )
    return [{"product_id": r[0], "name": r[1], "units": int(r[2] or 0)} for r in rows]


async def status_counts(session: AsyncSession, store_id: uuid.UUID, since: datetime) -> dict[str, int]:
    rows = await session.execute(
        select(OrderStatusHistory.to_status, func.count())
        .join(Order, Order.id == OrderStatusHistory.order_id)
        .where(Order.store_id == store_id, OrderStatusHistory.created_at >= since)
        .group_by(OrderStatusHistory.to_status)
    )
    return {r[0]: int(r[1]) for r in rows}
