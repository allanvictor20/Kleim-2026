from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.identity.deps import get_current_user
from app.identity.service import CurrentUser
from app.profiles import service
from app.profiles.schemas import MeOut, ProfileUpdate

router = APIRouter(prefix="/me", tags=["Me"])


@router.get("", response_model=MeOut, summary="Current user, roles and customer profile")
async def get_me(
    user: CurrentUser = Depends(get_current_user), session: AsyncSession = Depends(get_session)
) -> MeOut:
    return await service.me(session, user.id)


@router.patch("", response_model=MeOut, summary="Update profile fields")
async def patch_me(
    body: ProfileUpdate,
    user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MeOut:
    return await service.update_me(session, user.id, body)
