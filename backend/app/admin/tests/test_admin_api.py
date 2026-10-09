"""M10: role separation, approvals, moderation, exceptions, config for new orders only, audit."""

from datetime import timedelta

import pytest

from app.audit.service import search as audit_search
from app.core import clock
from app.orders.service import expire_unanswered
from app.stores.models import Store
from tests.factories import auth, make_user
from tests.factories_catalog import make_store
from tests.factories_orders import customer_with_bag, make_shop, place

pytestmark = pytest.mark.db


async def test_role_separation(client, session) -> None:  # type: ignore[no-untyped-def]
    support, finance, customer = (
        await make_user(session, "support"),
        await make_user(session, "finance"),
        await make_user(session, "customer"),
    )
    change = {"changes": {"delivery.base_fee": 3000}}
    assert (await client.put("/api/v1/admin/config", json=change, headers=auth(support))).status_code == 403
    assert (await client.get("/api/v1/ops/exceptions", headers=auth(finance))).status_code == 403
    assert (await client.get("/api/v1/ops/tickets", headers=auth(customer))).status_code == 403
    assert (await client.get("/api/v1/ops/exceptions", headers=auth(support))).status_code == 200
    assert (await client.get("/api/v1/admin/sellers/pending", headers=auth(support))).status_code == 403


async def test_seller_approval_activates_pending_stores(client, session) -> None:  # type: ignore[no-untyped-def]
    admin = await make_user(session, "admin")
    seller = await make_user(session, "customer", ("seller", "pending"))
    store = await make_store(session, seller, status="pending")
    queue = (await client.get("/api/v1/admin/sellers/pending", headers=auth(admin))).json()
    assert [s["user_id"] for s in queue] == [str(seller.id)]
    assert queue[0]["stores"][0]["id"] == str(store.id)

    r = await client.post(
        f"/api/v1/admin/sellers/{seller.id}/approve", json={"reason": "KYC checked"}, headers=auth(admin)
    )
    assert r.status_code == 204
    await session.refresh(store)
    assert store.status == "active"
    assert (await client.get("/api/v1/admin/sellers/pending", headers=auth(admin))).json() == []

    await client.post(
        f"/api/v1/admin/sellers/{seller.id}/suspend", json={"reason": "fraud"}, headers=auth(admin)
    )
    session.expire_all()
    assert (await session.get(Store, store.id)).status == "suspended"  # type: ignore[union-attr]
    assert await audit_search(session, action="store.suspended")


async def test_product_moderation_requires_reason(client, session) -> None:  # type: ignore[no-untyped-def]
    admin = await make_user(session, "admin")
    shop = await make_shop(session)
    url = f"/api/v1/admin/products/{shop.product.id}/moderate"
    assert (await client.post(url, json={"action": "hide"}, headers=auth(admin))).status_code == 422
    r = await client.post(url, json={"action": "hide", "reason": "blurry photos"}, headers=auth(admin))
    assert r.status_code == 200 and r.json()["status"] == "hidden"


async def test_expired_order_appears_and_dismiss_clears(client, session) -> None:  # type: ignore[no-untyped-def]
    support = await make_user(session, "support")
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    order = (await place(client, h, addr)).json()
    clock.set_now(clock.now() + timedelta(minutes=11))
    assert await expire_unanswered(session) == 1

    items = (await client.get("/api/v1/ops/exceptions", headers=auth(support))).json()
    expired = [i for i in items if i["type"] == "order_expired"]
    assert expired and expired[0]["order_id"] == order["id"]

    r = await client.post(
        "/api/v1/ops/exceptions/dismiss",
        json={"type": "order_expired", "target_id": order["id"], "note": "customer called"},
        headers=auth(support),
    )
    assert r.status_code == 204
    items = (await client.get("/api/v1/ops/exceptions", headers=auth(support))).json()
    assert not [i for i in items if i["type"] == "order_expired"]


async def test_config_change_applies_to_new_quotes_only(client, session) -> None:  # type: ignore[no-untyped-def]
    admin = await make_user(session, "admin")
    shop = await make_shop(session, stock={("M", "red"): 5})
    h, addr = await customer_with_bag(client, session, shop)
    placed = (await place(client, h, addr)).json()

    bad = await client.put(
        "/api/v1/admin/config", json={"changes": {"delivery.base_fee": -1}}, headers=auth(admin)
    )
    assert bad.status_code == 422
    past = await client.put(
        "/api/v1/admin/config",
        json={"changes": {"delivery.base_fee": 5000}, "effective_from": "2020-01-01T00:00:00Z"},
        headers=auth(admin),
    )
    assert past.status_code == 422

    r = await client.put(
        "/api/v1/admin/config",
        json={"changes": {"delivery.base_fee": 5000, "delivery.max_fee": 50000}},
        headers=auth(admin),
    )
    assert r.status_code == 200
    assert next(c for c in r.json() if c["key"] == "delivery.base_fee")["value"] == 5000
    assert await audit_search(session, action="config.update")

    h2, addr2 = await customer_with_bag(client, session, shop)
    quote = (await client.post("/api/v1/checkout/quote", json={"address_id": addr2}, headers=h2)).json()
    assert quote["delivery_fee"] >= placed["delivery_fee"] + 2500 - 500  # new base fee (rounded)
    old = (await client.get(f"/api/v1/orders/{placed['id']}", headers=h)).json()
    assert old["delivery_fee"] == placed["delivery_fee"]  # existing order unchanged


async def test_zone_editor_and_coupons(client, session) -> None:  # type: ignore[no-untyped-def]
    admin = await make_user(session, "admin")
    h = auth(admin)
    area = [{"lat": 0.30, "lng": 32.55}, {"lat": 0.30, "lng": 32.60}, {"lat": 0.35, "lng": 32.60}]
    zone = await client.post(
        "/api/v1/admin/zones", json={"name": "Ntinda", "area": area, "surcharge": 1000}, headers=h
    )
    assert zone.status_code == 201 and len(zone.json()["area"]) >= 3
    paused = await client.put(
        f"/api/v1/admin/zones/{zone.json()['id']}",
        json={"name": "Ntinda", "area": area, "surcharge": 1000, "active": False},
        headers=h,
    )
    assert paused.json()["active"] is False

    coupon = await client.post(
        "/api/v1/admin/coupons", json={"code": "PILOT10", "type": "percent", "value": 1000}, headers=h
    )
    assert coupon.status_code == 201
    off = await client.patch(
        f"/api/v1/admin/coupons/{coupon.json()['id']}", json={"active": False}, headers=h
    )
    assert off.json()["active"] is False
    log = (await client.get("/api/v1/admin/audit", params={"target_type": "coupon"}, headers=h)).json()
    assert log
