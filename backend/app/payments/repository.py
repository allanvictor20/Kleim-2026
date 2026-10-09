from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.payments.models import Payment, Refund


async def add(session: AsyncSession, obj: object) -> None:
    session.add(obj)
    await session.flush()


async def get(session: AsyncSession, payment_id: uuid.UUID, *, lock: bool = False) -> Payment | None:
    if lock:
        return await session.scalar(select(Payment).where(Payment.id == payment_id).with_for_update())
    return await session.get(Payment, payment_id)


async def by_reference(session: AsyncSession, reference: str) -> Payment | None:
    return await session.scalar(
        select(Payment).where(Payment.provider_reference == reference).with_for_update()
    )


async def by_idempotency_key(session: AsyncSession, key: str) -> Payment | None:
    return await session.scalar(select(Payment).where(Payment.idempotency_key == key))


async def for_order(session: AsyncSession, order_id: uuid.UUID) -> Sequence[Payment]:
    return (
        await session.scalars(select(Payment).where(Payment.order_id == order_id).order_by(Payment.attempt))
    ).all()


async def pending(session: AsyncSession, limit: int = 200) -> Sequence[Payment]:
    return (
        await session.scalars(
            select(Payment).where(Payment.status == "pending").order_by(Payment.created_at).limit(limit)
        )
    ).all()


async def pending_stuck(session: AsyncSession, before: datetime) -> Sequence[Payment]:
    return (
        await session.scalars(
            select(Payment)
            .where(Payment.status == "pending", Payment.created_at < before)
            .order_by(Payment.created_at)
        )
    ).all()


async def refunds_for_order(session: AsyncSession, order_id: uuid.UUID) -> Sequence[Refund]:
    return (await session.scalars(select(Refund).where(Refund.order_id == order_id))).all()


async def get_refund(session: AsyncSession, refund_id: uuid.UUID) -> Refund | None:
    return await session.get(Refund, refund_id)
