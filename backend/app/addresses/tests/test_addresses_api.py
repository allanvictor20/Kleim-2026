"""M1 addresses: pin inside Uganda, contact phone required, owner-only access, default address."""

import pytest

from tests.factories import address_body, auth, make_user

pytestmark = pytest.mark.db


async def test_customer_saves_two_labelled_addresses(client, session) -> None:  # type: ignore[no-untyped-def]
    user = await make_user(session, "customer")
    h = auth(user)
    a = await client.post("/api/v1/me/addresses", json=address_body(label="Hostel"), headers=h)
    b = await client.post("/api/v1/me/addresses", json=address_body(label="Work", area="Nakasero"), headers=h)
    assert a.status_code == b.status_code == 201
    listed = (await client.get("/api/v1/me/addresses", headers=h)).json()
    assert [x["label"] for x in listed] == ["Hostel", "Work"]
    assert listed[0]["is_default"] is True  # first address becomes the default
    assert listed[0]["location"] == {"lat": 0.335, "lng": 32.568}
    me = (await client.get("/api/v1/me", headers=h)).json()
    assert me["profile"]["default_address_id"] == a.json()["id"]


async def test_address_outside_uganda_rejected(client, session) -> None:  # type: ignore[no-untyped-def]
    user = await make_user(session, "customer")
    r = await client.post(
        "/api/v1/me/addresses", json=address_body(location={"lat": -1.29, "lng": 36.82}), headers=auth(user)
    )  # Nairobi
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_contact_phone_required(client, session) -> None:  # type: ignore[no-untyped-def]
    user = await make_user(session, "customer")
    body = address_body()
    del body["contact_phone"]
    r = await client.post("/api/v1/me/addresses", json=body, headers=auth(user))
    assert r.status_code == 422


async def test_unknown_fields_rejected(client, session) -> None:  # type: ignore[no-untyped-def]
    user = await make_user(session, "customer")
    r = await client.post("/api/v1/me/addresses", json=address_body(colour="red"), headers=auth(user))
    assert r.status_code == 422


async def test_user_cannot_touch_another_users_address(client, session) -> None:  # type: ignore[no-untyped-def]
    owner = await make_user(session, "customer")
    other = await make_user(session, "customer")
    created = (await client.post("/api/v1/me/addresses", json=address_body(), headers=auth(owner))).json()
    url = f"/api/v1/me/addresses/{created['id']}"
    assert (await client.patch(url, json={"label": "Mine"}, headers=auth(other))).status_code == 404
    assert (await client.delete(url, headers=auth(other))).status_code == 404
    assert (await client.get("/api/v1/me/addresses", headers=auth(other))).json() == []
    r = await client.patch("/api/v1/me", json={"default_address_id": created["id"]}, headers=auth(other))
    assert r.status_code == 404


async def test_seller_only_account_cannot_manage_addresses(client, session) -> None:  # type: ignore[no-untyped-def]
    seller = await make_user(session, "seller")
    assert (await client.get("/api/v1/me/addresses", headers=auth(seller))).status_code == 403


async def test_update_and_delete(client, session) -> None:  # type: ignore[no-untyped-def]
    user = await make_user(session, "customer")
    h = auth(user)
    created = (await client.post("/api/v1/me/addresses", json=address_body(), headers=h)).json()
    url = f"/api/v1/me/addresses/{created['id']}"
    r = await client.patch(
        url, json={"landmark": "Green gate", "location": {"lat": 0.31, "lng": 32.58}}, headers=h
    )
    assert r.status_code == 200 and r.json()["landmark"] == "Green gate"
    assert (await client.delete(url, headers=h)).status_code == 204
    me = (await client.get("/api/v1/me", headers=h)).json()
    assert me["profile"]["default_address_id"] is None
