"""Products, images, variants and stock (SEL-02, SEL-03, SEL-06 low stock, ORD-01 reservations).

Stock lives on variants only; available = stock_quantity − reserved_quantity (SDD §11.1). Other
modules change stock only through ``reserve_lines`` / ``release_lines`` / ``commit_lines`` /
``restock_lines``.
"""

from __future__ import annotations

import csv
import io
import uuid
from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit
from app.catalog import repository
from app.catalog.models import Product, ProductImage, ProductVariant
from app.catalog.schemas import (
    CategoryOut,
    ImageInput,
    ImageOut,
    ImportResult,
    ProductCreate,
    ProductPatch,
    SellerProduct,
    SellerProductPage,
    StoreRef,
    Tag,
    TagsOut,
    VariantInput,
    VariantOut,
)
from app.catalog.vocab import OCCASION_KEYS, OCCASIONS, STYLE_KEYS, STYLES
from app.core.clock import now
from app.core.db import commit
from app.core.errors import DomainError, Forbidden, NotFound, validation_error
from app.core.events import bus
from app.core.pagination import PAGE_SIZE, next_offset_cursor, offset_from
from app.identity.service import CurrentUser
from app.integrations.storage import LocalStorage, UploadRejected, get_storage
from app.stores import service as stores

MAX_IMAGES = 4
LOW_STOCK = 2


# ------------------------------------------------------------------ data for other modules


@dataclass(frozen=True)
class VariantInfo:
    variant_id: uuid.UUID
    product_id: uuid.UUID
    store_id: uuid.UUID
    product_name: str
    size: str
    colour: str
    unit_price: int
    available: int
    purchasable: bool
    image_url: str | None
    category_id: uuid.UUID | None


def variant_price(product: Product, variant: ProductVariant) -> int:
    return variant.price_override or product.base_price


def display_price(product: Product) -> int:
    prices = [variant_price(product, v) for v in product.variants if v.active]
    return min(prices) if prices else product.base_price


def first_image(product: Product) -> str | None:
    return product.images[0].url if product.images else None


def in_stock(product: Product) -> bool:
    return any(v.active and v.available > 0 for v in product.variants)


async def variant_infos(
    session: AsyncSession, variant_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, VariantInfo]:
    variants = await repository.get_variants(session, list(set(variant_ids)))
    products = {
        p.id: p for p in await repository.get_products(session, list({v.product_id for v in variants}))
    }
    out: dict[uuid.UUID, VariantInfo] = {}
    for v in variants:
        p = products[v.product_id]
        await session.refresh(v)  # always read fresh stock
        out[v.id] = VariantInfo(
            variant_id=v.id,
            product_id=p.id,
            store_id=p.store_id,
            product_name=p.name,
            size=v.size,
            colour=v.colour,
            unit_price=variant_price(p, v),
            available=v.available,
            purchasable=v.active and p.status == "active",
            image_url=first_image(p),
            category_id=p.category_id,
        )
    return out


async def variant_info(session: AsyncSession, variant_id: uuid.UUID) -> VariantInfo:
    info = (await variant_infos(session, [variant_id])).get(variant_id)
    if info is None:
        raise NotFound("Item")
    return info


async def category_slugs(session: AsyncSession) -> dict[uuid.UUID, str]:
    return {c.id: c.slug for c in await repository.categories(session)}


async def reserve_lines(session: AsyncSession, lines: list[tuple[uuid.UUID, int]]) -> None:
    """Reserve every line or raise OUT_OF_STOCK; the caller's transaction rolls back (ORD-03)."""
    for variant_id, qty in sorted(lines, key=lambda line: str(line[0])):  # fixed order avoids deadlocks
        if not await repository.reserve(session, variant_id, qty):
            raise DomainError(
                "OUT_OF_STOCK", "Selected size is no longer available", {"variant_id": str(variant_id)}
            )


async def release_lines(session: AsyncSession, lines: list[tuple[uuid.UUID, int]]) -> None:
    for variant_id, qty in lines:
        await repository.release(session, variant_id, qty)


async def commit_lines(session: AsyncSession, lines: list[tuple[uuid.UUID, int]]) -> None:
    for variant_id, qty in lines:
        await repository.commit_reserved(session, variant_id, qty)


async def restock_lines(session: AsyncSession, lines: list[tuple[uuid.UUID, int]]) -> None:
    for variant_id, qty in lines:
        await repository.restock(session, variant_id, qty)


# ------------------------------------------------------------------ vocabularies


