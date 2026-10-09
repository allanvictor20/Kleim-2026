import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.addresses.models import Address


async def list_for_user(session: AsyncSession, user_id: uuid.UUID) -> Sequence[Address]:
    return (
        await session.scalars(select(Address).where(Address.user_id == user_id).order_by(Address.created_at))
    ).all()


async def get(session: AsyncSession, address_id: uuid.UUID) -> Address | None:
    return await session.get(Address, address_id)


async def count_for_user(session: AsyncSession, user_id: uuid.UUID) -> int:
    return int(await session.scalar(select(func.count()).where(Address.user_id == user_id)) or 0)


async def add(session: AsyncSession, address: Address) -> Address:
    session.add(address)
    await session.flush()
    await session.refresh(address)
    return address


async def delete(session: AsyncSession, address: Address) -> None:
    await session.delete(address)
    await session.flush()
