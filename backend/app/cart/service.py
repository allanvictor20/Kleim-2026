"""Single-store cart (CUS-04, ADR-005)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.cart import repository
from app.cart.models import Cart, CartItem
from app.cart.schemas import CartItemInput, CartItemOut, CartOut
from app.catalog import service as catalog
from app.catalog.schemas import StoreRef
from app.core.db import commit
from app.core.errors import DomainError, NotFound
from app.search.service import record_event
from app.stores import service as stores


@dataclass(frozen=True)
class CartLine:
    item_id: uuid.UUID
    variant_id: uuid.UUID
    store_id: uuid.UUID
    quantity: int
    unit_price_snapshot: int


async def active_lines(session: AsyncSession, customer_id: uuid.UUID) -> list[CartLine]:
    c = await repository.active_cart(session, customer_id)
    if c is None:
        return []
    return [CartLine(i.id, i.variant_id, c.store_id, i.quantity, i.unit_price_snapshot) for i in c.items]


async def view(session: AsyncSession, customer_id: uuid.UUID) -> CartOut:
    c = await repository.active_cart(session, customer_id)
    if c is None or not c.items:
        return CartOut()
    infos = await catalog.variant_infos(session, [i.variant_id for i in c.items])
    store = await stores.get_data(session, c.store_id)
    items = []
    for i in c.items:
        info = infos.get(i.variant_id)
        if info is None:
            continue
        items.append(
            CartItemOut(
                id=i.id,
                variant_id=i.variant_id,
                product_id=info.product_id,
                product_name=info.product_name,
                image_url=info.image_url,
                size=info.size,
                colour=info.colour,
                quantity=i.quantity,
                unit_price=info.unit_price,
                price_changed=info.unit_price != i.unit_price_snapshot,
                available=info.available if info.purchasable else 0,
            )
        )
    return CartOut(
        id=c.id,
        store=StoreRef(id=store.id, name=store.name),
        items=items,
        subtotal=sum(i.unit_price * i.quantity for i in items),
        count=sum(i.quantity for i in items),
    )


async def add_item(session: AsyncSession, customer_id: uuid.UUID, body: CartItemInput) -> CartOut:
    info = await catalog.variant_info(session, body.variant_id)
    if not info.purchasable:
        raise DomainError(
            "OUT_OF_STOCK", "This item isn’t available right now", {"variant_id": str(body.variant_id)}
        )
    store = await stores.get_data(session, info.store_id)
    if store.status != "active":
        raise DomainError("STORE_NOT_ACTIVE", "This store isn’t taking orders right now")
    c = await repository.active_cart(session, customer_id, lock=True)
    if c is not None and c.store_id != info.store_id:
        if not body.replace_cart and c.items:
            current = await stores.get_data(session, c.store_id)
            raise DomainError(
                "CART_STORE_CONFLICT",
                f"Your bag has items from {current.name}. Start a new bag to add this item.",
                {"current_store": {"id": str(current.id), "name": current.name}},
            )
        c.items.clear()
        c.store_id = info.store_id
    if c is None:
        c = await repository.add(
            session, Cart(customer_id=customer_id, store_id=info.store_id, status="active", items=[])
        )
    existing = next((i for i in c.items if i.variant_id == body.variant_id), None)
    quantity = body.quantity + (existing.quantity if existing else 0)
    if quantity > info.available:
        raise DomainError(
            "OUT_OF_STOCK",
            f"Only {info.available} left in this size",
            {"available": info.available, "variant_id": str(body.variant_id)},
        )
    if existing:
        existing.quantity = quantity
        existing.unit_price_snapshot = info.unit_price
    else:
        c.items.append(
            CartItem(variant_id=body.variant_id, quantity=quantity, unit_price_snapshot=info.unit_price)
        )
    await record_event(
        session,
        customer_id,
        "add_to_cart",
        "product",
        info.product_id,
        {"variant_id": str(body.variant_id), "quantity": body.quantity},
    )
    await commit(session)
    return await view(session, customer_id)


async def _owned_item(
    session: AsyncSession, customer_id: uuid.UUID, item_id: uuid.UUID
) -> tuple[Cart, CartItem]:
    c = await repository.active_cart(session, customer_id, lock=True)
    item = next((i for i in c.items if i.id == item_id), None) if c else None
    if c is None or item is None:
        raise NotFound("Bag item")
    return c, item


async def set_quantity(
    session: AsyncSession, customer_id: uuid.UUID, item_id: uuid.UUID, quantity: int
) -> CartOut:
    _c, item = await _owned_item(session, customer_id, item_id)
    info = await catalog.variant_info(session, item.variant_id)
    if quantity > info.available:
        raise DomainError(
            "OUT_OF_STOCK", f"Only {info.available} left in this size", {"available": info.available}
        )
    item.quantity = quantity
    await commit(session)
    return await view(session, customer_id)


async def remove_item(session: AsyncSession, customer_id: uuid.UUID, item_id: uuid.UUID) -> None:
    c, item = await _owned_item(session, customer_id, item_id)
    c.items.remove(item)
    await record_event(
        session, customer_id, "remove_from_cart", None, None, {"variant_id": str(item.variant_id)}
    )
    await commit(session)


async def clear(session: AsyncSession, customer_id: uuid.UUID) -> None:
    c = await repository.active_cart(session, customer_id, lock=True)
    if c is not None:
        c.items.clear()
        await commit(session)


async def mark_ordered(session: AsyncSession, customer_id: uuid.UUID) -> None:
    """Called inside the place_order transaction."""
    c = await repository.active_cart(session, customer_id, lock=True)
    if c is not None:
        c.status = "ordered"
