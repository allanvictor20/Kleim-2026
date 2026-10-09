"""Builders for checkout flows (M5 onward)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.models import Product
from app.identity.models import User
from app.stores.models import Store
from tests.factories import address_body, auth, make_user
from tests.factories_catalog import make_product, make_store, make_zone, variant


@dataclass
class Shop:
    seller: User
    store: Store
    product: Product
    seller_h: dict[str, str]


async def make_shop(
    session: AsyncSession, *, stock: dict[tuple[str, str], int] | None = None, **store_kw: Any
) -> Shop:
    seller = await make_user(session, "customer", "seller")
    store = await make_store(session, seller, **store_kw)
    product = await make_product(session, store, price=145000, stock=stock or {("M", "red"): 3})
    await make_zone(session)
    return Shop(seller, store, product, auth(seller))


async def customer_with_bag(
    client: httpx.AsyncClient,
    session: AsyncSession,
    shop: Shop,
    qty: int = 1,
    size: str = "M",
    colour: str = "red",
) -> tuple[dict[str, str], str]:
    customer = await make_user(session, "customer")
    h = auth(customer)
    addr = (
        await client.post(
            "/api/v1/me/addresses", json=address_body(location={"lat": 0.3200, "lng": 32.5900}), headers=h
        )
    ).json()
    v = variant(shop.product, size, colour)
    r = await client.post("/api/v1/cart/items", json={"variant_id": str(v.id), "quantity": qty}, headers=h)
    assert r.status_code == 201, r.text
    return h, addr["id"]


async def place(
    client: httpx.AsyncClient,
    h: dict[str, str],
    address_id: str,
    method: str = "cod",
    key: str | None = None,
    **extra: Any,
) -> httpx.Response:
    body = {"address_id": address_id, "payment_method": method, "try_at_door": True, **extra}
    return await client.post(
        "/api/v1/orders", json=body, headers={**h, "Idempotency-Key": key or str(uuid.uuid4())}
    )
