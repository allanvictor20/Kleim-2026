import uuid

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.cart import service
from app.cart.schemas import CartItemInput, CartItemPatch, CartOut
from app.core.db import get_session
from app.identity.deps import require_customer
from app.identity.service import CurrentUser

router = APIRouter(tags=["Cart"])


@router.get("/cart", response_model=CartOut, summary="Active cart (empty object if none)")
async def get_cart(
    user: CurrentUser = Depends(require_customer), session: AsyncSession = Depends(get_session)
) -> CartOut:
    return await service.view(session, user.id)


@router.delete("/cart", status_code=204, summary="Empty the cart")
async def clear_cart(
    user: CurrentUser = Depends(require_customer), session: AsyncSession = Depends(get_session)
) -> Response:
    await service.clear(session, user.id)
    return Response(status_code=204)


@router.post(
    "/cart/items",
    response_model=CartOut,
    status_code=201,
    summary="Add a variant (409 CART_STORE_CONFLICT if another store)",
)
async def add_item(
    body: CartItemInput,
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> CartOut:
    return await service.add_item(session, user.id, body)


@router.patch("/cart/items/{item_id}", response_model=CartOut, summary="Change quantity")
async def set_quantity(
    item_id: uuid.UUID,
    body: CartItemPatch,
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> CartOut:
    return await service.set_quantity(session, user.id, item_id, body.quantity)


@router.delete("/cart/items/{item_id}", status_code=204, summary="Remove item")
async def remove_item(
    item_id: uuid.UUID,
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> Response:
    await service.remove_item(session, user.id, item_id)
    return Response(status_code=204)
