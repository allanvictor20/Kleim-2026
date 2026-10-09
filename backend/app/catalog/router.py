import uuid

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog import service
from app.catalog.schemas import (
    CategoryOut,
    ImageInput,
    ImportResult,
    ProductCreate,
    ProductPatch,
    SellerProduct,
    SellerProductPage,
    StockConfirm,
    StockUpdate,
    TagsOut,
    UploadSignature,
    VariantOut,
)
from app.core.db import get_session
from app.identity.deps import require_role
from app.identity.service import CurrentUser
from app.stores import service as stores

router = APIRouter()
seller = require_role("seller", allow_pending=True)
approved_seller = require_role("seller")


async def _out(session: AsyncSession, product: object) -> SellerProduct:
    from app.catalog.models import Product

    assert isinstance(product, Product)
    store = await stores.get_data(session, product.store_id)
    return service.seller_product(product, store.name)


@router.get(
    "/catalog/tags", response_model=TagsOut, tags=["Browse"], summary="Occasion and style vocabularies"
)
async def catalog_tags() -> TagsOut:
    return service.tags()


@router.get("/categories", response_model=list[CategoryOut], tags=["Browse"], summary="Category tree")
async def categories(session: AsyncSession = Depends(get_session)) -> list[CategoryOut]:
    return await service.category_tree(session)


@router.get(
    "/seller/products",
    response_model=SellerProductPage,
    tags=["Seller catalogue"],
    summary="List own products (all statuses)",
)
async def list_products(
    status: str | None = None,
    cursor: str | None = None,
    store_id: uuid.UUID | None = None,
    user: CurrentUser = Depends(seller),
    session: AsyncSession = Depends(get_session),
) -> SellerProductPage:
    return await service.list_seller_products(session, user, status, cursor, store_id)


@router.post(
    "/seller/products",
    response_model=SellerProduct,
    status_code=201,
    tags=["Seller catalogue"],
    summary="Create a product with variants (starts as draft)",
)
async def create_product(
    body: ProductCreate, user: CurrentUser = Depends(seller), session: AsyncSession = Depends(get_session)
) -> SellerProduct:
    return await _out(session, await service.create_product(session, user, body))


@router.get(
    "/seller/products/{product_id}",
    response_model=SellerProduct,
    tags=["Seller catalogue"],
    summary="Own product detail",
)
async def get_product(
    product_id: uuid.UUID, user: CurrentUser = Depends(seller), session: AsyncSession = Depends(get_session)
) -> SellerProduct:
    return await service.seller_product_detail(session, user, product_id)


@router.patch(
    "/seller/products/{product_id}",
    response_model=SellerProduct,
    tags=["Seller catalogue"],
    summary="Update product fields or status (activation rules apply)",
)
async def update_product(
    product_id: uuid.UUID,
    body: ProductPatch,
    user: CurrentUser = Depends(seller),
    session: AsyncSession = Depends(get_session),
) -> SellerProduct:
    return await _out(session, await service.update_product(session, user, product_id, body))


@router.post(
    "/seller/products/{product_id}/images",
    response_model=SellerProduct,
    status_code=201,
    tags=["Seller catalogue"],
    summary="Register an uploaded image",
)
async def add_image(
    product_id: uuid.UUID,
    body: ImageInput,
    user: CurrentUser = Depends(seller),
    session: AsyncSession = Depends(get_session),
) -> SellerProduct:
    return await _out(session, await service.add_image(session, user, product_id, body))


@router.delete(
    "/seller/products/{product_id}/images/{image_id}",
    response_model=SellerProduct,
    tags=["Seller catalogue"],
    summary="Remove a photo",
)
async def remove_image(
    product_id: uuid.UUID,
    image_id: uuid.UUID,
    user: CurrentUser = Depends(seller),
    session: AsyncSession = Depends(get_session),
) -> SellerProduct:
    return await _out(session, await service.remove_image(session, user, product_id, image_id))


@router.post(
    "/seller/uploads/sign",
    response_model=UploadSignature,
    tags=["Seller catalogue"],
    summary="Get a signed upload payload (jpg/png/webp, max 5 MB)",
)
async def sign_upload(
    user: CurrentUser = Depends(seller), session: AsyncSession = Depends(get_session)
) -> UploadSignature:
    return UploadSignature(**await service.sign_upload(session, user))


@router.post(
    "/seller/uploads/local",
    tags=["Seller catalogue"],
    summary="Development upload target used when Cloudinary is not configured",
)
async def local_upload(
    key: str = Form(...),
    expires: int = Form(...),
    token: str = Form(...),
    file: UploadFile = File(...),
) -> dict[str, str]:
    data = await file.read(5 * 1024 * 1024 + 1)
    url = service.save_local_upload(key, expires, token, file.content_type or "", data)
    return {"secure_url": url, "url": url}


@router.patch(
    "/seller/variants/{variant_id}/stock",
    response_model=VariantOut,
    tags=["Seller catalogue"],
    summary="Set stock quantity (cannot go below reserved)",
)
async def set_stock(
    variant_id: uuid.UUID,
    body: StockUpdate,
    user: CurrentUser = Depends(seller),
    session: AsyncSession = Depends(get_session),
) -> VariantOut:
    return await service.set_stock(session, user, variant_id, body.stock_quantity)


@router.post(
    "/seller/products/import",
    response_model=ImportResult,
    status_code=201,
    tags=["Seller catalogue"],
    summary="Bulk import products from CSV (all-or-nothing)",
)
async def import_products(
    file: UploadFile = File(...),
    store_id: uuid.UUID | None = Form(default=None),
    user: CurrentUser = Depends(seller),
    session: AsyncSession = Depends(get_session),
) -> ImportResult:
    content = await file.read(2 * 1024 * 1024)
    return await service.import_csv(session, user, content, store_id)


@router.post("/seller/stock/confirm", tags=["Seller catalogue"], summary="Confirm today's stock (SEL-09)")
async def confirm_stock(
    body: StockConfirm,
    user: CurrentUser = Depends(approved_seller),
    session: AsyncSession = Depends(get_session),
) -> dict[str, int]:
    return {"confirmed": await service.confirm_stock(session, user, body.product_ids, body.store_id)}
