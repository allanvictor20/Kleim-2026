import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.profiles.models import CustomerProfile


async def get(session: AsyncSession, user_id: uuid.UUID) -> CustomerProfile | None:
    return await session.get(CustomerProfile, user_id)


async def add(session: AsyncSession, profile: CustomerProfile) -> CustomerProfile:
    session.add(profile)
    await session.flush()
    return profile
