"""M3 search: each filter, typo tolerance, distance, hidden items, favourites."""

import pytest

from tests.factories import address_body, auth, make_user
from tests.factories_catalog import make_product, make_store

pytestmark = pytest.mark.db


async def _catalogue(session):  # type: ignore[no-untyped-def]
    owner = await make_user(session, "seller")
    cbd = await make_store(session, owner, name="Bella Boutique", lat=0.3136, lng=32.5811)
    kololo = await make_store(session, owner, name="Kololo Atelier", lat=0.3349, lng=32.5990)
    pending = await make_store(session, owner, name="Pending Shop", status="pending")
    await make_product(
        session,
        cbd,
        name="Linen camp shirt",
        price=55000,
        occasions=["casual"],
        stock={("M", "white"): 2, ("L", "white"): 0},
    )
    await make_product(
        session,
        kololo,
        name="Kitenge wrap dress",
        price=145000,
        occasions=["wedding"],
        stock={("S", "red"): 1, ("M", "red"): 0},
    )
    await make_product(session, cbd, name="Hidden gown", price=300000, occasions=["wedding"], status="hidden")
    await make_product(session, pending, name="Pending gown", price=90000, occasions=["wedding"])
    await make_product(
        session, cbd, name="Sold out skirt", price=40000, occasions=["wedding"], stock={("M", "black"): 0}
    )
    return cbd, kololo


def names(r) -> list[str]:  # type: ignore[no-untyped-def]
    return [i["name"] for i in r.json()["items"]]


async def test_filters_alone_and_combined(client, session) -> None:  # type: ignore[no-untyped-def]
    await _catalogue(session)
    assert set(names(await client.get("/api/v1/products"))) == {"Linen camp shirt", "Kitenge wrap dress"}
    assert names(await client.get("/api/v1/products?occasion=wedding")) == ["Kitenge wrap dress"]
    assert names(await client.get("/api/v1/products?size=M")) == ["Linen camp shirt"]  # M red sold out
    assert names(await client.get("/api/v1/products?max_price=60000")) == ["Linen camp shirt"]
    assert names(await client.get("/api/v1/products?min_price=100000&occasion=wedding")) == [
        "Kitenge wrap dress"
    ]
    assert names(await client.get("/api/v1/products?occasion=wedding&size=M")) == []
    r = await client.get("/api/v1/products?sort=price_desc")
    assert names(r) == ["Kitenge wrap dress", "Linen camp shirt"]
    assert r.json()["total_estimate"] == 2


async def test_typo_tolerance_and_store_name(client, session) -> None:  # type: ignore[no-untyped-def]
    await _catalogue(session)
    assert names(await client.get("/api/v1/products?q=linnen")) == ["Linen camp shirt"]
    assert names(await client.get("/api/v1/products?q=kitenge")) == ["Kitenge wrap dress"]
    assert "Kitenge wrap dress" in names(await client.get("/api/v1/products?q=kololo"))


async def test_hidden_pending_and_sold_out_never_appear(client, session) -> None:  # type: ignore[no-untyped-def]
    await _catalogue(session)
    found = names(await client.get("/api/v1/products?q=gown"))
    assert "Hidden gown" not in found and "Pending gown" not in found
    assert "Sold out skirt" not in names(await client.get("/api/v1/products?occasion=wedding"))


async def test_distance_ordering_and_hidden_without_address(client, session) -> None:  # type: ignore[no-untyped-def]
    await _catalogue(session)
    customer = await make_user(session, "customer")
    h = auth(customer)
    near_kololo = (
        await client.post(
            "/api/v1/me/addresses", json=address_body(location={"lat": 0.3360, "lng": 32.6000}), headers=h
        )
    ).json()
    r = await client.get(f"/api/v1/products?sort=nearest&address_id={near_kololo['id']}", headers=h)
    items = r.json()["items"]
    assert [i["name"] for i in items] == ["Kitenge wrap dress", "Linen camp shirt"]
    assert items[0]["distance_km"] < items[1]["distance_km"]
    anonymous = (await client.get("/api/v1/products")).json()["items"]
    assert all(i["distance_km"] is None for i in anonymous)


async def test_product_detail_shows_sold_out_sizes(client, session) -> None:  # type: ignore[no-untyped-def]
    cbd, kololo = await _catalogue(session)
    listing = (await client.get("/api/v1/products?q=kitenge")).json()["items"][0]
    detail = (await client.get(f"/api/v1/products/{listing['id']}")).json()
    sizes = {(v["size"], v["colour"]): v["available"] for v in detail["variants"]}
    assert sizes == {("S", "red"): 1, ("M", "red"): 0}
    assert detail["store"]["name"] == "Kololo Atelier"


async def test_hidden_product_detail_is_not_found(client, session) -> None:  # type: ignore[no-untyped-def]
    owner = await make_user(session, "seller")
    store = await make_store(session, owner)
    hidden = await make_product(session, store, status="hidden")
    assert (await client.get(f"/api/v1/products/{hidden.id}")).status_code == 404


async def test_favourites(client, session) -> None:  # type: ignore[no-untyped-def]
    cbd, _ = await _catalogue(session)
    customer = await make_user(session, "customer")
    h = auth(customer)
    pid = (await client.get("/api/v1/products?q=linen")).json()["items"][0]["id"]
    assert (
        await client.post(
            "/api/v1/me/favorites", json={"target_type": "product", "target_id": pid}, headers=h
        )
    ).status_code == 201
    assert (
        await client.post(
            "/api/v1/me/favorites", json={"target_type": "store", "target_id": str(cbd.id)}, headers=h
        )
    ).status_code == 201
    favs = (await client.get("/api/v1/me/favorites", headers=h)).json()
    assert {f["target_type"] for f in favs} == {"product", "store"}
    assert (await client.delete(f"/api/v1/me/favorites/product/{pid}", headers=h)).status_code == 204
    assert len((await client.get("/api/v1/me/favorites", headers=h)).json()) == 1
    assert (await client.get("/api/v1/me/favorites")).status_code == 401


async def test_pagination_twenty_per_page(client, session) -> None:  # type: ignore[no-untyped-def]
    owner = await make_user(session, "seller")
    store = await make_store(session, owner)
    for i in range(25):
        await make_product(session, store, name=f"Dress {i:02d}", price=10000 + i * 1000)
    first = (await client.get("/api/v1/products?sort=price_asc")).json()
    assert len(first["items"]) == 20 and first["next_cursor"]
    second = (await client.get(f"/api/v1/products?sort=price_asc&cursor={first['next_cursor']}")).json()
    assert len(second["items"]) == 5 and second["next_cursor"] is None


async def test_stores_listing_and_detail(client, session) -> None:  # type: ignore[no-untyped-def]
    cbd, kololo = await _catalogue(session)
    listed = (await client.get("/api/v1/stores")).json()["items"]
    assert {s["name"] for s in listed} == {"Bella Boutique", "Kololo Atelier"}
    assert all(s["distance_km"] is None for s in listed)
    detail = (await client.get(f"/api/v1/stores/{cbd.id}")).json()
    assert detail["is_open"] is True
