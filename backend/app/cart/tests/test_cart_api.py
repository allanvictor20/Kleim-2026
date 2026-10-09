"""M4 cart and quote: single store, stock limits, zones, coupons, fees from config."""

import pytest

from app.core.config_store import set_config
from tests.factories import address_body, auth, make_user
from tests.factories_catalog import make_product, make_store, make_zone, variant

pytestmark = pytest.mark.db


async def _setup(session, client):  # type: ignore[no-untyped-def]
    owner = await make_user(session, "seller")
    store = await make_store(session, owner, lat=0.3136, lng=32.5811)
    other = await make_store(session, owner, name="Other Shop", lat=0.3200, lng=32.5900)
    product = await make_product(session, store, price=145000, stock={("M", "red"): 2})
    other_product = await make_product(session, other, name="Shirt", price=50000, stock={("L", "blue"): 5})
    await make_zone(session)
    customer = await make_user(session, "customer")
    h = auth(customer)
    addr = (
        await client.post(
            "/api/v1/me/addresses", json=address_body(location={"lat": 0.3136, "lng": 32.6116}), headers=h
        )
    ).json()  # about 3.4 km east of the store
    return h, product, other_product, addr


async def test_store_conflict_and_replace(client, session) -> None:  # type: ignore[no-untyped-def]
    h, product, other_product, _ = await _setup(session, client)
    v = variant(product, "M", "red")
    r = await client.post("/api/v1/cart/items", json={"variant_id": str(v.id), "quantity": 1}, headers=h)
    assert r.status_code == 201 and r.json()["count"] == 1
    ov = variant(other_product, "L", "blue")
    conflict = await client.post(
        "/api/v1/cart/items", json={"variant_id": str(ov.id), "quantity": 1}, headers=h
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "CART_STORE_CONFLICT"
    replaced = await client.post(
        "/api/v1/cart/items", json={"variant_id": str(ov.id), "quantity": 1, "replace_cart": True}, headers=h
    )
    assert replaced.status_code == 201
    assert replaced.json()["store"]["name"] == "Other Shop" and len(replaced.json()["items"]) == 1


async def test_quantity_cannot_exceed_available(client, session) -> None:  # type: ignore[no-untyped-def]
    h, product, _, _ = await _setup(session, client)
    v = variant(product, "M", "red")
    r = await client.post("/api/v1/cart/items", json={"variant_id": str(v.id), "quantity": 3}, headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "OUT_OF_STOCK"
    ok = await client.post("/api/v1/cart/items", json={"variant_id": str(v.id), "quantity": 2}, headers=h)
    item_id = ok.json()["items"][0]["id"]
    assert (
        await client.patch(f"/api/v1/cart/items/{item_id}", json={"quantity": 3}, headers=h)
    ).status_code == 409


async def test_quote_totals_and_config_change(client, session, fakes) -> None:  # type: ignore[no-untyped-def]
    h, product, _, addr = await _setup(session, client)
    fakes.maps.distance_m = 3400
    v = variant(product, "M", "red")
    await client.post("/api/v1/cart/items", json={"variant_id": str(v.id), "quantity": 1}, headers=h)
    q = (await client.post("/api/v1/checkout/quote", json={"address_id": addr["id"]}, headers=h)).json()
    assert (q["subtotal"], q["delivery_fee"], q["small_order_fee"], q["total"]) == (145000, 6000, 0, 151000)
    assert q["zone"] == "Kampala Central" and q["distance_km"] == 3.4
    await set_config(session, "delivery.base_fee", 3500)  # no code change needed (M4 exit criterion)
    await session.commit()
    q2 = (await client.post("/api/v1/checkout/quote", json={"address_id": addr["id"]}, headers=h)).json()
    assert q2["delivery_fee"] == 7000


async def test_quote_outside_zone_blocked(client, session) -> None:  # type: ignore[no-untyped-def]
    h, product, _, _ = await _setup(session, client)
    far = (
        await client.post(
            "/api/v1/me/addresses", json=address_body(location={"lat": 0.0500, "lng": 32.4600}), headers=h
        )
    ).json()  # Entebbe
    v = variant(product, "M", "red")
    await client.post("/api/v1/cart/items", json={"variant_id": str(v.id), "quantity": 1}, headers=h)
    r = await client.post("/api/v1/checkout/quote", json={"address_id": far["id"]}, headers=h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "OUTSIDE_SERVICE_AREA"


async def test_quote_reports_price_change_and_stock_loss(client, session) -> None:  # type: ignore[no-untyped-def]
    h, product, _, addr = await _setup(session, client)
    v = variant(product, "M", "red")
    await client.post("/api/v1/cart/items", json={"variant_id": str(v.id), "quantity": 2}, headers=h)
    product.base_price = 150000
    await session.commit()
    q = (await client.post("/api/v1/checkout/quote", json={"address_id": addr["id"]}, headers=h)).json()
    assert q["warnings"] == [f"PRICE_CHANGED:{v.id}"] and q["subtotal"] == 300000
    v.stock_quantity = 1
    await session.commit()
    r = await client.post("/api/v1/checkout/quote", json={"address_id": addr["id"]}, headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "OUT_OF_STOCK"


async def test_coupon_in_quote(client, session) -> None:  # type: ignore[no-untyped-def]
    from app.pricing.models import Coupon

    h, product, _, addr = await _setup(session, client)
    session.add(
        Coupon(
            code="KLEIM10", type="percent", value=1000, min_subtotal=100000, funded_by="platform", active=True
        )
    )
    await session.commit()
    v = variant(product, "M", "red")
    await client.post("/api/v1/cart/items", json={"variant_id": str(v.id), "quantity": 1}, headers=h)
    q = (
        await client.post(
            "/api/v1/checkout/quote", json={"address_id": addr["id"], "coupon_code": "kleim10"}, headers=h
        )
    ).json()
    assert q["discount"] == 14500
    bad = await client.post(
        "/api/v1/checkout/quote", json={"address_id": addr["id"], "coupon_code": "NOPE"}, headers=h
    )
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "COUPON_INVALID"


async def test_cart_requires_customer(client, session) -> None:  # type: ignore[no-untyped-def]
    assert (await client.get("/api/v1/cart")).status_code == 401
    rider = await make_user(session, "rider")
    assert (await client.get("/api/v1/cart", headers=auth(rider))).status_code == 403
