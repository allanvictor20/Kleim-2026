"""audit_logs is written by record_audit() and cannot be changed afterwards (AUD-01)."""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit, search
from app.core.config_store import get_config, set_config

pytestmark = pytest.mark.db


async def test_record_audit_writes_row(session: AsyncSession) -> None:
    target = uuid.uuid4()
    await record_audit(session, None, "config.update", "fee_config", target, {"v": 1}, {"v": 2})
    await session.commit()
    rows = await search(session, target_id=target)
    assert len(rows) == 1
    assert rows[0].before == {"v": 1} and rows[0].after == {"v": 2}


async def test_audit_rows_are_append_only(session: AsyncSession) -> None:
    await record_audit(session, None, "x", "y", uuid.uuid4())
    await session.commit()
    with pytest.raises(DBAPIError):
        await session.execute(text("UPDATE audit_logs SET action = 'changed'"))
    await session.rollback()


async def test_fee_config_seed_and_override(session: AsyncSession) -> None:
    assert await get_config(session, "delivery.base_fee") == 2500
    await set_config(session, "delivery.base_fee", 3000)
    await session.commit()
    assert await get_config(session, "delivery.base_fee") == 3000
