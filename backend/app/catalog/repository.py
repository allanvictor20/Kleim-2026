import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.models import Category, Product, ProductImage, ProductVariant


async def categories(session: AsyncSession) -> Sequence[Category]:
    return (await session.scalars(select(Category).order_by(Category.name))).all()


async def category_by_slug(session: AsyncSession, slug: str) -> Category | None:
    return await session.scalar(select(Category).where(Category.slug == slug))


async def get_category(session: AsyncSession, category_id: uuid.UUID) -> Category | None:
    return await session.get(Category, category_id)


async def get_product(session: AsyncSession, product_id: uuid.UUID) -> Product | None:
    return await session.get(Product, product_id)


async def get_products(session: AsyncSession, ids: Sequence[uuid.UUID]) -> Sequence[Product]:
    if not ids:
        return []
    return (await session.scalars(select(Product).where(Product.id.in_(ids)))).all()


async def products_for_stores(
    session: AsyncSession, store_ids: Sequence[uuid.UUID], status: str | None, offset: int, limit: int
) -> Sequence[Product]:
    stmt = select(Product).where(Product.store_id.in_(store_ids), Product.status != "removed")
    if status:
        stmt = stmt.where(Product.status == status)
    stmt = stmt.order_by(Product.created_at.desc(), Product.id).offset(offset).limit(limit)
    return (await session.scalars(stmt)).all()


async def add(session: AsyncSession, obj: object) -> None:
    session.add(obj)
    await session.flush()


async def get_variant(session: AsyncSession, variant_id: uuid.UUID) -> ProductVariant | None:
    return await session.get(ProductVariant, variant_id)


async def get_variants(session: AsyncSession, ids: Sequence[uuid.UUID]) -> Sequence[ProductVariant]:
    if not ids:
        return []
    return (await session.scalars(select(ProductVariant).where(ProductVariant.id.in_(ids)))).all()


async def lock_variant(session: AsyncSession, variant_id: uuid.UUID) -> ProductVariant | None:
    return await session.scalar(
        select(ProductVariant).where(ProductVariant.id == variant_id).with_for_update()
    )


async def reserve(session: AsyncSession, variant_id: uuid.UUID, qty: int) -> bool:
    """Conditional update from Database Design §5.2: zero rows means not enough stock."""
    result = await session.execute(
        update(ProductVariant)
        .where(
            ProductVariant.id == variant_id,
            ProductVariant.active.is_(True),
            ProductVariant.stock_quantity - ProductVariant.reserved_quantity >= qty,
        )
        .values(reserved_quantity=ProductVariant.reserved_quantity + qty)
        .returning(ProductVariant.id)
        .execution_options(synchronize_session=False)
    )
    return result.scalar_one_or_none() is not None


async def release(session: AsyncSession, variant_id: uuid.UUID, qty: int) -> None:
    await session.execute(
        update(ProductVariant)
        .where(ProductVariant.id == variant_id)
        .values(reserved_quantity=func.greatest(ProductVariant.reserved_quantity - qty, 0))
        .execution_options(synchronize_session=False)
    )


async def commit_reserved(session: AsyncSession, variant_id: uuid.UUID, qty: int) -> None:
    """On pickup the reservation becomes a stock decrease."""
    await session.execute(
        update(ProductVariant)
        .where(ProductVariant.id == variant_id)
        .values(
            stock_quantity=ProductVariant.stock_quantity - qty,
            reserved_quantity=func.greatest(ProductVariant.reserved_quantity - qty, 0),
        )
        .execution_options(synchronize_session=False)
    )


async def restock(session: AsyncSession, variant_id: uuid.UUID, qty: int) -> None:
    await session.execute(
        update(ProductVariant)
        .where(ProductVariant.id == variant_id)
        .values(stock_quantity=ProductVariant.stock_quantity + qty)
        .execution_options(synchronize_session=False)
    )


async def delete_image(session: AsyncSession, image: ProductImage) -> None:
    await session.delete(image)
    await session.flush()


async def confirm_stock(session: AsyncSession, product_ids: Sequence[uuid.UUID], at: datetime) -> int:
    result = await session.execute(
        update(Product)
        .where(Product.id.in_(product_ids))
        .values(stock_confirmed_at=at)
        .execution_options(synchronize_session=False)
    )
    return int(getattr(result, "rowcount", 0) or 0)


async def active_product_ids_for_stores(
    session: AsyncSession, store_ids: Sequence[uuid.UUID]
) -> list[uuid.UUID]:
    rows = await session.scalars(
        select(Product.id).where(Product.store_id.in_(store_ids), Product.status == "active")
    )
    return list(rows.all())


async def stores_with_unconfirmed_stock(session: AsyncSession, before: datetime) -> list[uuid.UUID]:
    rows = await session.scalars(
        select(Product.store_id)
        .where(
            Product.status == "active",
            (Product.stock_confirmed_at.is_(None)) | (Product.stock_confirmed_at < before),
        )
        .distinct()
    )
    return list(rows.all())
