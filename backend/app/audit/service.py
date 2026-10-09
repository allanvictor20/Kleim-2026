"""record_audit(): the one way to write audit entries (AUD-01)."""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import repository
from app.audit.models import AuditLog
from app.core.clock import now
from app.core.db import jsonable


async def record_audit(
    session: AsyncSession,
    actor_user_id: uuid.UUID | None,
    action: str,
    target_type: str,
    target_id: uuid.UUID,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor_user_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        before=jsonable(before) if before is not None else None,
        after=jsonable(after) if after is not None else None,
        created_at=now(),
    )
    return await repository.add(session, entry)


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
    return await repository.search(
        session,
        actor_user_id=actor_user_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        before=before,
        limit=limit,
    )


async def dismissed_targets(session: AsyncSession, action: str, since: datetime) -> set[uuid.UUID]:
    return await repository.target_ids_with_action(session, action, since)
