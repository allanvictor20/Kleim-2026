"""M7: dispatch, offers, codes and lockout, try-at-door, failure, returns, ops assignment, ownership."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.catalog.models import ProductVariant
from app.core import clock
from app.core.geo import point_wkt
from app.delivery import codes
from app.delivery.models import Delivery, RiderProfile
from app.delivery.service import expire_offers
from tests.factories import auth, make_user
from tests.factories_catalog import variant
from tests.factories_orders import customer_with_bag, make_shop, place

pytestmark = pytest.mark.db


async def make_rider(session, lat=0.3140, lng=32.5815):  # type: ignore[no-untyped-def]
    rider = await make_user(session, "rider")
    session.add(
        RiderProfile(
            user_id=rider.id,
            availability_status="online",
            cash_limit=500000,
            id_verified=True,
            current_location=point_wkt(lat, lng),
            last_location_at=clock.now(),
        )
    )
    await session.commit()
    return rider, auth(rider)


async def ready_order(client, session, *, stock=None, qty=1):  # type: ignore[no-untyped-def]
    shop = await make_shop(session, stock=stock or {("M", "red"): 3, ("L", "red"): 2})
    h, addr = await customer_with_bag(client, session, shop, qty=qty)
    order = (await place(client, h, addr)).json()
    await client.post(f"/api/v1/seller/orders/{order['id']}/accept", headers=shop.seller_h)
    return shop, h, order


async def delivery_of(session, order_id):  # type: ignore[no-untyped-def]
    session.expire_all()
    return await session.scalar(select(Delivery).where(Delivery.order_id == order_id))


async def test_full_delivery_with_both_codes(client, session) -> None:  # type: ignore[no-untyped-def]
    rider, rh = await make_rider(session)
    shop, h, order = await ready_order(client, session)
    await client.post(f"/api/v1/seller/orders/{order['id']}/ready", headers=shop.seller_h)
    jobs = (await client.get("/api/v1/rider/deliveries", headers=rh)).json()
    offer = jobs["offer"]
    assert offer and offer["earning"] == 4800 * 0 + offer["fee"] * 8 // 10
    did = offer["id"]
    assert (await client.post(f"/api/v1/rider/deliveries/{did}/accept", headers=rh)).json()[
        "status"
    ] == "ACCEPTED"
    await client.post(f"/api/v1/rider/deliveries/{did}/arrive", json={"stage": "pickup"}, headers=rh)
    seller_view = (await client.get(f"/api/v1/orders/{order['id']}", headers=shop.seller_h)).json()
    pickup_code = seller_view["delivery"]["pickup_code"]
    assert pickup_code and len(pickup_code) == 4
    r = await client.post(f"/api/v1/rider/deliveries/{did}/pickup", json={"code": pickup_code}, headers=rh)
    assert r.json()["status"] == "EN_ROUTE"
    customer_view = (await client.get(f"/api/v1/orders/{order['id']}", headers=h)).json()
    assert customer_view["status"] == "IN_TRANSIT"
    dropoff = customer_view["delivery"]["dropoff_code"]
    assert dropoff and customer_view["delivery"]["rider"]["phone"]
    assert "pickup_code" not in customer_view["delivery"] or customer_view["delivery"]["pickup_code"] is None
    await client.post(f"/api/v1/rider/deliveries/{did}/arrive", json={"stage": "dropoff"}, headers=rh)
    done = await client.post(f"/api/v1/rider/deliveries/{did}/complete", json={"code": dropoff}, headers=rh)
    assert done.json()["status"] == "DELIVERED" and done.json()["cash_collected"] == order["total"]
    final = (await client.get(f"/api/v1/orders/{order['id']}", headers=h)).json()
    assert final["status"] == "DELIVERED" and final["payment_status"] == "collected"
    session.expire_all()
    v = await session.scalar(
        select(ProductVariant).where(ProductVariant.id == variant(shop.product, "M", "red").id)
    )
    assert (v.stock_quantity, v.reserved_quantity) == (2, 0)  # reservation became a sale at pickup


async def test_wrong_code_then_lockout(client, session) -> None:  # type: ignore[no-untyped-def]
    rider, rh = await make_rider(session)
    shop, _h, order = await ready_order(client, session)
    await client.post(f"/api/v1/seller/orders/{order['id']}/ready", headers=shop.seller_h)
    did = (await client.get("/api/v1/rider/deliveries", headers=rh)).json()["offer"]["id"]
    await client.post(f"/api/v1/rider/deliveries/{did}/accept", headers=rh)
    await client.post(f"/api/v1/rider/deliveries/{did}/arrive", json={"stage": "pickup"}, headers=rh)
    d = await delivery_of(session, order["id"])
    real = codes.reveal(d.id, "pickup", d.pickup_code_hash)
    wrong = "0000" if real != "0000" else "1111"
    for left in (4, 3, 2, 1):
        r = await client.post(f"/api/v1/rider/deliveries/{did}/pickup", json={"code": wrong}, headers=rh)
        assert (
            r.json()["error"]["code"] == "CODE_INVALID"
            and r.json()["error"]["details"]["attempts_left"] == left
        )
    r = await client.post(f"/api/v1/rider/deliveries/{did}/pickup", json={"code": wrong}, headers=rh)
    assert r.status_code == 423 and r.json()["error"]["code"] == "CODE_LOCKED"
    assert (
        await client.post(f"/api/v1/rider/deliveries/{did}/pickup", json={"code": real}, headers=rh)
    ).status_code == 423


async def test_offer_timeout_moves_to_next_rider(client, session) -> None:  # type: ignore[no-untyped-def]
    first, fh = await make_rider(session, lat=0.3137, lng=32.5812)
    second, sh = await make_rider(session, lat=0.3200, lng=32.5900)
    shop, _h, order = await ready_order(client, session)
    await client.post(f"/api/v1/seller/orders/{order['id']}/ready", headers=shop.seller_h)
    assert (await client.get("/api/v1/rider/deliveries", headers=fh)).json()["offer"]  # nearest first
    assert (await client.get("/api/v1/rider/deliveries", headers=sh)).json()["offer"] is None
    clock.set_now(clock.now() + timedelta(seconds=46))
    await expire_offers(session)
    assert (await client.get("/api/v1/rider/deliveries", headers=fh)).json()["offer"] is None
    assert (await client.get("/api/v1/rider/deliveries", headers=sh)).json()["offer"]


async def test_partial_return_restores_exact_variants(client, session) -> None:  # type: ignore[no-untyped-def]
    rider, rh = await make_rider(session)
    shop = await make_shop(session, stock={("M", "red"): 3, ("L", "red"): 2})
    h, addr = await customer_with_bag(client, session, shop)  # M red
    lv = variant(shop.product, "L", "red")
    await client.post("/api/v1/cart/items", json={"variant_id": str(lv.id), "quantity": 1}, headers=h)
    order = (await place(client, h, addr)).json()
    await client.post(f"/api/v1/seller/orders/{order['id']}/accept", headers=shop.seller_h)
    await client.post(f"/api/v1/seller/orders/{order['id']}/ready", headers=shop.seller_h)
    did = (await client.get("/api/v1/rider/deliveries", headers=rh)).json()["offer"]["id"]
    await client.post(f"/api/v1/rider/deliveries/{did}/accept", headers=rh)
    await client.post(f"/api/v1/rider/deliveries/{did}/arrive", json={"stage": "pickup"}, headers=rh)
    d = await delivery_of(session, order["id"])
    await client.post(
        f"/api/v1/rider/deliveries/{did}/pickup",
        json={"code": codes.reveal(d.id, "pickup", d.pickup_code_hash)},
        headers=rh,
    )
    await client.post(f"/api/v1/rider/deliveries/{did}/arrive", json={"stage": "dropoff"}, headers=rh)
    large = next(i for i in order["items"] if i["size"] == "L")
    r = await client.post(
        f"/api/v1/rider/deliveries/{did}/complete",
        headers=rh,
        json={
            "code": codes.reveal(d.id, "dropoff", d.dropoff_code_hash),
            "items": [{"id": large["id"], "returned_quantity": 1, "reason": "too_big"}],
        },
    )
    assert r.json()["status"] == "PARTIALLY_DELIVERED"
    assert r.json()["cash_collected"] == 145000 + order["delivery_fee"]  # pays only for the kept item
    assert (await client.get(f"/api/v1/orders/{order['id']}", headers=h)).json()[
        "status"
    ] == "PARTIALLY_DELIVERED"
    seller_view = (await client.get(f"/api/v1/orders/{order['id']}", headers=shop.seller_h)).json()
    ret = seller_view["delivery"]["return_code"]
    done = await client.post(f"/api/v1/rider/deliveries/{did}/return-items", json={"code": ret}, headers=rh)
    assert done.json()["status"] == "RETURNED_TO_SELLER"
    session.expire_all()
    m = await session.scalar(
        select(ProductVariant).where(ProductVariant.id == variant(shop.product, "M", "red").id)
    )
    lg = await session.scalar(select(ProductVariant).where(ProductVariant.id == lv.id))
    assert (m.stock_quantity, m.reserved_quantity) == (2, 0)
    assert (lg.stock_quantity, lg.reserved_quantity) == (2, 0)  # left, came back


async def test_failed_delivery_and_ops_return(client, session) -> None:  # type: ignore[no-untyped-def]
    rider, rh = await make_rider(session)
    ops = await make_user(session, "support")
    shop, h, order = await ready_order(client, session)
    await client.post(f"/api/v1/seller/orders/{order['id']}/ready", headers=shop.seller_h)
    did = (await client.get("/api/v1/rider/deliveries", headers=rh)).json()["offer"]["id"]
    await client.post(f"/api/v1/rider/deliveries/{did}/accept", headers=rh)
    await client.post(f"/api/v1/rider/deliveries/{did}/arrive", json={"stage": "pickup"}, headers=rh)
    d = await delivery_of(session, order["id"])
    await client.post(
        f"/api/v1/rider/deliveries/{did}/pickup",
        json={"code": codes.reveal(d.id, "pickup", d.pickup_code_hash)},
        headers=rh,
    )
    r = await client.post(f"/api/v1/rider/deliveries/{did}/fail", json={"reason": "unreachable"}, headers=rh)
    assert r.json()["status"] == "FAILED"
    assert (await client.get(f"/api/v1/orders/{order['id']}", headers=h)).json()[
        "status"
    ] == "DELIVERY_FAILED"
    back = await client.post(
        f"/api/v1/ops/deliveries/{did}/return", json={"reason": "customer unreachable"}, headers=auth(ops)
    )
    assert back.json()["status"] == "RETURNING"
    assert (await client.get(f"/api/v1/orders/{order['id']}", headers=h)).json()["status"] == "RETURNED"


async def test_rider_cannot_act_on_another_riders_job(client, session) -> None:  # type: ignore[no-untyped-def]
    rider, rh = await make_rider(session)
    other, oh = await make_rider(session, lat=0.40, lng=32.70)  # too far to be offered
    shop, _h, order = await ready_order(client, session)
    await client.post(f"/api/v1/seller/orders/{order['id']}/ready", headers=shop.seller_h)
    did = (await client.get("/api/v1/rider/deliveries", headers=rh)).json()["offer"]["id"]
    assert (await client.post(f"/api/v1/rider/deliveries/{did}/accept", headers=oh)).status_code == 409
    await client.post(f"/api/v1/rider/deliveries/{did}/accept", headers=rh)
    r = await client.post(f"/api/v1/rider/deliveries/{did}/arrive", json={"stage": "pickup"}, headers=oh)
    assert r.status_code == 403


async def test_ops_manual_assignment(client, session) -> None:  # type: ignore[no-untyped-def]
    ops = await make_user(session, "support")
    rider = await make_user(session, "rider")
    shop, _h, order = await ready_order(client, session)
    await client.post(f"/api/v1/seller/orders/{order['id']}/ready", headers=shop.seller_h)  # no riders online
    d = await delivery_of(session, order["id"])
    assert d.status == "UNASSIGNED"
    r = await client.post(
        f"/api/v1/ops/deliveries/{d.id}/assign", json={"rider_id": str(rider.id)}, headers=auth(ops)
    )
    assert r.json()["status"] == "ACCEPTED"
    customer = await make_user(session, "customer")
    assert (
        await client.post(
            f"/api/v1/ops/deliveries/{d.id}/assign", json={"rider_id": str(rider.id)}, headers=auth(customer)
        )
    ).status_code == 403
