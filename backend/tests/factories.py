"""Test data builders. They insert rows directly; production code goes through services."""

from __future__ import annotations

import itertools
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.identity.models import User, UserRole

_phones = itertools.count(1)


def next_phone() -> str:
    return f"+25677{next(_phones):07d}"


async def make_user(
    session: AsyncSession,
    *roles: str | tuple[str, str],
    phone: str | None = None,
) -> User:
    """make_user(session, "customer", ("seller", "pending"))"""
    pairs = [(r, "approved") if isinstance(r, str) else r for r in (roles or ("customer",))]
    user = User(
        phone=phone or next_phone(), status="active", roles=[UserRole(role=r, status=s) for r, s in pairs]
    )
    session.add(user)
    await session.flush()
    await session.commit()
    return user


def auth(user: User | uuid.UUID, roles: list[str] | None = None) -> dict[str, str]:
    uid = user.id if isinstance(user, User) else user
    return {"Authorization": f"Bearer {create_access_token(uid, roles or [])}"}


def address_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "label": "Hostel",
        "location": {"lat": 0.3350, "lng": 32.5680},
        "area": "Wandegeya",
        "landmark": "Blue gate opposite the chapati stand",
        "contact_phone": "+256700000555",
    }
    body.update(overrides)
    return body
