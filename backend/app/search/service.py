"""Browse, search and discovery (CUS-02, CUS-03, SEARCH-01, GEO-01, REC-02).

Hard filters run in SQL (active product and store, in-stock variant, size, budget, occasion,
category, store radius); ordering goes through ``ranking.rank()`` for best match.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog import service as catalog
from app.catalog.schemas import ImageOut, ProductDetail, ProductSummary, StoreRef, VariantOut
from app.core.clock import now
from app.core.config_store import get_config
from app.core.db import commit
from app.core.errors import NotFound, validation_error
from app.core.geo import KAMPALA_CENTRE
from app.core.pagination import PAGE_SIZE, next_offset_cursor, offset_from
from app.identity.service import CurrentUser
from app.profiles import service as profiles
from app.search import repository
from app.search.models import Favorite, InteractionEvent
from app.search.ranking import Candidate, RankContext, Ranked, rank
from app.search.repository import Row, SearchFilters
from app.search.schemas import FavoriteInput, FavoriteOut, ProductPage
from app.stores import service as stores

BEST_MATCH_POOL = 400
SORTS = {"best_match", "price_asc", "price_desc", "nearest", "newest"}


@dataclass
class BrowseParams:
    q: str | None = None
    occasion: str | None = None
    category: str | None = None
    size: str | None = None
    colour: str | None = None
    min_price: int | None = None
    max_price: int | None = None
    sort: str = "best_match"
    cursor: str | None = None
    deliver_today: bool = False
    store_id: uuid.UUID | None = None


async def _category_ids(session: AsyncSession, category: str | None) -> list[uuid.UUID] | None:
    if not category:
        return None
    tree = await catalog.category_tree(session)
    for node in tree:
        stack = [node]
        while stack:
            current = stack.pop()
            if current.slug == category or str(current.id) == category:
                ids, todo = [], [current]
                while todo:
                    c = todo.pop()
                    ids.append(c.id)
                    todo.extend(c.children)
                return ids
            stack.extend(current.children)
    return []


def _candidates(
    rows: list[Row],
    stock: dict[uuid.UUID, list[tuple[str, str, int, int | None]]],
    popularity: dict[uuid.UUID, float] | None = None,
) -> list[Candidate]:
    return [
        Candidate(
            product_id=r.product_id,
            name=r.name,
            price=r.base_price,
            store_id=r.store_id,
            distance_m=r.distance_m,
            occasion_tags=r.occasion_tags,
            style_tags=r.style_tags,
            sizes_in_stock={s for s, _c, a, _o in stock.get(r.product_id, []) if a > 0},
            colours={c for _s, c, a, _o in stock.get(r.product_id, []) if a > 0},
            created_at=r.created_at,
            stock_confirmed_at=r.stock_confirmed_at,
            reliability=r.reliability,
            text_score=r.text_score,
            popularity=(popularity or {}).get(r.product_id, 0.0),
        )
        for r in rows
    ]


async def _popularity(product_ids: list[uuid.UUID]) -> dict[uuid.UUID, float]:
    """Hourly time-decayed popularity from the M11 job (Redis); empty before it has run."""
    try:
        from app.recommendations.popularity import scores
    except ImportError:
        return {}
    return await scores(product_ids)


async def rank_context(
    session: AsyncSession, user: CurrentUser | None, params: BrowseParams, has_origin: bool
) -> RankContext:
    prefs = await profiles.preferences(session, user.id) if user else {}
    return RankContext(
        occasion=params.occasion,
        size=params.size,
        usual_size=prefs.get("usual_size"),
        styles=prefs.get("styles", []),
        colours=prefs.get("colours", []),
        budget_min=params.min_price,
        budget_max=params.max_price or prefs.get("budget_max"),
        has_origin=has_origin,
        personalised=user is not None,
        freshness_hours=int(await get_config(session, "stock.freshness_hours")),
        at=now(),
    )


async def _summaries(
    session: AsyncSession,
    ranked: list[Ranked],
    rows: dict[uuid.UUID, Row],
    stock: dict[uuid.UUID, list[tuple[str, str, int, int | None]]],
    show_distance: bool,
    arrivals: dict[uuid.UUID, str | None],
) -> list[ProductSummary]:
    images = await repository.first_images(session, [r.candidate.product_id for r in ranked])
    out = []
    for r in ranked:
        row = rows[r.candidate.product_id]
        prices = [o or row.base_price for _s, _c, _a, o in stock.get(row.product_id, [])]
        out.append(
            ProductSummary(
                id=row.product_id,
                name=row.name,
                price=min(prices) if prices else row.base_price,
                image_url=images.get(row.product_id),
                store=StoreRef(id=row.store_id, name=row.store_name),
                distance_km=round(row.distance_m / 1000, 1)
                if show_distance and row.distance_m is not None
                else None,
                in_stock=any(a > 0 for _s, _c, a, _o in stock.get(row.product_id, [])),
                arrives=arrivals.get(row.product_id, arrivals.get(row.store_id)),
                reasons=r.reasons[:3],
            )
        )
    return out


async def _arrivals(
    session: AsyncSession, store_ids: set[uuid.UUID], origin: tuple[float, float] | None, rows: list[Row]
) -> dict[uuid.UUID, str | None]:
    """'today 5:40 pm' or 'tomorrow' per store (M11 deliver-today engine; empty before it exists)."""
    try:
        from app.recommendations.deliver_today import arrival_labels
    except ImportError:
        return {}
    return await arrival_labels(session, store_ids, origin, rows)


async def browse(
    session: AsyncSession,
    params: BrowseParams,
    user: CurrentUser | None,
    origin: tuple[float, float] | None,
    session_id: str | None,
) -> ProductPage:
    if params.sort not in SORTS:
        raise validation_error("Unknown sort", sort=f"use one of {', '.join(sorted(SORTS))}")
    filters = SearchFilters(
        q=(params.q or "").strip() or None,
        occasion=params.occasion,
        category_ids=await _category_ids(session, params.category),
        size=params.size,
        colour=params.colour,
        min_price=params.min_price,
        max_price=params.max_price,
        store_id=params.store_id,
        origin=origin or KAMPALA_CENTRE,
        radius_filter=origin is not None,
    )
    offset = offset_from(params.cursor)
    ctx = await rank_context(session, user, params, origin is not None)

    if params.sort == "best_match" or params.deliver_today:
        rows, total = await repository.search(session, filters, "best_match", 0, BEST_MATCH_POOL)
    else:
        rows, total = await repository.search(session, filters, params.sort, offset, PAGE_SIZE + 1)
    stock = await repository.stock_by_product(session, [r.product_id for r in rows])
    by_id = {r.product_id: r for r in rows}
    arrivals = await _arrivals(session, {r.store_id for r in rows}, origin, rows)

    if params.deliver_today:  # GEO-02: only items whose store can deliver today
        rows = [r for r in rows if (arrivals.get(r.product_id) or "").startswith("today")]
        total = len(rows)

    weights = await get_config(session, "ranking.weights")
    popularity = await _popularity([r.product_id for r in rows])
    if params.sort == "best_match":
        ranked = rank(_candidates(rows, stock, popularity), ctx, weights)
        page = ranked[offset : offset + PAGE_SIZE + 1]
    else:
        reasoned = {
            r.candidate.product_id: r for r in rank(_candidates(rows, stock, popularity), ctx, weights)
        }
        page_rows = rows[offset : offset + PAGE_SIZE + 1] if params.deliver_today else rows
        page = [reasoned[r.product_id] for r in page_rows]
    has_more = len(page) > PAGE_SIZE
    page = page[:PAGE_SIZE]
    items = await _summaries(session, page, by_id, stock, origin is not None, arrivals)

    await log_event(
        session,
        user,
        session_id,
        "search" if filters.q else "browse",
        None,
        None,
        {
            "q": filters.q,
            "occasion": params.occasion,
            "size": params.size,
            "sort": params.sort,
            "category": params.category,
            "results": total,
            "shown": [str(i.id) for i in items],
            "offset": offset,
        },
    )
    return ProductPage(
        items=items, next_cursor=next_offset_cursor(offset, len(items), has_more), total_estimate=total
    )


async def recommended(
    session: AsyncSession,
    user: CurrentUser | None,
    origin: tuple[float, float] | None,
    occasion: str | None,
    budget_max: int | None,
    size: str | None,
    deliver_today: bool,
    limit: int = 20,
) -> list[ProductSummary]:
    """Feed used by GET /recommendations and POST /recommendations/occasion (M11)."""
    params = BrowseParams(occasion=occasion, max_price=budget_max, size=size, deliver_today=deliver_today)
    page = await browse(session, params, user, origin, None)
    return page.items[:limit]


async def detail(
    session: AsyncSession,
    product_id: uuid.UUID,
    user: CurrentUser | None,
    origin: tuple[float, float] | None,
    session_id: str | None,
) -> ProductDetail:
    found = await repository.product_with_store(session, product_id)
    if found is None:
        raise NotFound("Product")
    product, store = found
    if product.status != "active" or store.status != "active":  # hidden and pending never appear
        raise NotFound("Product")
    distance = await repository.distance_to_store(session, store.id, origin) if origin else None
    variants = [v for v in product.variants if v.active]
    row = Row(
        product.id,
        product.name,
        product.base_price,
        store.id,
        store.name,
        list(product.occasion_tags),
        list(product.style_tags),
        product.created_at,
        product.stock_confirmed_at,
        store.reliability_score if store.reliability_score is not None else 100,
        distance,
        0.0,
    )
    stock = {product.id: [(v.size, v.colour, v.available, v.price_override) for v in variants]}
    ctx = await rank_context(session, user, BrowseParams(), origin is not None)
    ranked = rank(
        _candidates([row], stock, await _popularity([product.id])),
        ctx,
        await get_config(session, "ranking.weights"),
    )
    arrivals = await _arrivals(session, {store.id}, origin, [row])
    arrives_by: datetime | None = None
    try:
        from app.recommendations.deliver_today import promise_for_store

        promise = await promise_for_store(session, store.id, origin)
        arrives_by = promise.arrives_by if promise else None
    except ImportError:
        pass
    await log_event(session, user, session_id, "view", "product", product.id, {"store_id": str(store.id)})
    return ProductDetail(
        id=product.id,
        name=product.name,
        price=catalog.display_price(product),
        image_url=catalog.first_image(product),
        store=StoreRef(id=store.id, name=store.name),
        distance_km=round(distance / 1000, 1) if distance is not None else None,
        in_stock=catalog.in_stock(product),
        arrives=arrivals.get(product.id, arrivals.get(store.id)),
        reasons=ranked[0].reasons if ranked else [],
        description=product.description,
        images=[
            ImageOut(id=i.id, url=i.url, alt_text=i.alt_text, sort_order=i.sort_order) for i in product.images
        ],
        style_tags=list(product.style_tags),
        occasion_tags=list(product.occasion_tags),
        variants=[
            VariantOut(
                id=v.id,
                sku=None,
                size=v.size,
                colour=v.colour,
                price_override=v.price_override,
                price=catalog.variant_price(product, v),
                stock_quantity=v.available,
                reserved_quantity=0,
                available=v.available,
                active=v.active,
            )
            for v in variants
        ],
        status=product.status,
        category_id=product.category_id,
        attributes=product.attributes,
        arrives_by=arrives_by,
        reliability_score=row.reliability,
    )


# ------------------------------------------------------------------ favourites


async def list_favorites(
    session: AsyncSession, user: CurrentUser, origin: tuple[float, float] | None
) -> list[FavoriteOut]:
    favs = await repository.favorites(session, user.id)
    product_ids = [f.target_id for f in favs if f.target_type == "product"]
    products: dict[uuid.UUID, ProductSummary] = {}
    if product_ids:
        filters = SearchFilters(product_ids=product_ids, origin=origin or KAMPALA_CENTRE, radius_filter=False)
        rows, _ = await repository.search(session, filters, "newest", 0, len(product_ids))
        stock = await repository.stock_by_product(session, [r.product_id for r in rows])
        ranked = [Ranked(c, 0, []) for c in _candidates(rows, stock)]
        summaries = await _summaries(
            session, ranked, {r.product_id: r for r in rows}, stock, origin is not None, {}
        )
        products = {s.id: s for s in summaries}
    store_ids = [f.target_id for f in favs if f.target_type == "store"]
    store_map = await stores.get_many(session, store_ids) if store_ids else {}
    out = []
    for f in favs:
        if f.target_type == "product" and f.target_id in products:
            out.append(
                FavoriteOut(
                    target_type="product",
                    target_id=f.target_id,
                    created_at=f.created_at,
                    product=products[f.target_id],
                )
            )
        elif (
            f.target_type == "store"
            and f.target_id in store_map
            and store_map[f.target_id].status == "active"
        ):
            s = store_map[f.target_id]
            out.append(
                FavoriteOut(
                    target_type="store",
                    target_id=f.target_id,
                    created_at=f.created_at,
                    store=StoreRef(id=s.id, name=s.name),
                )
            )
    return out


async def add_favorite(
    session: AsyncSession, user: CurrentUser, body: FavoriteInput, session_id: str | None
) -> None:
    exists = (
        await repository.product_exists(session, body.target_id)
        if body.target_type == "product"
        else await repository.store_exists(session, body.target_id)
    )
    if not exists:
        raise NotFound("Item")
    if await repository.get_favorite(session, user.id, body.target_type, body.target_id) is None:
        await repository.add(
            session, Favorite(customer_id=user.id, target_type=body.target_type, target_id=body.target_id)
        )
        await log_event(
            session, user, session_id, "favourite", body.target_type, body.target_id, None, flush_only=True
        )
    await commit(session)


async def remove_favorite(
    session: AsyncSession, user: CurrentUser, target_type: str, target_id: uuid.UUID, session_id: str | None
) -> None:
    await repository.delete_favorite(session, user.id, target_type, target_id)
    await log_event(session, user, session_id, "unfavourite", target_type, target_id, None, flush_only=True)
    await commit(session)


# ------------------------------------------------------------------ interaction events


async def log_event(
    session: AsyncSession,
    user: CurrentUser | None,
    session_id: str | None,
    event_type: str,
    target_type: str | None,
    target_id: uuid.UUID | None,
    meta: dict[str, Any] | None,
    *,
    flush_only: bool = False,
) -> None:
    """Interaction data for ranking and later learning-to-rank (SDD §16.4)."""
    session.add(
        InteractionEvent(
            user_id=user.id if user else None,
            session_id=(session_id or "")[:64] or None,
            event_type=event_type,
            target_type=target_type,
            target_id=target_id,
            meta=meta,
            position=(meta or {}).get("position") if isinstance((meta or {}).get("position"), int) else None,
            created_at=now(),
        )
    )
    if not flush_only:
        await commit(session)


async def record_event(
    session: AsyncSession,
    user_id: uuid.UUID | None,
    event_type: str,
    target_type: str | None,
    target_id: uuid.UUID | None,
    meta: dict[str, Any] | None = None,
) -> None:
    """For other modules (cart, orders, delivery): adds the event to the caller's transaction."""
    session.add(
        InteractionEvent(
            user_id=user_id,
            event_type=event_type,
            target_type=target_type,
            target_id=target_id,
            meta=meta,
            created_at=now(),
        )
    )


async def popularity_inputs(session: AsyncSession, days: int = 30) -> list[tuple[uuid.UUID, str, datetime]]:
    return await repository.event_counts(
        session, now() - timedelta(days=days), ["view", "favourite", "add_to_cart", "purchase", "click"]
    )


async def prune_events(session: AsyncSession, days: int = 548) -> int:
    count = await repository.prune_events(session, now() - timedelta(days=days))
    await commit(session)
    return count
