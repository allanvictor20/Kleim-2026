import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.addresses.service import get_owned
from app.core.db import get_session
from app.identity.deps import get_optional_user, require_role
from app.identity.service import CurrentUser
from app.stores import service
from app.stores.schemas import SellerStoreOut, StoreInput, StoreOut, StorePage, StorePatch

router = APIRouter()
seller = require_role("seller", allow_pending=True)


async def _origin(
    session: AsyncSession, user: CurrentUser | None, address_id: uuid.UUID | None
) -> tuple[float, float] | None:
    if address_id is None or user is None:
        return None
    a = await get_owned(session, user.id, address_id)
    return (a.lat, a.lng)


@router.get("/stores", response_model=StorePage, tags=["Browse"], summary="Nearby stores")
async def list_stores(
    address_id: uuid.UUID | None = None,
    cursor: str | None = None,
    user: CurrentUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_session),
) -> StorePage:
    return await service.browse(session, await _origin(session, user, address_id), cursor)


@router.get("/stores/{store_id}", response_model=StoreOut, tags=["Browse"], summary="Store detail")
async def store_detail(
    store_id: uuid.UUID,
    address_id: uuid.UUID | None = None,
    user: CurrentUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_session),
) -> StoreOut:
    return await service.public_detail(session, store_id, await _origin(session, user, address_id))


@router.get(
    "/seller/stores",
    response_model=list[SellerStoreOut],
    tags=["Seller catalogue"],
    summary="Stores owned by the caller",
)
async def my_stores(
    user: CurrentUser = Depends(seller), session: AsyncSession = Depends(get_session)
) -> list[SellerStoreOut]:
    return [service.seller_out(s) for s in await service.my_stores(session, user)]


@router.post(
    "/seller/stores",
    response_model=SellerStoreOut,
    status_code=201,
    tags=["Seller catalogue"],
    summary="Create a store (status pending until approved)",
)
async def create_store(
    body: StoreInput, user: CurrentUser = Depends(seller), session: AsyncSession = Depends(get_session)
) -> SellerStoreOut:
    return service.seller_out(await service.create(session, user, body))


@router.patch(
    "/seller/stores/{store_id}",
    response_model=SellerStoreOut,
    tags=["Seller catalogue"],
    summary="Update own store",
)
async def update_store(
    store_id: uuid.UUID,
    body: StorePatch,
    user: CurrentUser = Depends(seller),
    session: AsyncSession = Depends(get_session),
) -> SellerStoreOut:
    return service.seller_out(await service.update(session, user, store_id, body))
