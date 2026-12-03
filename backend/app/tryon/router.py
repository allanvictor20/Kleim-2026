import uuid

from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.identity.deps import require_customer
from app.identity.service import CurrentUser
from app.tryon import service
from app.tryon.schemas import TryOnInput, TryOnPhotoStatus, TryOnResult, TryOnSupport

router = APIRouter()


@router.get(
    "/me/try-on/photo",
    response_model=TryOnPhotoStatus,
    tags=["Try-on"],
    summary="Whether the customer has saved a try-on photo",
)
async def get_photo_status(user: CurrentUser = Depends(require_customer)) -> TryOnPhotoStatus:
    return service.photo_status(user)


@router.put(
    "/me/try-on/photo",
    response_model=TryOnPhotoStatus,
    tags=["Try-on"],
    summary="Save or replace the customer's full-body try-on photo",
)
async def save_photo(
    photo: UploadFile = File(..., description="JPG, PNG or WebP, up to 10 MB"),
    user: CurrentUser = Depends(require_customer),
) -> TryOnPhotoStatus:
    data = await photo.read(service.MAX_PHOTO_BYTES + 1)
    return service.save_photo(user, data, photo.content_type or "")


@router.delete(
    "/me/try-on/photo", status_code=204, tags=["Try-on"], summary="Delete the customer's try-on photo"
)
async def delete_photo(user: CurrentUser = Depends(require_customer)) -> Response:
    service.delete_photo(user)
    return Response(status_code=204)


@router.get(
    "/products/{product_id}/try-on",
    response_model=TryOnSupport,
    tags=["Try-on"],
    summary="Whether a product can be tried on, and as which garment type",
)
async def get_support(product_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> TryOnSupport:
    return await service.support(session, product_id)


@router.post(
    "/products/{product_id}/try-on",
    response_model=TryOnResult,
    tags=["Try-on"],
    summary="Show the customer wearing this product (takes up to a minute)",
)
async def try_on(
    product_id: uuid.UUID,
    body: TryOnInput | None = None,
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> TryOnResult:
    photo_type = body.photo_type if body else "model"
    return await service.try_on(session, user, product_id, photo_type)
