import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.schemas import RequestModel
from app.identity.deps import require_finance, require_rider, require_seller
from app.identity.service import CurrentUser
from app.ledger import service as ledger
from app.payouts import service
from app.stores import service as stores

router = APIRouter()


class SellerBalance(BaseModel):
    store_id: uuid.UUID
    payable_total: int
    held: int
    pending_payout: int
    available: int
    paid_total: int
    hold_hours: int


class PayoutOut(BaseModel):
    id: uuid.UUID
    beneficiary_type: str
    beneficiary_id: uuid.UUID
    amount: int
    method: str
    account: str | None
    reference: str | None
    status: str
    batch_id: uuid.UUID | None
    paid_at: datetime | None
    created_at: datetime


class OrderNet(BaseModel):
    order_id: uuid.UUID
    net: int
    at: datetime


class SellerPayouts(BaseModel):
    payouts: list[PayoutOut]
    orders: list[OrderNet]


class RemittanceOut(BaseModel):
    id: uuid.UUID
    rider_id: uuid.UUID
    amount: int
    method: str
    reference: str | None
    created_at: datetime


class RiderEarnings(BaseModel):
    today: int
    week: int
    earnings_due: int
    cash_held: int
    pending_payout: int
    paid_total: int
    cash_limit: int | None = None
    remittances: list[RemittanceOut]
    payouts: list[PayoutOut]


class BatchOut(BaseModel):
    batch_id: uuid.UUID
    payouts: list[PayoutOut]
    total: int


class MarkPaidInput(RequestModel):
    reference: str = Field(min_length=3, max_length=80)


class RemittanceInput(RequestModel):
    rider_id: uuid.UUID
    amount: int = Field(gt=0)
    method: Literal["mtn", "airtel", "cash", "bank"]
    reference: str | None = Field(default=None, max_length=80)


class RiderCash(BaseModel):
    rider_id: uuid.UUID
    phone: str | None
    cash_held: int
    earnings_due: int


def _out(p: object) -> PayoutOut:
    return PayoutOut.model_validate(p, from_attributes=True)


async def _store(session: AsyncSession, user: CurrentUser, store_id: uuid.UUID | None) -> uuid.UUID:
    owned = await stores.owned_store_ids(session, user.id)
    sid = store_id or (owned[0] if owned else None)
    if sid is None or sid not in owned:
        from app.core.errors import Forbidden

        raise Forbidden("This is not your store")
    return sid


@router.get(
    "/seller/balance",
    response_model=SellerBalance,
    tags=["Seller payouts"],
    summary="Payable, held, pending and paid totals",
)
async def seller_balance(
    store_id: uuid.UUID | None = None,
    user: CurrentUser = Depends(require_seller),
    session: AsyncSession = Depends(get_session),
) -> SellerBalance:
    sid = await _store(session, user, store_id)
    return SellerBalance(store_id=sid, **await service.seller_balance(session, sid))


@router.get(
    "/seller/payouts",
    response_model=SellerPayouts,
    tags=["Seller payouts"],
    summary="Payout history with per-order net (sale minus commission)",
)
async def seller_payouts(
    store_id: uuid.UUID | None = None,
    user: CurrentUser = Depends(require_seller),
    session: AsyncSession = Depends(get_session),
) -> SellerPayouts:
    sid = await _store(session, user, store_id)
    return SellerPayouts(
        payouts=[_out(p) for p in await service.payouts_for(session, "seller", sid)],
        orders=[OrderNet(**o) for o in await ledger.per_order_breakdown(session, sid)],
    )


@router.get(
    "/rider/earnings",
    response_model=RiderEarnings,
    tags=["Rider"],
    summary="Earnings, cash held and remittances",
)
async def rider_earnings(
    user: CurrentUser = Depends(require_rider), session: AsyncSession = Depends(get_session)
) -> RiderEarnings:
    from app.delivery import service as delivery

    profile = await delivery.ensure_profile(session, user.id)
    summary = await service.rider_summary(session, user.id)
    return RiderEarnings(
        **summary,
        cash_limit=profile.cash_limit,
        remittances=[
            RemittanceOut.model_validate(r, from_attributes=True)
            for r in await service.remittances(session, user.id)
        ],
        payouts=[_out(p) for p in await service.payouts_for(session, "rider", user.id)],
    )


@router.post(
    "/finance/payouts/batch", response_model=BatchOut, tags=["Finance"], summary="Generate a payout batch"
)
async def create_batch(
    user: CurrentUser = Depends(require_finance), session: AsyncSession = Depends(get_session)
) -> BatchOut:
    batch_id, payouts = await service.create_batch(session, user.id)
    return BatchOut(
        batch_id=batch_id, payouts=[_out(p) for p in payouts], total=sum(p.amount for p in payouts)
    )


@router.get("/finance/payouts", response_model=list[PayoutOut], tags=["Finance"], summary="Payouts by status")
async def list_payouts(
    status: Literal["pending", "paid", "cancelled"] | None = None,
    user: CurrentUser = Depends(require_finance),
    session: AsyncSession = Depends(get_session),
) -> list[PayoutOut]:
    return [_out(p) for p in await service.list_payouts(session, status)]


@router.post(
    "/finance/payouts/{payout_id}/mark-paid",
    response_model=PayoutOut,
    tags=["Finance"],
    summary="Record the transfer reference",
)
async def mark_paid(
    payout_id: uuid.UUID,
    body: MarkPaidInput,
    user: CurrentUser = Depends(require_finance),
    session: AsyncSession = Depends(get_session),
) -> PayoutOut:
    return _out(await service.mark_paid(session, payout_id, body.reference, user.id))


@router.post(
    "/finance/remittances",
    response_model=RemittanceOut,
    status_code=201,
    tags=["Finance"],
    summary="Record rider cash remitted",
)
async def record_remittance(
    body: RemittanceInput,
    user: CurrentUser = Depends(require_finance),
    session: AsyncSession = Depends(get_session),
) -> RemittanceOut:
    r = await service.record_remittance(
        session, body.rider_id, body.amount, body.method, body.reference, user.id
    )
    return RemittanceOut.model_validate(r, from_attributes=True)


@router.get(
    "/finance/remittances", response_model=list[RemittanceOut], tags=["Finance"], summary="Recent remittances"
)
async def list_remittances(
    rider_id: uuid.UUID | None = None,
    user: CurrentUser = Depends(require_finance),
    session: AsyncSession = Depends(get_session),
) -> list[RemittanceOut]:
    return [
        RemittanceOut.model_validate(r, from_attributes=True)
        for r in await service.remittances(session, rider_id)
    ]


@router.get(
    "/finance/riders/cash",
    response_model=list[RiderCash],
    tags=["Finance"],
    summary="Cash held and earnings due per rider",
)
async def riders_cash(
    user: CurrentUser = Depends(require_finance), session: AsyncSession = Depends(get_session)
) -> list[RiderCash]:
    return [RiderCash(**r) for r in await service.riders_cash(session)]
