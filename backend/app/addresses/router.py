import uuid

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.addresses import service
from app.addresses.schemas import AddressInput, AddressOut, AddressPatch
from app.core.db import get_session
from app.identity.deps import require_customer
from app.identity.service import CurrentUser
from app.profiles.service import default_address_id

router = APIRouter(prefix="/me/addresses", tags=["Me"])


@router.get("", response_model=list[AddressOut], summary="List saved addresses")
async def list_addresses(
    user: CurrentUser = Depends(require_customer), session: AsyncSession = Depends(get_session)
) -> list[AddressOut]:
    default_id = await default_address_id(session, user.id)
    return [
        await service.to_out(session, a, default_id) for a in await service.list_addresses(session, user.id)
    ]


@router.post("", response_model=AddressOut, status_code=201, summary="Save a new address")
async def create_address(
    body: AddressInput,
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> AddressOut:
    address = await service.create(session, user.id, body)
    return await service.to_out(session, address, await default_address_id(session, user.id))


@router.patch("/{address_id}", response_model=AddressOut, summary="Update an address")
async def update_address(
    address_id: uuid.UUID,
    body: AddressPatch,
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> AddressOut:
    address = await service.update(session, user.id, address_id, body)
    return await service.to_out(session, address, await default_address_id(session, user.id))


@router.delete("/{address_id}", status_code=204, summary="Delete an address")
async def delete_address(
    address_id: uuid.UUID,
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> Response:
    await service.delete(session, user.id, address_id)
    return Response(status_code=204)
