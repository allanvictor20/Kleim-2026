"""M1 identity: token rotation, role checks (Implementation Plan M1 tests)."""

import httpx
import pytest

from tests.factories import auth, make_user

pytestmark = pytest.mark.db

ACCOUNT = {
    "full_name": "Amara Nakato",
    "email": "amara@example.com",
    "phone": "+256700100001",
    "password": "correct-horse-9",
    "accept_terms": True,
}


async def _login(client: httpx.AsyncClient) -> dict:  # type: ignore[type-arg]
    r = await client.post("/api/v1/auth/register", json=ACCOUNT)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


async def test_refresh_rotation_rejects_reused_token(client) -> None:  # type: ignore[no-untyped-def]
    tokens = await _login(client)
    first = tokens["refresh_token"]
    r = await client.post("/api/v1/auth/refresh", json={"refresh_token": first})
    assert r.status_code == 200
    second = r.json()["refresh_token"]
    reuse = await client.post("/api/v1/auth/refresh", json={"refresh_token": first})
    assert reuse.status_code == 401
    # Reuse revokes the whole family, including the newest token.
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": second})).status_code == 401


async def test_logout_revokes_refresh(client) -> None:  # type: ignore[no-untyped-def]
    tokens = await _login(client)
    assert (
        await client.post("/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    ).status_code == 204
    r = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 401


async def test_missing_token_is_unauthorized(client) -> None:  # type: ignore[no-untyped-def]
    r = await client.get("/api/v1/me")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"


async def test_requested_seller_role_starts_pending(client, session) -> None:  # type: ignore[no-untyped-def]
    user = await make_user(session, "customer")
    r = await client.post("/api/v1/me/roles", json={"role": "seller"}, headers=auth(user))
    assert r.status_code == 201
    assert r.json() == {"role": "seller", "status": "pending"}
    forbidden = await client.post("/api/v1/me/roles", json={"role": "admin"}, headers=auth(user))
    assert forbidden.status_code == 422  # not an allowed self-service role


async def test_suspended_user_cannot_use_token(client, session) -> None:  # type: ignore[no-untyped-def]
    user = await make_user(session, "customer")
    user.status = "suspended"
    await session.commit()
    assert (await client.get("/api/v1/me", headers=auth(user))).status_code == 401
