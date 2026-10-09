import uuid

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.identity.deps import get_current_user, require_seller
from app.identity.service import CurrentUser
from app.orders import service as orders
from app.stores import service as stores
from app.tracking import service

router = APIRouter(tags=["Orders"])


@router.get(
    "/orders/{order_id}/events",
    summary="Server-Sent Events: order.status, delivery.status and rider.location (after pickup)",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def order_events(
    order_id: uuid.UUID,
    request: Request,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    since: str | None = Query(
        default=None, description="Same as Last-Event-ID for clients that cannot set headers"
    ),
    user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    await orders.visible_order(session, user, order_id)  # customer, owning seller or staff only
    await session.close()  # do not hold a database connection for the life of the stream
    return StreamingResponse(
        service.stream(order_id, last_event_id or since, request.is_disconnected),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


@router.get(
    "/seller/stores/{store_id}/events",
    tags=["Seller orders"],
    summary="Server-Sent Events for every order of a store (seller dashboard)",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def store_events(
    store_id: uuid.UUID,
    request: Request,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    user: CurrentUser = Depends(require_seller),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    await stores.require_owned(session, user, store_id)
    await session.close()
    return StreamingResponse(
        service.stream(store_id, last_event_id, request.is_disconnected, scope="store"),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )
