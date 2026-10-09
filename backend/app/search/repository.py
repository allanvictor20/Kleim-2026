"""Search queries. Read-only joins over catalogue and store tables (allowed reader; ADR-014)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Float, and_, cast, delete, exists, false, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.models import Product, ProductImage, ProductVariant
from app.core.geo import point_wkt
from app.search.models import Favorite, InteractionEvent
from app.stores.models import Store


@dataclass
class SearchFilters:
    q: str | None = None
    occasion: str | None = None
    category_ids: list[uuid.UUID] | None = None
    size: str | None = None
    colour: str | None = None
    min_price: int | None = None
    max_price: int | None = None
    store_id: uuid.UUID | None = None
    product_ids: list[uuid.UUID] | None = None
    origin: tuple[float, float] | None = None
    radius_filter: bool = True


@dataclass
class Row:
    product_id: uuid.UUID
    name: str
    base_price: int
    store_id: uuid.UUID
    store_name: str
    occasion_tags: list[str]
    style_tags: list[str]
    created_at: datetime
    stock_confirmed_at: datetime | None
    reliability: int
    distance_m: float | None
    text_score: float


def _base(f: SearchFilters) -> tuple[Any, Any, Any]:
    pin = func.ST_GeogFromText(point_wkt(*f.origin)) if f.origin else None
    distance = cast(func.ST_Distance(Store.location, pin), Float) if pin is not None else literal(None, Float)
    available = (
        select(literal(1))
        .where(
            ProductVariant.product_id == Product.id,
            ProductVariant.active.is_(True),
            ProductVariant.stock_quantity - ProductVariant.reserved_quantity > 0,
        )
        .correlate(Product)
    )
    if f.size:
        available = available.where(func.upper(ProductVariant.size) == f.size.upper())
    if f.colour:
        available = available.where(func.lower(ProductVariant.colour) == f.colour.lower())
    conditions: list[Any] = [Product.status == "active", Store.status == "active", exists(available)]
    if f.occasion:
        conditions.append(Product.occasion_tags.contains([f.occasion]))
    if f.category_ids is not None:
        conditions.append(Product.category_id.in_(f.category_ids) if f.category_ids else false())
    if f.min_price is not None:
        conditions.append(Product.base_price >= f.min_price)
    if f.max_price is not None:
        conditions.append(Product.base_price <= f.max_price)
    if f.store_id:
        conditions.append(Product.store_id == f.store_id)
    if f.product_ids is not None:
        conditions.append(Product.id.in_(f.product_ids))
    if pin is not None and f.radius_filter:  # only stores that deliver to this point (SDD §16.1)
        conditions.append(func.ST_DWithin(Store.location, pin, Store.service_radius_km * 1000))
    text_score: Any = literal(0.0, Float)
    if f.q:
        tsq = func.websearch_to_tsquery("simple", f.q)
        name_sim = func.word_similarity(f.q, Product.name)
        store_sim = func.word_similarity(f.q, Store.name)
        conditions.append(or_(Product.search_vector.op("@@")(tsq), name_sim > 0.45, store_sim > 0.6))
        text_score = cast(func.ts_rank(Product.search_vector, tsq) + name_sim, Float)
    return and_(*conditions), distance, text_score


async def search(
    session: AsyncSession, f: SearchFilters, order: str, offset: int, limit: int
) -> tuple[list[Row], int]:
    where, distance, text_score = _base(f)
    stmt = (
        select(
            Product.id,
            Product.name,
            Product.base_price,
            Product.store_id,
            Store.name,
            Product.occasion_tags,
            Product.style_tags,
            Product.created_at,
            Product.stock_confirmed_at,
            Store.reliability_score,
            distance.label("distance"),
            text_score.label("text_score"),
        )
        .join(Store, Store.id == Product.store_id)
        .where(where)
    )
    orders: dict[str, list[Any]] = {
        "price_asc": [Product.base_price, Product.id],
        "price_desc": [Product.base_price.desc(), Product.id],
        "newest": [Product.created_at.desc(), Product.id],
        "nearest": [distance.asc().nulls_last(), Product.id],
    }
    best = [text_score.desc(), distance.asc().nulls_last(), Product.created_at.desc(), Product.id]
    order_by = orders.get(order, best)
    rows = (await session.execute(stmt.order_by(*order_by).offset(offset).limit(limit))).all()
    total = int(
        await session.scalar(
            select(func.count()).select_from(Product).join(Store, Store.id == Product.store_id).where(where)
        )
        or 0
    )
    return [
        Row(
            r[0],
            r[1],
            r[2],
            r[3],
            r[4],
            list(r[5] or []),
            list(r[6] or []),
            r[7],
            r[8],
            r[9] if r[9] is not None else 100,
            r[10],
            float(r[11] or 0),
        )
        for r in rows
    ], total


async def stock_by_product(
    session: AsyncSession, product_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[tuple[str, str, int, int | None]]]:
    """(size, colour, available, price_override) for active variants."""
    if not product_ids:
        return {}
    rows = await session.execute(
        select(
            ProductVariant.product_id,
            ProductVariant.size,
            ProductVariant.colour,
            ProductVariant.stock_quantity - ProductVariant.reserved_quantity,
            ProductVariant.price_override,
        ).where(ProductVariant.product_id.in_(product_ids), ProductVariant.active.is_(True))
    )
    out: dict[uuid.UUID, list[tuple[str, str, int, int | None]]] = defaultdict(list)
    for pid, size, colour, available, override in rows:
        out[pid].append((size, colour, int(available), override))
    return out


async def first_images(session: AsyncSession, product_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not product_ids:
        return {}
    rows = await session.execute(
        select(ProductImage.product_id, ProductImage.url)
        .where(ProductImage.product_id.in_(product_ids))
        .order_by(ProductImage.product_id, ProductImage.sort_order)
        .distinct(ProductImage.product_id)
    )
    return {pid: url for pid, url in rows}


async def product_with_store(session: AsyncSession, product_id: uuid.UUID) -> tuple[Product, Store] | None:
    row = (
        await session.execute(
            select(Product, Store).join(Store, Store.id == Product.store_id).where(Product.id == product_id)
        )
    ).first()
    return (row[0], row[1]) if row else None


async def distance_to_store(
    session: AsyncSession, store_id: uuid.UUID, origin: tuple[float, float]
) -> float | None:
    pin = func.ST_GeogFromText(point_wkt(*origin))
    value = await session.scalar(select(func.ST_Distance(Store.location, pin)).where(Store.id == store_id))
    return float(value) if value is not None else None


# ------------------------------------------------------------------ favourites and events


async def favorites(session: AsyncSession, customer_id: uuid.UUID) -> Sequence[Favorite]:
    return (
        await session.scalars(
            select(Favorite).where(Favorite.customer_id == customer_id).order_by(Favorite.created_at.desc())
        )
    ).all()


async def get_favorite(
    session: AsyncSession, customer_id: uuid.UUID, target_type: str, target_id: uuid.UUID
) -> Favorite | None:
    return await session.get(Favorite, (customer_id, target_type, target_id))


async def add(session: AsyncSession, obj: object) -> None:
    session.add(obj)
    await session.flush()


async def delete_favorite(
    session: AsyncSession, customer_id: uuid.UUID, target_type: str, target_id: uuid.UUID
) -> None:
    await session.execute(
        delete(Favorite).where(
            Favorite.customer_id == customer_id,
            Favorite.target_type == target_type,
            Favorite.target_id == target_id,
        )
    )


async def product_exists(session: AsyncSession, product_id: uuid.UUID) -> bool:
    return bool(await session.scalar(select(exists().where(Product.id == product_id))))


async def store_exists(session: AsyncSession, store_id: uuid.UUID) -> bool:
    return bool(await session.scalar(select(exists().where(Store.id == store_id))))


async def event_counts(
    session: AsyncSession, since: datetime, event_types: Sequence[str]
) -> list[tuple[uuid.UUID, str, datetime]]:
    rows = await session.execute(
        select(InteractionEvent.target_id, InteractionEvent.event_type, InteractionEvent.created_at).where(
            InteractionEvent.created_at >= since,
            InteractionEvent.target_type == "product",
            InteractionEvent.event_type.in_(event_types),
            InteractionEvent.target_id.is_not(None),
        )
    )
    return [(r[0], r[1], r[2]) for r in rows if r[0] is not None]


async def prune_events(session: AsyncSession, before: datetime) -> int:
    result = await session.execute(delete(InteractionEvent).where(InteractionEvent.created_at < before))
    return int(getattr(result, "rowcount", 0) or 0)
