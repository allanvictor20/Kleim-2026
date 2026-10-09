import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_session
from app.core.errors import Forbidden
from app.core.schemas import RequestModel
from app.identity.deps import get_current_user, require_customer, require_support
from app.identity.service import CurrentUser
from app.orders import service as orders
from app.orders.schemas import OrderOut, PaymentInfo
from app.orders.views import order_out
from app.payments import service

router = APIRouter(tags=["Payments"])


class PayRequest(RequestModel):
    method: Literal["mtn", "airtel", "cod"]


class SimulateRequest(RequestModel):
    outcome: Literal["success", "failure", "timeout"]


class PendingPayment(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    method: str
    amount: int
    attempt: int
    status: str
    provider_reference: str | None
    created_at: datetime
    expires_at: datetime | None


@router.post(
    "/orders/{order_id}/pay",
    response_model=OrderOut,
    summary="Start or retry the mobile-money prompt, or switch to cash on delivery",
)
async def pay(
    order_id: uuid.UUID,
    body: PayRequest,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> OrderOut:
    await service.pay(session, user, order_id, body.method, idempotency_key)
    return await order_out(session, await orders.get_order(session, order_id), "customer")


@router.get("/orders/{order_id}/payment", response_model=PaymentInfo | None, summary="Payment status")
async def payment_status(
    order_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PaymentInfo | None:
    order, _view = await orders.visible_order(session, user, order_id)
    return await service.payment_info(session, order)


@router.post("/payments/webhooks/{provider}", summary="Provider callback (signed; processed idempotently)")
async def webhook(
    provider: str, request: Request, session: AsyncSession = Depends(get_session)
) -> dict[str, bool]:
    body = await request.body()
    changed = await service.handle_webhook(session, provider, dict(request.headers), body)
    return {"received": True, "changed": changed}


@router.get(
    "/dev/payments",
    response_model=list[PendingPayment],
    tags=["Developer"],
    summary="Pending payments (non-production; Dev Payments page)",
)
async def dev_pending(
    user: CurrentUser = Depends(require_support), session: AsyncSession = Depends(get_session)
) -> list[PendingPayment]:
    if settings.is_production:
        raise Forbidden("Not available in production")
    return [
        PendingPayment.model_validate(p, from_attributes=True)
        for p in await service.pending_payments(session)
    ]


@router.post(
    "/dev/payments/{payment_id}/simulate",
    response_model=PendingPayment,
    tags=["Developer"],
    summary="Force success, failure or timeout (simulated provider, non-production)",
)
async def simulate(
    payment_id: uuid.UUID,
    body: SimulateRequest,
    user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PendingPayment:
    payment = await service.simulate(session, payment_id, body.outcome)
    return PendingPayment.model_validate(payment, from_attributes=True)
