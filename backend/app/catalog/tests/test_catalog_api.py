"""M2 catalogue rules: activation, stock floors, ownership, CSV all-or-nothing."""

import pytest

from tests.factories import auth, make_user
from tests.factories_catalog import make_product, make_store, variant

pytestmark = pytest.mark.db

STORE_BODY = {
    "name": "Bella Boutique",
    "location": {"lat": 0.3136, "lng": 32.5811},
    "opening_hours": {"mon": {"open": "09:00", "close": "20:00"}},
    "prep_minutes": 15,
    "service_radius_km": 8,
    "payout_method": "mtn",
    "payout_account": "+256700000002",
}

PRODUCT_BODY = {
    "name": "Kitenge wrap dress",
    "base_price": 145000,
    "occasion_tags": ["wedding"],
    "style_tags": ["african-print"],
    "variants": [
        {"size": "S", "colour": "Red", "stock_quantity": 2},
        {"size": "M", "colour": "red", "stock_quantity": 3},
        {"size": "L", "colour": "red", "stock_quantity": 1},
        {"size": "S", "colour": "blue", "stock_quantity": 2},
        {"size": "M", "colour": "blue", "stock_quantity": 0},
        {"size": "L", "colour": "blue", "stock_quantity": 4},
    ],
}


async def test_pending_seller_sets_up_store_and_drafts(client, session) -> None:  # type: ignore[no-untyped-def]
    seller = await make_user(session, ("seller", "pending"))
    r = await client.post("/api/v1/seller/stores", json=STORE_BODY, headers=auth(seller))
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "pending"
    assert r.json()["opening_hours"]["sun"] is None
    p = await client.post("/api/v1/seller/products", json=PRODUCT_BODY, headers=auth(seller))
    assert p.status_code == 201, p.text
    body = p.json()
    assert body["status"] == "draft"
    assert len(body["variants"]) == 6  # three sizes x two colours
    publish = await client.patch(
        f"/api/v1/seller/products/{body['id']}", json={"status": "active"}, headers=auth(seller)
    )
    assert publish.json()["error"]["code"] == "STORE_NOT_ACTIVE"


async def test_customer_cannot_create_store(client, session) -> None:  # type: ignore[no-untyped-def]
    customer = await make_user(session, "customer")
    assert (
        await client.post("/api/v1/seller/stores", json=STORE_BODY, headers=auth(customer))
    ).status_code == 403


async def test_invalid_hours_rejected(client, session) -> None:  # type: ignore[no-untyped-def]
    seller = await make_user(session, "seller")
    body = {**STORE_BODY, "opening_hours": {"mon": {"open": "21:00", "close": "08:00"}}}
    assert (await client.post("/api/v1/seller/stores", json=body, headers=auth(seller))).status_code == 422


async def test_activation_requires_image_variant_and_occasion(client, session) -> None:  # type: ignore[no-untyped-def]
    seller = await make_user(session, "seller")
    store = await make_store(session, seller)
    product = await make_product(session, store, status="draft", image=False)
    url = f"/api/v1/seller/products/{product.id}"
    r = await client.patch(url, json={"status": "active"}, headers=auth(seller))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "PRODUCT_NOT_PUBLISHABLE"
    assert r.json()["error"]["details"]["missing"] == ["image"]
    img = await client.post(
        f"{url}/images", json={"url": "https://res.cloudinary.com/x/a.jpg"}, headers=auth(seller)
    )
    assert img.status_code == 201
    assert (await client.patch(url, json={"status": "active"}, headers=auth(seller))).json()[
        "status"
    ] == "active"


async def test_variant_unique_per_size_and_colour(client, session) -> None:  # type: ignore[no-untyped-def]
    seller = await make_user(session, "seller")
    await make_store(session, seller)
    body = {
        **PRODUCT_BODY,
        "variants": [
            {"size": "M", "colour": "red", "stock_quantity": 1},
            {"size": "m", "colour": "RED", "stock_quantity": 2},
        ],
    }
    r = await client.post("/api/v1/seller/products", json=body, headers=auth(seller))
    assert r.status_code == 422


