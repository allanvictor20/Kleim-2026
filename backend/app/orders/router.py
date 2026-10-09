import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.identity.deps import get_current_user, require_customer, require_seller, require_support
from app.identity.service import CurrentUser
from app.orders import service
from app.orders.schemas import (
    Analytics,
    OpsCancelRequest,
    OrderOut,
    OrderPage,
    PlaceOrderRequest,
    RejectRequest,
)
from app.orders.views import order_out

router = APIRouter()


@router.post(
    "/orders",
    response_model=OrderOut,
    status_code=201,
    tags=["Orders"],
    summary="Place an order from the active cart (Idempotency-Key required)",
)
async def place_order(
    body: PlaceOrderRequest,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> OrderOut:
    order = await service.place_order(
        session,
        user,
        service.PlaceOrderInput(
            address_id=body.address_id,
            payment_method=body.payment_method,
            try_at_door=body.try_at_door,
            coupon_code=body.coupon_code,
            expected_total=body.expected_total,
            idempotency_key=idempotency_key,
        ),
    )
    return await order_out(session, order, "customer")


@router.get(
    "/orders/{order_id}",
    response_model=OrderOut,
    tags=["Orders"],
    summary="Order detail with status history (customer, owning seller or staff)",
)
async def get_order(
    order_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OrderOut:
    order, view = await service.visible_order(session, user, order_id)
    return await order_out(session, order, view)  # type: ignore[arg-type]


@router.post(
    "/orders/{order_id}/cancel",
    response_model=OrderOut,
    tags=["Orders"],
    summary="Customer cancels (only while waiting for the store)",
)
async def cancel_order(
    order_id: uuid.UUID,
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> OrderOut:
    return await order_out(session, await service.cancel_by_customer(session, user, order_id), "customer")


@router.get("/customer/orders", response_model=OrderPage, tags=["Orders"], summary="Customer order history")
async def customer_orders(
    cursor: str | None = None,
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> OrderPage:
    orders, next_cursor = await service.customer_orders(session, user, cursor)
    return OrderPage(items=[await order_out(session, o, "customer") for o in orders], next_cursor=next_cursor)


@router.get(
    "/seller/orders", response_model=OrderPage, tags=["Seller orders"], summary="Seller queue and history"
)
async def seller_orders(
    store_id: uuid.UUID | None = None,
    status: str | None = None,
    group: Literal["needs_action", "active", "done"] | None = None,
    cursor: str | None = None,
    user: CurrentUser = Depends(require_seller),
    session: AsyncSession = Depends(get_session),
) -> OrderPage:
    orders, next_cursor = await service.seller_orders(session, user, store_id, status, group, cursor)
    return OrderPage(items=[await order_out(session, o, "seller") for o in orders], next_cursor=next_cursor)


@router.post(
    "/seller/orders/{order_id}/accept",
    response_model=OrderOut,
    tags=["Seller orders"],
    summary="Accept (COD → CONFIRMED → PREPARING; mobile money → AWAITING_PAYMENT)",
)
async def accept(
    order_id: uuid.UUID,
    user: CurrentUser = Depends(require_seller),
    session: AsyncSession = Depends(get_session),
) -> OrderOut:
    return await order_out(session, await service.accept(session, user, order_id), "seller")


@router.post(
    "/seller/orders/{order_id}/reject",
    response_model=OrderOut,
    tags=["Seller orders"],
    summary="Reject with reason; releases stock",
)
async def reject(
    order_id: uuid.UUID,
    body: RejectRequest,
    user: CurrentUser = Depends(require_seller),
    session: AsyncSession = Depends(get_session),
) -> OrderOut:
    return await order_out(
        session, await service.reject(session, user, order_id, body.reason, body.note), "seller"
    )


@router.post(
    "/seller/orders/{order_id}/ready",
    response_model=OrderOut,
    tags=["Seller orders"],
    summary="Mark ready for pickup; creates the delivery",
)
async def mark_ready(
    order_id: uuid.UUID,
    user: CurrentUser = Depends(require_seller),
    session: AsyncSession = Depends(get_session),
) -> OrderOut:
    return await order_out(session, await service.mark_ready(session, user, order_id), "seller")


@router.get(
    "/seller/analytics",
    response_model=Analytics,
    tags=["Seller orders"],
    summary="Sales totals, acceptance rate and best sellers",
)
async def analytics(
    store_id: uuid.UUID | None = None,
    period: Literal["day", "week", "month"] = "day",
    user: CurrentUser = Depends(require_seller),
    session: AsyncSession = Depends(get_session),
) -> Analytics:
    return Analytics(**await service.analytics(session, user, store_id, period))


@router.post(
    "/ops/orders/{order_id}/cancel",
    response_model=OrderOut,
    tags=["Operations"],
    summary="Operations cancel a pre-pickup order with a reason",
)
async def ops_cancel(
    order_id: uuid.UUID,
    body: OpsCancelRequest,
    user: CurrentUser = Depends(require_support),
    session: AsyncSession = Depends(get_session),
) -> OrderOut:
    return await order_out(
        session, await service.ops_cancel(session, order_id, body.reason, user.id), "staff"
    )
