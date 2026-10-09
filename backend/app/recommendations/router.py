import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.addresses.service import get_owned
from app.catalog.vocab import OCCASION_KEYS, STYLE_KEYS
from app.core.db import get_session
from app.core.errors import validation_error
from app.identity.deps import get_optional_user, require_customer, require_seller
from app.identity.service import CurrentUser
from app.profiles import service as profiles
from app.profiles.schemas import MeOut
from app.recommendations import service
from app.recommendations.schemas import OccasionRequest, Recommendations, SellerReliability, StyleQuiz

router = APIRouter()


async def _origin(
    session: AsyncSession, user: CurrentUser | None, address_id: uuid.UUID | None
) -> tuple[float, float] | None:
    """The chosen address, else the customer's default; none means Kampala centre with distance hidden."""
    if user is None:
        return None
    address_id = address_id or await profiles.default_address_id(session, user.id)
    if address_id is None:
        return None
    a = await get_owned(session, user.id, address_id)
    return (a.lat, a.lng)


def _occasion(value: str | None) -> str | None:
    if value is not None and value not in OCCASION_KEYS:
        raise validation_error("Unknown occasion", occasion=f"use one of {', '.join(sorted(OCCASION_KEYS))}")
    return value


@router.get(
    "/recommendations",
    response_model=Recommendations,
    tags=["Recommendations"],
    summary="Personalised feed with reasons (“Picked for you”)",
)
async def recommendations(
    occasion: str | None = None,
    size: str | None = Query(default=None, max_length=8),
    budget_max: int | None = Query(default=None, gt=0),
    deliver_today: bool = False,
    address_id: uuid.UUID | None = None,
    limit: int = Query(default=20, ge=1, le=40),
    user: CurrentUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_session),
) -> Recommendations:
    items = await service.feed(
        session,
        user,
        await _origin(session, user, address_id),
        occasion=_occasion(occasion),
        size=size,
        budget_max=budget_max,
        deliver_today=deliver_today,
        limit=limit,
    )
    return Recommendations(items=items, personalised=user is not None)


@router.post(
    "/recommendations/occasion",
    response_model=Recommendations,
    tags=["Recommendations"],
    summary="Outfits for an occasion, budget and size",
)
async def occasion_recommendations(
    body: OccasionRequest,
    user: CurrentUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_session),
) -> Recommendations:
    items = await service.feed(
        session,
        user,
        await _origin(session, user, body.address_id),
        occasion=_occasion(body.occasion),
        size=body.size,
        budget_max=body.budget_max,
        deliver_today=body.deliver_today,
    )
    return Recommendations(items=items, personalised=user is not None)


@router.post("/me/style-quiz", response_model=MeOut, tags=["Me"], summary="Save the optional style quiz")
async def style_quiz(
    body: StyleQuiz,
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> MeOut:
    unknown = [s for s in body.styles if s not in STYLE_KEYS]
    if unknown:
        raise validation_error("Unknown style", styles=f"not in the style list: {', '.join(unknown)}")
    bad = [o for o in body.occasions if o not in OCCASION_KEYS]
    if bad:
        raise validation_error("Unknown occasion", occasions=f"not in the occasion list: {', '.join(bad)}")
    result: MeOut = await service.save_quiz(session, user, body.model_dump())
    return result


@router.get(
    "/seller/reliability",
    response_model=list[SellerReliability],
    tags=["Seller catalogue"],
    summary="Reliability score and stock freshness per store (SEL-09, SEL-10)",
)
async def seller_reliability(
    user: CurrentUser = Depends(require_seller), session: AsyncSession = Depends(get_session)
) -> list[SellerReliability]:
    return [SellerReliability(**r) for r in await service.seller_reliability(session, user)]
