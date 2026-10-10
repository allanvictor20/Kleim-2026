"""Customer profile: name, usual size, style and colour preferences (CUS-01)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import commit
from app.identity import service as identity
from app.profiles import repository
from app.profiles.models import CustomerProfile
from app.profiles.schemas import MeOut, ProfileOut, ProfileUpdate, RoleOut


async def ensure_profile(session: AsyncSession, user_id: uuid.UUID) -> CustomerProfile:
    profile = await repository.get(session, user_id)
    if profile is None:
        profile = await repository.add(
            session, CustomerProfile(user_id=user_id, preferred_styles=[], preferred_colours=[])
        )
    return profile


async def default_address_id(session: AsyncSession, user_id: uuid.UUID) -> uuid.UUID | None:
    profile = await repository.get(session, user_id)
    return profile.default_address_id if profile else None


async def preferences(session: AsyncSession, user_id: uuid.UUID) -> dict[str, Any]:
    """Read-only view used by recommendations (M11)."""
    profile = await repository.get(session, user_id)
    if profile is None:
        return {"usual_size": None, "styles": [], "colours": [], "budget_max": None}
    budget = (profile.size_profile or {}).get("budget_max")
    return {
        "usual_size": profile.usual_size,
        "styles": list(profile.preferred_styles or []),
        "colours": list(profile.preferred_colours or []),
        "budget_max": budget,
    }


async def me(session: AsyncSession, user_id: uuid.UUID) -> MeOut:
    user = await identity.get_user(session, user_id)
    profile = await ensure_profile(session, user_id)
    await commit(session)
    return MeOut(
        id=user.id,
        phone=user.phone,
        email=user.email,
        has_password=bool(user.password_hash),
        created_at=user.created_at,
        roles=[RoleOut(role=r.role, status=r.status) for r in sorted(user.roles, key=lambda r: r.role)],
        profile=ProfileOut(
            display_name=profile.display_name,
            usual_size=profile.usual_size,
            preferred_styles=list(profile.preferred_styles or []),
            preferred_colours=list(profile.preferred_colours or []),
            default_address_id=profile.default_address_id,
            size_profile=profile.size_profile,
        ),
    )


async def update_me(session: AsyncSession, user_id: uuid.UUID, body: ProfileUpdate) -> MeOut:
    from app.addresses.service import get_owned  # validates ownership; NOT_FOUND otherwise

    profile = await ensure_profile(session, user_id)
    data = body.model_dump(exclude_unset=True)
    if "email" in data:
        await identity.update_email(session, user_id, str(body.email) if body.email else None)
    if data.get("phone"):
        await identity.update_phone(session, user_id, data["phone"])
    if data.get("default_address_id"):
        await get_owned(session, user_id, data["default_address_id"])
    for key in ("display_name", "usual_size", "default_address_id"):
        if key in data:
            setattr(profile, key, data[key])
    for key in ("preferred_styles", "preferred_colours"):
        if key in data:
            setattr(profile, key, [v.strip().lower() for v in (data[key] or []) if v.strip()])
    await commit(session)
    return await me(session, user_id)


async def save_style_quiz(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    styles: list[str],
    colours: list[str],
    usual_size: str | None,
    budget_max: int | None,
    occasions: list[str],
) -> MeOut:
    """Cold-start quiz (SDD §16.3): stores answers on the profile."""
    profile = await ensure_profile(session, user_id)
    profile.preferred_styles = styles
    profile.preferred_colours = colours
    if usual_size:
        profile.usual_size = usual_size
    profile.size_profile = {**(profile.size_profile or {}), "budget_max": budget_max, "occasions": occasions}
    await commit(session)
    return await me(session, user_id)


# ------------------------------------------------------------------ event handlers


async def on_user_registered(session: AsyncSession, event: Any) -> None:
    profile = await ensure_profile(session, uuid.UUID(event.payload["user_id"]))
    if event.payload.get("display_name") and not profile.display_name:
        profile.display_name = event.payload["display_name"]


async def on_address_created(session: AsyncSession, event: Any) -> None:
    profile = await ensure_profile(session, uuid.UUID(event.payload["user_id"]))
    if profile.default_address_id is None:
        profile.default_address_id = uuid.UUID(event.payload["address_id"])


async def on_address_deleted(session: AsyncSession, event: Any) -> None:
    profile = await repository.get(session, uuid.UUID(event.payload["user_id"]))
    if profile and str(profile.default_address_id) == event.payload["address_id"]:
        profile.default_address_id = None


async def display_names(session: AsyncSession, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    out: dict[uuid.UUID, str] = {}
    for uid in set(user_ids):
        profile = await repository.get(session, uid)
        if profile and profile.display_name:
            out[uid] = profile.display_name
    return out