def tags() -> TagsOut:
    return TagsOut(
        occasions=[Tag(key=k, label=v) for k, v in OCCASIONS], styles=[Tag(key=k, label=v) for k, v in STYLES]
    )


async def category_tree(session: AsyncSession) -> list[CategoryOut]:
    rows = await repository.categories(session)
    nodes = {c.id: CategoryOut(id=c.id, name=c.name, slug=c.slug, children=[]) for c in rows}
    roots: list[CategoryOut] = []
    for c in rows:
        if c.parent_id and c.parent_id in nodes:
            nodes[c.parent_id].children.append(nodes[c.id])
        else:
            roots.append(nodes[c.id])
    return roots


async def category_id_for(session: AsyncSession, slug_or_id: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(slug_or_id)
    except ValueError:
        cat = await repository.category_by_slug(session, slug_or_id)
        return cat.id if cat else None


# ------------------------------------------------------------------ output


def variant_out(product: Product, v: ProductVariant) -> VariantOut:
    return VariantOut(
        id=v.id,
        sku=v.sku,
        size=v.size,
        colour=v.colour,
        price_override=v.price_override,
        price=variant_price(product, v),
        stock_quantity=v.stock_quantity,
        reserved_quantity=v.reserved_quantity,
        available=v.available,
        active=v.active,
    )


def seller_product(product: Product, store_name: str) -> SellerProduct:
    variants = [variant_out(product, v) for v in product.variants]
    return SellerProduct(
        id=product.id,
        name=product.name,
        price=display_price(product),
        image_url=first_image(product),
        store=StoreRef(id=product.store_id, name=store_name),
        in_stock=in_stock(product),
        description=product.description,
        images=[
            ImageOut(id=i.id, url=i.url, alt_text=i.alt_text, sort_order=i.sort_order) for i in product.images
        ],
        style_tags=list(product.style_tags or []),
        occasion_tags=list(product.occasion_tags or []),
        variants=variants,
        status=product.status,
        category_id=product.category_id,
        attributes=product.attributes,
        base_price=product.base_price,
        stock_confirmed_at=product.stock_confirmed_at,
        low_stock=any(v.active and v.available <= LOW_STOCK for v in product.variants),
        created_at=product.created_at,
    )


# ------------------------------------------------------------------ seller actions


def _clean_tags(values: Iterable[str], allowed: set[str], field: str) -> list[str]:
    cleaned = []
    for raw in values:
        tag = raw.strip().lower()
        if tag not in allowed:
            raise validation_error("Use tags from the Kleim list", **{field: f"unknown tag {raw!r}"})
        if tag not in cleaned:
            cleaned.append(tag)
    return cleaned


async def _owned_product(session: AsyncSession, user: CurrentUser, product_id: uuid.UUID) -> Product:
    product = await repository.get_product(session, product_id)
    if product is None or product.status == "removed":
        raise NotFound("Product")
    if product.store_id not in await stores.owned_store_ids(session, user.id):
        raise Forbidden("This product belongs to another store")
    return product


async def _check_publishable(session: AsyncSession, product: Product) -> None:
    """Active store, one image, one active variant and one occasion tag (M2 rule)."""
    store = await stores.get_data(session, product.store_id)
    if store.status != "active":
        raise DomainError(
            "STORE_NOT_ACTIVE", "Your store is waiting for approval before products can go live"
        )
    missing = []
    if not product.images:
        missing.append("image")
    if not any(v.active for v in product.variants):
        missing.append("variant")
    if not product.occasion_tags:
        missing.append("occasion_tag")
    if missing:
        raise DomainError(
            "PRODUCT_NOT_PUBLISHABLE", "Add the missing details before publishing", {"missing": missing}
        )


def _apply_variants(product: Product, inputs: list[VariantInput], *, deactivate_missing: bool) -> None:
    by_key = {(v.size, v.colour): v for v in product.variants}
    seen = set()
    for vi in inputs:
        key = (vi.size, vi.colour)
        if key in seen:
            raise validation_error(
                "Each size and colour appears once", variants=f"duplicate {vi.size}/{vi.colour}"
            )
        seen.add(key)
        existing = by_key.get(key)
        if existing:
            if vi.stock_quantity < existing.reserved_quantity:
                raise DomainError(
                    "STOCK_BELOW_RESERVED",
                    f"{vi.size} {vi.colour} has {existing.reserved_quantity} reserved in open orders",
                    {"variant_id": str(existing.id), "reserved": existing.reserved_quantity},
                )
            existing.sku, existing.price_override = vi.sku, vi.price_override
            existing.stock_quantity, existing.active = vi.stock_quantity, True
        else:
            product.variants.append(
                ProductVariant(
                    sku=vi.sku,
                    size=vi.size,
                    colour=vi.colour,
                    price_override=vi.price_override,
                    stock_quantity=vi.stock_quantity,
                    reserved_quantity=0,
                    active=True,
                )
            )
    if deactivate_missing:
        for key, v in by_key.items():
            if key not in seen:
                v.active = False


async def create_product(session: AsyncSession, user: CurrentUser, body: ProductCreate) -> Product:
    if body.store_id:
        store = await stores.require_owned(session, user, body.store_id)
    else:
        store = await stores.default_store_for(session, user)
    if body.category_id and await repository.get_category(session, body.category_id) is None:
        raise validation_error("Unknown category", category_id="not found")
    product = Product(
        store_id=store.id,
        category_id=body.category_id,
        name=body.name.strip(),
        description=body.description,
        base_price=body.base_price,
        style_tags=_clean_tags(body.style_tags, STYLE_KEYS, "style_tags"),
        occasion_tags=_clean_tags(body.occasion_tags, OCCASION_KEYS, "occasion_tags"),
        attributes=body.attributes,
        status="draft",
        stock_confirmed_at=now(),
        images=[],
        variants=[],
    )
    _apply_variants(product, body.variants, deactivate_missing=False)
    await repository.add(session, product)
    if body.status == "active":
        await _check_publishable(session, product)
        product.status = "active"
    await bus.publish(session, "product.created", {"product_id": str(product.id), "store_id": str(store.id)})
    await commit(session)
    await session.refresh(product)
    return product


async def update_product(
    session: AsyncSession, user: CurrentUser, product_id: uuid.UUID, body: ProductPatch
) -> Product:
    product = await _owned_product(session, user, product_id)
    data = body.model_dump(exclude_unset=True)
    for key in ("name", "description", "base_price", "attributes", "category_id"):
        if key in data and (data[key] is not None or key in ("description", "attributes", "category_id")):
            setattr(product, key, data[key])
    if body.style_tags is not None:
        product.style_tags = _clean_tags(body.style_tags, STYLE_KEYS, "style_tags")
    if body.occasion_tags is not None:
        product.occasion_tags = _clean_tags(body.occasion_tags, OCCASION_KEYS, "occasion_tags")
    if body.variants is not None:
        _apply_variants(product, body.variants, deactivate_missing=True)
    await session.flush()
    if body.status and body.status != product.status:
        if body.status == "active":
            await _check_publishable(session, product)
        product.status = body.status
    elif product.status == "active":
        await _check_publishable(session, product)  # edits cannot break a live listing
    await bus.publish(
        session, "product.updated", {"product_id": str(product.id), "store_id": str(product.store_id)}
    )
    await commit(session)
    await session.refresh(product)
    return product


async def list_seller_products(
    session: AsyncSession,
    user: CurrentUser,
    status: str | None,
    cursor: str | None,
    store_id: uuid.UUID | None,
) -> SellerProductPage:
    owned = await stores.owned_store_ids(session, user.id)
    if store_id:
        if store_id not in owned:
            raise Forbidden("This is not your store")
        owned = [store_id]
    offset = offset_from(cursor)
    rows = list(await repository.products_for_stores(session, owned, status, offset, PAGE_SIZE + 1))
    has_more = len(rows) > PAGE_SIZE
    rows = rows[:PAGE_SIZE]
    names = {s: d.name for s, d in (await stores.get_many(session, list({p.store_id for p in rows}))).items()}
    return SellerProductPage(
        items=[seller_product(p, names.get(p.store_id, "")) for p in rows],
        next_cursor=next_offset_cursor(offset, len(rows), has_more),
    )


async def seller_product_detail(
    session: AsyncSession, user: CurrentUser, product_id: uuid.UUID
) -> SellerProduct:
    product = await _owned_product(session, user, product_id)
    store = await stores.get_data(session, product.store_id)
    return seller_product(product, store.name)


async def add_image(
    session: AsyncSession, user: CurrentUser, product_id: uuid.UUID, body: ImageInput
) -> Product:
    product = await _owned_product(session, user, product_id)
    if len(product.images) >= MAX_IMAGES:
        raise validation_error("A product can have up to 4 photos", url="remove a photo first")
    if not body.url.startswith(("https://", "http://")):
        raise validation_error("Image URL must come from the upload", url="invalid")
    product.images.append(
        ProductImage(
            url=body.url,
            alt_text=body.alt_text or product.name,
            sort_order=body.sort_order if body.sort_order is not None else len(product.images),
        )
    )
    await commit(session)
    await session.refresh(product)
    return product


async def remove_image(
    session: AsyncSession, user: CurrentUser, product_id: uuid.UUID, image_id: uuid.UUID
) -> Product:
    product = await _owned_product(session, user, product_id)
    image = next((i for i in product.images if i.id == image_id), None)
    if image is None:
        raise NotFound("Image")
    product.images.remove(image)
    await session.flush()
    if product.status == "active" and not product.images:
        raise DomainError(
            "PRODUCT_NOT_PUBLISHABLE", "A live product needs at least one photo", {"missing": ["image"]}
        )
    await commit(session)
    await session.refresh(product)
    return product


async def set_stock(session: AsyncSession, user: CurrentUser, variant_id: uuid.UUID, qty: int) -> VariantOut:
    variant = await repository.lock_variant(session, variant_id)
    if variant is None:
        raise NotFound("Variant")
    product = await _owned_product(session, user, variant.product_id)
    if qty < variant.reserved_quantity:
        raise DomainError(
            "STOCK_BELOW_RESERVED",
            f"{variant.reserved_quantity} are reserved in open orders. "
            f"Choose {variant.reserved_quantity} or more.",
            {"reserved": variant.reserved_quantity},
        )
    before = variant.stock_quantity
    variant.stock_quantity = qty
    product.stock_confirmed_at = now()  # an explicit stock edit confirms the listing (SEL-09)
    await bus.publish(
        session,
        "stock.updated",
        {"variant_id": str(variant.id), "product_id": str(product.id), "before": before, "after": qty},
    )
    await commit(session)
    await session.refresh(variant)
    return variant_out(product, variant)


async def confirm_stock(
    session: AsyncSession, user: CurrentUser, product_ids: list[uuid.UUID] | None, store_id: uuid.UUID | None
) -> int:
    """Seller confirms today's stock (SEL-09); unconfirmed listings are down-ranked."""
    owned = await stores.owned_store_ids(session, user.id)
    if store_id:
        if store_id not in owned:
            raise Forbidden("This is not your store")
        owned = [store_id]
    ids = await repository.active_product_ids_for_stores(session, owned)
    if product_ids is not None:
        ids = [i for i in ids if i in set(product_ids)]
    count = await repository.confirm_stock(session, ids, now())
    await commit(session)
    return count


async def stores_needing_stock_confirmation(session: AsyncSession, older_than_hours: int) -> list[uuid.UUID]:
    from datetime import timedelta

    return await repository.stores_with_unconfirmed_stock(session, now() - timedelta(hours=older_than_hours))


# ------------------------------------------------------------------ uploads


async def sign_upload(session: AsyncSession, user: CurrentUser) -> dict[str, Any]:
    store_ids = await stores.owned_store_ids(session, user.id)
    folder = f"stores/{store_ids[0]}" if store_ids else f"users/{user.id}"
    return get_storage().sign_upload(folder)


def save_local_upload(key: str, expires: int, token: str, content_type: str, data: bytes) -> str:
    storage = get_storage()
    if not isinstance(storage, LocalStorage):
        raise Forbidden("Uploads go directly to the image service")
    if not storage.check_token(key, expires, token) or ".." in key:
        raise Forbidden("This upload link has expired. Try again.")
    try:
        return storage.save(key, content_type, data)
    except UploadRejected as exc:
        raise validation_error(str(exc), file=str(exc)) from exc


# ------------------------------------------------------------------ CSV import


CSV_COLUMNS = ["name", "category", "price", "size", "colour", "quantity", "tags"]


async def import_csv(
    session: AsyncSession, user: CurrentUser, content: bytes, store_id: uuid.UUID | None
) -> ImportResult:
    """All-or-nothing: any row error rejects the file and nothing is written (M2 rule)."""
    store = await (
        stores.require_owned(session, user, store_id) if store_id else stores.default_store_for(session, user)
    )
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise validation_error("Save the file as CSV (UTF-8)", file="not UTF-8") from exc
    reader = csv.DictReader(io.StringIO(text))
    header = [h.strip().lower() for h in (reader.fieldnames or [])]
    if [c for c in CSV_COLUMNS if c not in header]:
        raise DomainError(
            "VALIDATION_ERROR",
            "The file needs the columns: " + ", ".join(CSV_COLUMNS),
            {"columns": CSV_COLUMNS},
        )
    errors: list[dict[str, Any]] = []
    grouped: OrderedDict[tuple[str, str, int], dict[str, Any]] = OrderedDict()
    for index, raw in enumerate(reader, start=2):  # row 1 is the header
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
        problems = []
        name = row.get("name", "")
        if len(name) < 2:
            problems.append("name is required")
        category_id = (
            await category_id_for(session, row.get("category", "").lower()) if row.get("category") else None
        )
        if row.get("category") and category_id is None:
            problems.append(f"unknown category {row['category']!r}")
        try:
            price = int(row.get("price", "").replace(",", ""))
            if price < 500:
                problems.append("price must be at least 500")
        except ValueError:
            price = 0
            problems.append("price must be a whole number of UGX")
        try:
            qty = int(row.get("quantity", ""))
            if qty < 0:
                problems.append("quantity cannot be negative")
        except ValueError:
            qty = 0
            problems.append("quantity must be a whole number")
        size, colour = row.get("size", "").upper(), row.get("colour", "").lower()
        if not size or not colour:
            problems.append("size and colour are required")
        occasions, styles = [], []
        for tag in filter(
            None, (t.strip().lower() for t in row.get("tags", "").replace(";", "|").split("|"))
        ):
            if tag in OCCASION_KEYS:
                occasions.append(tag)
            elif tag in STYLE_KEYS:
                styles.append(tag)
            else:
                problems.append(f"unknown tag {tag!r}")
        if problems:
            errors.append({"row": index, "message": "; ".join(problems)})
            continue
        group = grouped.setdefault(
            (name.lower(), str(category_id), price),
            {
                "name": name,
                "category_id": category_id,
                "price": price,
                "occasions": [],
                "styles": [],
                "variants": {},
            },
        )
        group["occasions"] = sorted(set(group["occasions"]) | set(occasions))
        group["styles"] = sorted(set(group["styles"]) | set(styles))
        if (size, colour) in group["variants"]:
            errors.append({"row": index, "message": f"{size}/{colour} repeats an earlier row"})
        group["variants"][(size, colour)] = qty
    if not grouped and not errors:
        errors.append({"row": 1, "message": "the file has no product rows"})
    if errors:
        raise DomainError(
            "VALIDATION_ERROR", f"{len(errors)} rows need fixing. Nothing was imported.", {"rows": errors}
        )

    variants_created = 0
    for group in grouped.values():
        product = Product(
            store_id=store.id,
            category_id=group["category_id"],
            name=group["name"],
            base_price=group["price"],
            style_tags=group["styles"],
            occasion_tags=group["occasions"],
            status="draft",
            stock_confirmed_at=now(),
            images=[],
            variants=[
                ProductVariant(size=s, colour=c, stock_quantity=q, reserved_quantity=0, active=True)
                for (s, c), q in group["variants"].items()
            ],
        )
        variants_created += len(product.variants)
        session.add(product)
    await session.flush()
    await commit(session)
    return ImportResult(products_created=len(grouped), variants_created=variants_created)


# ------------------------------------------------------------------ moderation (M10)


async def moderate(
    session: AsyncSession, product_id: uuid.UUID, action: str, reason: str, actor_id: uuid.UUID
) -> Product:
    product = await repository.get_product(session, product_id)
    if product is None:
        raise NotFound("Product")
    target = {"approve": "active", "hide": "hidden", "remove": "removed"}.get(action)
    if target is None:
        raise validation_error("Unknown moderation action", action="use approve, hide or remove")
    before = {"status": product.status}
    if target == "active":
        await _check_publishable(session, product)
    product.status = target
    await record_audit(
        session,
        actor_id,
        f"product.{action}",
        "product",
        product.id,
        before,
        {"status": target, "reason": reason},
    )
    await bus.publish(
        session,
        "product.moderated",
        {
            "product_id": str(product.id),
            "store_id": str(product.store_id),
            "action": action,
            "reason": reason,
        },
    )
    await commit(session)
    return product


async def products_for_store_ids(session: AsyncSession, store_ids: list[uuid.UUID]) -> list[Product]:
    return list(await repository.products_for_stores(session, store_ids, None, 0, 10000))


async def get_product(session: AsyncSession, product_id: uuid.UUID) -> Product | None:
    return await repository.get_product(session, product_id)
