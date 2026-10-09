import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditLog


async def add(session: AsyncSession, entry: AuditLog) -> AuditLog:
    session.add(entry)
    await session.flush()
    return entry


async def search(
    session: AsyncSession,
    *,
    actor_user_id: uuid.UUID | None = None,
    action: str | None = None,
    target_type: str | None = None,
    target_id: uuid.UUID | None = None,
    before: datetime | None = None,
    limit: int = 50,
) -> Sequence[AuditLog]:
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id)
    if actor_user_id:
        stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
    if action:
        stmt = stmt.where(AuditLog.action.like(f"{action}%"))
    if target_type:
        stmt = stmt.where(AuditLog.target_type == target_type)
    if target_id:
        stmt = stmt.where(AuditLog.target_id == target_id)
    if before:
        stmt = stmt.where(AuditLog.created_at < before)
    return (await session.scalars(stmt.limit(limit))).all()


async def target_ids_with_action(session: AsyncSession, action: str, since: datetime) -> set[uuid.UUID]:
    rows = await session.scalars(
        select(AuditLog.target_id).where(AuditLog.action == action, AuditLog.created_at >= since)
    )
    return set(rows.all())
