import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.identity.models import User, UserRole


async def get_user(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await session.get(User, user_id)


async def get_user_by_phone(session: AsyncSession, phone: str) -> User | None:
    return await session.scalar(select(User).where(User.phone == phone))


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    return await session.scalar(select(User).where(func.lower(User.email) == email.lower()))


async def phone_taken(session: AsyncSession, phone: str, exclude: uuid.UUID | None = None) -> bool:
    stmt = select(User.id).where(User.phone == phone)
    if exclude is not None:
        stmt = stmt.where(User.id != exclude)
    return await session.scalar(stmt) is not None


async def get_users(session: AsyncSession, ids: Sequence[uuid.UUID]) -> Sequence[User]:
    if not ids:
        return []
    return (await session.scalars(select(User).where(User.id.in_(ids)))).all()


async def email_taken(session: AsyncSession, email: str, exclude: uuid.UUID) -> bool:
    found = await session.scalar(
        select(User.id).where(func.lower(User.email) == email.lower(), User.id != exclude)
    )
    return found is not None


async def add_user(session: AsyncSession, user: User) -> User:
    session.add(user)
    await session.flush()
    return user


async def get_role(session: AsyncSession, user_id: uuid.UUID, role: str) -> UserRole | None:
    return await session.get(UserRole, (user_id, role))


async def users_with_role(
    session: AsyncSession, role: str, status: str | None = None, limit: int = 200
) -> Sequence[tuple[User, UserRole]]:
    stmt = (
        select(User, UserRole)
        .join(UserRole, UserRole.user_id == User.id)
        .where(UserRole.role == role)
        .order_by(UserRole.created_at)
        .limit(limit)
    )
    if status:
        stmt = stmt.where(UserRole.status == status)
    return [(u, r) for u, r in (await session.execute(stmt)).all()]
