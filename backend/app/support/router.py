import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.schemas import RequestModel
from app.identity.deps import get_current_user, require_admin, require_customer, require_support
from app.identity.service import CurrentUser
from app.support import service

router = APIRouter()

TicketType = Literal["wrong_item", "damaged", "not_received", "late", "rider_issue", "payment", "other"]


class TicketInput(RequestModel):
    order_id: uuid.UUID | None = None
    type: TicketType
    description: str | None = Field(default=None, max_length=1000)


class TicketPatch(RequestModel):
    status: Literal["open", "in_progress", "resolved", "closed"] | None = None
    assigned_to: uuid.UUID | None = None
    assign_to_me: bool = False
    resolution: str | None = Field(default=None, max_length=1000)
    refund_amount: int | None = Field(
        default=None, gt=0, description="Refund decision in UGX (recorded, paid by finance)"
    )


class TicketOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID | None
    opened_by: uuid.UUID
    type: str
    description: str | None
    status: str
    assigned_to: uuid.UUID | None
    resolution: str | None
    refund_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class ReviewInput(RequestModel):
    order_id: uuid.UUID
    product_id: uuid.UUID | None = None
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=600)


class ReviewOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    product_id: uuid.UUID | None
    store_id: uuid.UUID
    rating: int
    comment: str | None
    status: str
    created_at: datetime


class StoreReviews(BaseModel):
    average: float | None
    items: list[ReviewOut]


class ModerateReview(RequestModel):
    visible: bool
    reason: str = Field(min_length=3, max_length=300)


def _t(t: object) -> TicketOut:
    return TicketOut.model_validate(t, from_attributes=True)


def _r(r: object) -> ReviewOut:
    return ReviewOut.model_validate(r, from_attributes=True)


@router.post(
    "/support/tickets",
    response_model=TicketOut,
    status_code=201,
    tags=["Support"],
    summary="Report a problem",
)
async def open_ticket(
    body: TicketInput,
    user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TicketOut:
    return _t(await service.open_ticket(session, user, body.order_id, body.type, body.description))


@router.get("/support/tickets", response_model=list[TicketOut], tags=["Support"], summary="My tickets")
async def my_tickets(
    user: CurrentUser = Depends(get_current_user), session: AsyncSession = Depends(get_session)
) -> list[TicketOut]:
    return [_t(t) for t in await service.my_tickets(session, user)]


@router.get("/ops/tickets", response_model=list[TicketOut], tags=["Operations"], summary="Ticket inbox")
async def list_tickets(
    status: Literal["open", "in_progress", "resolved", "closed"] | None = None,
    user: CurrentUser = Depends(require_support),
    session: AsyncSession = Depends(get_session),
) -> list[TicketOut]:
    return [_t(t) for t in await service.list_tickets(session, status)]


@router.get("/ops/tickets/{ticket_id}", response_model=TicketOut, tags=["Operations"], summary="Ticket")
async def get_ticket(
    ticket_id: uuid.UUID,
    user: CurrentUser = Depends(require_support),
    session: AsyncSession = Depends(get_session),
) -> TicketOut:
    return _t(await service.get_ticket(session, ticket_id))


@router.patch(
    "/ops/tickets/{ticket_id}",
    response_model=TicketOut,
    tags=["Operations"],
    summary="Assign, update status, resolve, decide a refund",
)
async def update_ticket(
    ticket_id: uuid.UUID,
    body: TicketPatch,
    user: CurrentUser = Depends(require_support),
    session: AsyncSession = Depends(get_session),
) -> TicketOut:
    return _t(await service.update_ticket(session, ticket_id, body.model_dump(exclude_unset=True), user))


@router.post(
    "/reviews",
    response_model=ReviewOut,
    status_code=201,
    tags=["Reviews"],
    summary="Review after a completed delivery",
)
async def create_review(
    body: ReviewInput,
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> ReviewOut:
    return _r(
        await service.create_review(session, user, body.order_id, body.product_id, body.rating, body.comment)
    )


@router.get(
    "/stores/{store_id}/reviews", response_model=StoreReviews, tags=["Reviews"], summary="Store reviews"
)
async def store_reviews(store_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> StoreReviews:
    rows, avg = await service.store_reviews(session, store_id)
    return StoreReviews(average=avg, items=[_r(r) for r in rows])


@router.get("/admin/reviews", response_model=list[ReviewOut], tags=["Admin"], summary="Recent reviews")
async def recent_reviews(
    user: CurrentUser = Depends(require_admin), session: AsyncSession = Depends(get_session)
) -> list[ReviewOut]:
    return [_r(r) for r in await service.recent_reviews(session)]


@router.post(
    "/admin/reviews/{review_id}/moderate",
    response_model=ReviewOut,
    tags=["Admin"],
    summary="Hide or show a review",
)
async def moderate_review(
    review_id: uuid.UUID,
    body: ModerateReview,
    user: CurrentUser = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> ReviewOut:
    return _r(await service.moderate_review(session, review_id, body.visible, body.reason, user.id))
