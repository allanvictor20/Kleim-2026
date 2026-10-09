"""M5: place order, seller actions, cancellation, expiry, idempotency, ownership, last-unit concurrency."""

import asyncio
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.models import ProductVariant
from app.core import clock
from app.identity.service import CurrentUser
from app.orders.service import PlaceOrderInput, expire_unanswered, place_order
from tests.factories import address_body, auth, make_user
from tests.factories_catalog import variant
from tests.factories_orders import customer_with_bag, make_shop, place

pytestmark = pytest.mark.db


async def stock_of(session: AsyncSession, variant_id: uuid.UUID) -> tuple[int, int]:
    session.expire_all()
    v = await session.scalar(select(ProductVariant).where(ProductVariant.id == variant_id))
    assert v is not None
    return v.stock_quantity, v.reserved_quantity


async def test_cod_order_through_ready(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    r = await place(client, h, addr)
    assert r.status_code == 201, r.text
    order = r.json()
    assert order["status"] == "PENDING_SELLER" and len(order["code"]) == 6
    assert not set(order["code"]) & set("01OI")
    v = variant(shop.product, "M", "red")
    assert await stock_of(session, v.id) == (3, 1)  # reserved, not yet removed

    queue = (await client.get("/api/v1/seller/orders?group=needs_action", headers=shop.seller_h)).json()
    assert [o["id"] for o in queue["items"]] == [order["id"]]
    accepted = await client.post(f"/api/v1/seller/orders/{order['id']}/accept", headers=shop.seller_h)
    assert accepted.json()["status"] == "PREPARING"
    ready = await client.post(f"/api/v1/seller/orders/{order['id']}/ready", headers=shop.seller_h)
    assert ready.json()["status"] == "READY_FOR_PICKUP"
    detail = (await client.get(f"/api/v1/orders/{order['id']}", headers=h)).json()
    assert [e["to_status"] for e in detail["history"]] == [
        "PENDING_SELLER",
        "ACCEPTED",
        "CONFIRMED",
        "PREPARING",
        "READY_FOR_PICKUP",
    ]
    assert detail["address"]["landmark"]
    seller_view = (await client.get(f"/api/v1/orders/{order['id']}", headers=shop.seller_h)).json()
    assert seller_view["address"] == {
        "label": None,
        "area": "Wandegeya",
        "landmark": None,
        "notes": None,
        "lat": None,
        "lng": None,
        "contact_phone": None,
    }


async def test_idempotent_replay(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    key = str(uuid.uuid4())
    first = await place(client, h, addr, key=key)
    second = await place(client, h, addr, key=key)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert (
        await client.post(
            "/api/v1/orders",
            json={"address_id": addr, "payment_method": "cod", "try_at_door": True},
            headers=h,
        )
    ).status_code == 422


async def test_price_changed_blocks_order(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    r = await place(client, h, addr, expected_total=1000)
    assert r.status_code == 409 and r.json()["error"]["code"] == "PRICE_CHANGED"


async def test_customer_cancel_only_before_acceptance(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    order = (await place(client, h, addr)).json()
    v = variant(shop.product, "M", "red")
    r = await client.post(f"/api/v1/orders/{order['id']}/cancel", headers=h)
    assert r.json()["status"] == "CANCELLED_BY_CUSTOMER"
    assert await stock_of(session, v.id) == (3, 0)

    h2, addr2 = await customer_with_bag(client, session, shop)
    order2 = (await place(client, h2, addr2)).json()
    await client.post(f"/api/v1/seller/orders/{order2['id']}/accept", headers=shop.seller_h)
    late = await client.post(f"/api/v1/orders/{order2['id']}/cancel", headers=h2)
    assert late.status_code == 409 and late.json()["error"]["code"] == "INVALID_TRANSITION"


async def test_reject_releases_stock(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop, qty=2)
    order = (await place(client, h, addr)).json()
    r = await client.post(
        f"/api/v1/seller/orders/{order['id']}/reject", json={"reason": "out_of_stock"}, headers=shop.seller_h
    )
    assert r.json()["status"] == "REJECTED"
    assert await stock_of(session, variant(shop.product, "M", "red").id) == (3, 0)


async def test_expiry_job_releases_stock(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    order = (await place(client, h, addr)).json()
    clock.set_now(clock.now() + timedelta(minutes=11))
    assert await expire_unanswered(session) == 1
    detail = (await client.get(f"/api/v1/orders/{order['id']}", headers=h)).json()
    assert detail["status"] == "EXPIRED"
    assert await stock_of(session, variant(shop.product, "M", "red").id) == (3, 0)
    late = await client.post(f"/api/v1/seller/orders/{order['id']}/accept", headers=shop.seller_h)
    assert late.status_code == 409


async def test_accept_after_deadline_expires(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    order = (await place(client, h, addr)).json()
    clock.set_now(clock.now() + timedelta(minutes=10, seconds=5))
    r = await client.post(f"/api/v1/seller/orders/{order['id']}/accept", headers=shop.seller_h)
    assert r.json()["error"]["code"] == "SELLER_DEADLINE_PASSED"


async def test_seller_cannot_act_on_another_store(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    other = await make_shop(session, name="Other Shop")
    h, addr = await customer_with_bag(client, session, shop)
    order = (await place(client, h, addr)).json()
    r = await client.post(f"/api/v1/seller/orders/{order['id']}/accept", headers=other.seller_h)
    assert r.status_code == 403
    stranger = await make_user(session, "customer")
    assert (await client.get(f"/api/v1/orders/{order['id']}", headers=auth(stranger))).status_code == 404
    assert (await client.post(f"/api/v1/seller/orders/{order['id']}/accept", headers=h)).status_code == 403


async def test_last_unit_concurrency(client, session, db) -> None:  # type: ignore[no-untyped-def]
    """Twenty parallel checkouts for the last unit: exactly one succeeds (SDD §24)."""
    shop = await make_shop(session, stock={("M", "red"): 1})
    customers = []
    for _ in range(20):
        user = await make_user(session, "customer")
        h = auth(user)
        addr = (
            await client.post(
                "/api/v1/me/addresses", json=address_body(location={"lat": 0.32, "lng": 32.59}), headers=h
            )
        ).json()
        v = variant(shop.product, "M", "red")
        await client.post("/api/v1/cart/items", json={"variant_id": str(v.id), "quantity": 1}, headers=h)
        customers.append((user, uuid.UUID(addr["id"])))

    async def attempt(user, address_id) -> str:  # type: ignore[no-untyped-def]
        async with AsyncSession(db, expire_on_commit=False) as s:
            try:
                await place_order(
                    s,
                    CurrentUser(user.id, user.phone, {"customer": "approved"}),
                    PlaceOrderInput(address_id, "cod", True, None, None, str(uuid.uuid4())),
                )
                return "ok"
            except Exception as exc:  # noqa: BLE001
                return getattr(exc, "code", type(exc).__name__)

    results = await asyncio.gather(*(attempt(u, a) for u, a in customers))
    assert results.count("ok") == 1
    assert set(results) - {"ok"} == {"OUT_OF_STOCK"}
    assert await stock_of(session, variant(shop.product, "M", "red").id) == (1, 1)


async def test_analytics(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    order = (await place(client, h, addr)).json()
    await client.post(f"/api/v1/seller/orders/{order['id']}/accept", headers=shop.seller_h)
    a = (await client.get("/api/v1/seller/analytics?period=day", headers=shop.seller_h)).json()
    assert a["orders_count"] == 1 and a["sales_total"] == 145000 and a["acceptance_rate"] == 1.0
    assert a["best_sellers"][0]["units"] == 1