async def test_stock_cannot_go_below_reserved(client, session) -> None:  # type: ignore[no-untyped-def]
    seller = await make_user(session, "seller")
    store = await make_store(session, seller)
    product = await make_product(session, store, stock={("M", "red"): 5})
    v = variant(product, "M", "red")
    v.reserved_quantity = 3
    await session.commit()
    url = f"/api/v1/seller/variants/{v.id}/stock"
    r = await client.patch(url, json={"stock_quantity": 2}, headers=auth(seller))
    assert r.status_code == 409 and r.json()["error"]["code"] == "STOCK_BELOW_RESERVED"
    ok = await client.patch(url, json={"stock_quantity": 3}, headers=auth(seller))
    assert ok.status_code == 200 and ok.json()["available"] == 0
    assert (await client.patch(url, json={"stock_quantity": -1}, headers=auth(seller))).status_code == 422


async def test_cross_seller_edit_refused(client, session) -> None:  # type: ignore[no-untyped-def]
    owner = await make_user(session, "seller")
    other = await make_user(session, "seller")
    await make_store(session, other, name="Other")
    product = await make_product(session, await make_store(session, owner))
    v = variant(product, "M", "red")
    h = auth(other)
    assert (
        await client.patch(f"/api/v1/seller/products/{product.id}", json={"name": "Mine"}, headers=h)
    ).status_code == 403
    assert (
        await client.patch(f"/api/v1/seller/variants/{v.id}/stock", json={"stock_quantity": 9}, headers=h)
    ).status_code == 403
    store_patch = await client.patch(
        f"/api/v1/seller/stores/{product.store_id}", json={"name": "Taken"}, headers=h
    )
    assert store_patch.status_code == 403


async def test_csv_import_all_or_nothing(client, session) -> None:  # type: ignore[no-untyped-def]
    seller = await make_user(session, "seller")
    await make_store(session, seller)
    bad = (
        "name,category,price,size,colour,quantity,tags\n"
        "Linen shirt,men-shirts,55000,M,white,3,casual|date\n"
        "Linen shirt,men-shirts,55000,L,white,abc,casual\n"
        "Ghost,unknown-cat,100,M,red,1,party\n"
    )
    r = await client.post(
        "/api/v1/seller/products/import", files={"file": ("p.csv", bad, "text/csv")}, headers=auth(seller)
    )
    assert r.status_code == 422
    rows = r.json()["error"]["details"]["rows"]
    assert [x["row"] for x in rows] == [3, 4]
    listed = await client.get("/api/v1/seller/products", headers=auth(seller))
    assert listed.json()["items"] == []  # nothing written

    good = (
        "name,category,price,size,colour,quantity,tags\n"
        "Linen shirt,men-shirts,55000,M,white,3,casual|date\n"
        "Linen shirt,men-shirts,55000,L,white,2,casual\n"
        "Pleated skirt,women-skirts,60000,S,black,4,church|office\n"
    )
    r = await client.post(
        "/api/v1/seller/products/import", files={"file": ("p.csv", good, "text/csv")}, headers=auth(seller)
    )
    assert r.status_code == 201, r.text
    assert r.json() == {"products_created": 2, "variants_created": 3}


async def test_tags_and_categories_are_public(client) -> None:  # type: ignore[no-untyped-def]
    tags = (await client.get("/api/v1/catalog/tags")).json()
    assert {"key": "kwanjula", "label": "Kwanjula (introduction)"} in tags["occasions"]
    cats = (await client.get("/api/v1/categories")).json()
    assert {c["slug"] for c in cats} >= {"women", "men", "accessories"}
    women = next(c for c in cats if c["slug"] == "women")
    assert any(ch["slug"] == "women-dresses" for ch in women["children"])
