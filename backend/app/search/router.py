import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.addresses.service import get_owned
from app.catalog.schemas import ProductDetail
from app.core import ratelimit
from app.core.db import get_session
from app.identity.deps import get_optional_user, require_customer
from app.identity.service import CurrentUser
from app.search import service
from app.search.schemas import EventInput, FavoriteInput, FavoriteOut, ProductPage

router = APIRouter()


async def origin_for(
    session: AsyncSession, user: CurrentUser | None, address_id: uuid.UUID | None
) -> tuple[float, float] | None:
    """Distance origin is the customer's chosen address; none means Kampala centre with distance hidden."""
    if address_id is None or user is None:
        return None
    a = await get_owned(session, user.id, address_id)
    return (a.lat, a.lng)


async def search_rate_limit(request: Request) -> None:
    client = request.headers.get("x-forwarded-for", request.client.host if request.client else "anon")
    await ratelimit.hit(f"search:{client.split(',')[0].strip()}", 60, 60)


@router.get(
    "/products",
    response_model=ProductPage,
    tags=["Browse"],
    summary="Search, filter and sort products",
    dependencies=[Depends(search_rate_limit)],
)
async def search_products(
    q: str | None = Query(default=None, max_length=120),
    occasion: str | None = None,
    category: str | None = None,
    size: str | None = None,
    colour: str | None = None,
    min_price: int | None = Query(default=None, ge=0),
    max_price: int | None = Query(default=None, ge=0),
    address_id: uuid.UUID | None = Query(default=None, description="Distance origin"),
    deliver_today: bool = False,
    store_id: uuid.UUID | None = None,
    sort: Literal["best_match", "price_asc", "price_desc", "nearest", "newest"] = "best_match",
    cursor: str | None = None,
    x_session_id: str | None = Header(default=None),
    user: CurrentUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_session),
) -> ProductPage:
    params = service.BrowseParams(
        q=q,
        occasion=occasion,
        category=category,
        size=size,
        colour=colour,
        min_price=min_price,
        max_price=max_price,
        sort=sort,
        cursor=cursor,
        deliver_today=deliver_today,
        store_id=store_id,
    )
    return await service.browse(
        session, params, user, await origin_for(session, user, address_id), x_session_id
    )


@router.get(
    "/products/{product_id}",
    response_model=ProductDetail,
    tags=["Browse"],
    summary="Product detail with variants and stock",
)
async def product_detail(
    product_id: uuid.UUID,
    address_id: uuid.UUID | None = None,
    x_session_id: str | None = Header(default=None),
    user: CurrentUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_session),
) -> ProductDetail:
    return await service.detail(
        session, product_id, user, await origin_for(session, user, address_id), x_session_id
    )


@router.get(
    "/me/favorites", response_model=list[FavoriteOut], tags=["Me"], summary="Saved products and stores"
)
async def list_favorites(
    address_id: uuid.UUID | None = None,
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> list[FavoriteOut]:
    return await service.list_favorites(session, user, await origin_for(session, user, address_id))


@router.post("/me/favorites", status_code=201, tags=["Me"], summary="Save a product or store")
async def add_favorite(
    body: FavoriteInput,
    x_session_id: str | None = Header(default=None),
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> Response:
    await service.add_favorite(session, user, body, x_session_id)
    return Response(status_code=201)


@router.delete(
    "/me/favorites/{target_type}/{target_id}", status_code=204, tags=["Me"], summary="Remove a saved item"
)
async def remove_favorite(
    target_type: Literal["product", "store"],
    target_id: uuid.UUID,
    x_session_id: str | None = Header(default=None),
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> Response:
    await service.remove_favorite(session, user, target_type, target_id, x_session_id)
    return Response(status_code=204)


@router.post(
    "/events",
    status_code=202,
    tags=["Browse"],
    summary="Log a client interaction (click with position)",
    dependencies=[Depends(search_rate_limit)],
)
async def log_event(
    body: EventInput,
    x_session_id: str | None = Header(default=None),
    user: CurrentUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    meta = {**(body.metadata or {}), "position": body.position}
    await service.log_event(
        session, user, x_session_id, body.event_type, body.target_type, body.target_id, meta
    )
    return Response(status_code=202)
