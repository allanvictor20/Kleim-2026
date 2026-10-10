"""Email + password accounts (ADR-015): registration, sign-in, password change."""

import httpx
import pytest

pytestmark = pytest.mark.db

ACCOUNT = {
    "full_name": "Amara Nakato",
    "email": "Amara@Example.com",
    "phone": "0700100200",
    "password": "correct-horse-9",
    "accept_terms": True,
}


async def _register(client: httpx.AsyncClient, **overrides: object) -> httpx.Response:
    return await client.post("/api/v1/auth/register", json={**ACCOUNT, **overrides})


def _bearer(tokens: dict) -> dict[str, str]:  # type: ignore[type-arg]
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def test_register_creates_customer_with_phone_and_name(client) -> None:  # type: ignore[no-untyped-def]
    r = await _register(client)
    assert r.status_code == 201, r.text
    assert r.json()["is_new_user"] is True
    me = (await client.get("/api/v1/me", headers=_bearer(r.json()))).json()
    assert me["email"] == "amara@example.com"  # stored lower-case
    assert me["phone"] == "+256700100200"  # normalised; payments use this number
    assert me["has_password"] is True
    assert me["profile"]["display_name"] == "Amara Nakato"
    assert me["roles"] == [{"role": "customer", "status": "approved"}]


async def test_register_as_seller_starts_pending(client) -> None:  # type: ignore[no-untyped-def]
    r = await _register(client, role="seller")
    me = (await client.get("/api/v1/me", headers=_bearer(r.json()))).json()
    assert {"role": "seller", "status": "pending"} in me["roles"]
    assert {"role": "customer", "status": "approved"} in me["roles"]


async def test_register_rejects_duplicates_weak_password_and_missing_terms(client) -> None:  # type: ignore[no-untyped-def]
    assert (await _register(client)).status_code == 201
    same_email = await _register(client, phone="0700100201", email="AMARA@example.com")
    assert same_email.status_code == 422 and "email" in same_email.text
    same_phone = await _register(client, email="other@example.com")
    assert same_phone.status_code == 422 and "phone" in same_phone.text
    assert (
        await _register(client, email="a@example.com", phone="0700100202", password="short")
    ).status_code == 422
    assert (
        await _register(client, email="b@example.com", phone="0700100203", accept_terms=False)
    ).status_code == 422


async def test_login_with_email_and_password(client) -> None:  # type: ignore[no-untyped-def]
    await _register(client)
    ok = await client.post(
        "/api/v1/auth/login", json={"email": "amara@example.com", "password": ACCOUNT["password"]}
    )
    assert ok.status_code == 200, ok.text
    assert (await client.get("/api/v1/me", headers=_bearer(ok.json()))).status_code == 200
    wrong = await client.post(
        "/api/v1/auth/login", json={"email": "amara@example.com", "password": "nope-nope"}
    )
    unknown = await client.post(
        "/api/v1/auth/login", json={"email": "nobody@example.com", "password": "nope-nope"}
    )
    # Same answer either way, so emails cannot be enumerated.
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


async def test_login_is_rate_limited(client) -> None:  # type: ignore[no-untyped-def]
    await _register(client)
    body = {"email": "amara@example.com", "password": "wrong-password"}
    codes = [(await client.post("/api/v1/auth/login", json=body)).status_code for _ in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429


async def test_change_password(client) -> None:  # type: ignore[no-untyped-def]
    tokens = (await _register(client)).json()
    bad = await client.post(
        "/api/v1/me/password",
        json={"current_password": "not-it", "new_password": "another-good-1"},
        headers=_bearer(tokens),
    )
    assert bad.status_code == 422
    good = await client.post(
        "/api/v1/me/password",
        json={"current_password": ACCOUNT["password"], "new_password": "another-good-1"},
        headers=_bearer(tokens),
    )
    assert good.status_code == 204
    login = await client.post(
        "/api/v1/auth/login", json={"email": "amara@example.com", "password": "another-good-1"}
    )
    assert login.status_code == 200


async def test_phone_can_be_updated_but_not_to_one_in_use(client) -> None:  # type: ignore[no-untyped-def]
    first = (await _register(client)).json()
    await _register(client, email="second@example.com", phone="0700100299")
    taken = await client.patch("/api/v1/me", json={"phone": "0700100299"}, headers=_bearer(first))
    assert taken.status_code == 422
    moved = await client.patch("/api/v1/me", json={"phone": "0700100300"}, headers=_bearer(first))
    assert moved.status_code == 200 and moved.json()["phone"] == "+256700100300"
