import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.schemas import RequestModel
from app.identity.deps import get_current_user
from app.identity.service import CurrentUser
from app.notifications import service

router = APIRouter(tags=["Notifications"])


class NotificationOut(BaseModel):
    id: uuid.UUID
    type: str
    title: str | None
    body: str
    data: dict[str, Any] | None
    read_at: datetime | None
    created_at: datetime


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    next_cursor: str | None = None
    unread: int = 0


class PushTokenInput(RequestModel):
    token: str = Field(min_length=10, max_length=4096)
    platform: Literal["web", "android", "ios"] = "web"


class NotificationSettings(RequestModel):
    mute_push: bool


@router.get("/notifications", response_model=NotificationPage, summary="In-app notifications, newest first")
async def list_notifications(
    cursor: str | None = None,
    user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> NotificationPage:
    rows, next_cursor, unread = await service.inbox(session, user.id, cursor)
    return NotificationPage(
        items=[NotificationOut.model_validate(n, from_attributes=True) for n in rows],
        next_cursor=next_cursor,
        unread=unread,
    )


@router.post("/notifications/{notification_id}/read", status_code=204, summary="Mark one notification read")
async def mark_read(
    notification_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    await service.mark_read(session, user.id, notification_id)
    return Response(status_code=204)


@router.post("/notifications/read-all", status_code=204, summary="Mark all notifications read")
async def mark_all_read(
    user: CurrentUser = Depends(get_current_user), session: AsyncSession = Depends(get_session)
) -> Response:
    await service.mark_read(session, user.id, None)
    return Response(status_code=204)


@router.post("/me/push-tokens", status_code=204, tags=["Me"], summary="Register this device for push")
async def push_token(
    body: PushTokenInput,
    user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    await service.register_push_token(session, user.id, body.token, body.platform)
    return Response(status_code=204)


@router.get(
    "/me/notification-settings",
    response_model=NotificationSettings,
    tags=["Me"],
    summary="Push preferences (order-critical messages cannot be muted)",
)
async def get_settings(
    user: CurrentUser = Depends(get_current_user), session: AsyncSession = Depends(get_session)
) -> NotificationSettings:
    setting = await service.settings_for(session, user.id)
    await session.commit()
    return NotificationSettings(mute_push=setting.mute_push)


@router.put(
    "/me/notification-settings",
    response_model=NotificationSettings,
    tags=["Me"],
    summary="Mute or unmute non-critical push",
)
async def put_settings(
    body: NotificationSettings,
    user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> NotificationSettings:
    setting = await service.update_settings(session, user.id, body.mute_push)
    return NotificationSettings(mute_push=setting.mute_push)
