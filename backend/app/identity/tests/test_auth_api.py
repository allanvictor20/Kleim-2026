"""M1 identity: OTP rules, token rotation, role checks (Implementation Plan M1 tests)."""

from datetime import timedelta

import httpx
import pytest

from app.core import clock
from tests.factories import auth, make_user

pytestmark = pytest.mark.db

PHONE = "+256700100001"


def _code(fakes, phone: str = PHONE) -> str:  # type: ignore[no-untyped-def]
    msg = fakes.sms.last_to(phone)
    assert msg, "no SMS sent"
    return msg.split("code is ")[1][:6]


async def _login(client: httpx.AsyncClient, fakes, phone: str = PHONE) -> dict:  # type: ignore[no-untyped-def]
    assert (await client.post("/api/v1/auth/otp/request", json={"phone": phone})).status_code == 202
    r = await client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": _code(fakes, phone)})
    assert r.status_code == 200, r.text
    return r.json()


async def test_signup_by_phone_registers_customer(client, fakes) -> None:  # type: ignore[no-untyped-def]
    tokens = await _login(client, fakes)
    assert tokens["is_new_user"] is True
    me = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 200
    body = me.json()
    assert body["phone"] == PHONE
    assert {"role": "customer", "status": "approved"} in body["roles"]
    again = await _login(client, fakes)
    assert again["is_new_user"] is False


async def test_otp_expires_after_five_minutes(client, fakes) -> None:  # type: ignore[no-untyped-def]
    await client.post("/api/v1/auth/otp/request", json={"phone": PHONE})
    code = _code(fakes)
    clock.set_now(clock.now() + timedelta(minutes=5, seconds=1))
    r = await client.post("/api/v1/auth/otp/verify", json={"phone": PHONE, "code": code})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "OTP_EXPIRED"


async def test_otp_attempt_limit(client, fakes) -> None:  # type: ignore[no-untyped-def]
    await client.post("/api/v1/auth/otp/request", json={"phone": PHONE})
    code = _code(fakes)
    wrong = "000000" if code != "000000" else "111111"
    for left in (4, 3, 2, 1, 0):
        r = await client.post("/api/v1/auth/otp/verify", json={"phone": PHONE, "code": wrong})
        assert r.json()["error"]["code"] == "OTP_INVALID"
        assert r.json()["error"]["details"]["attempts_left"] == left
    r = await client.post("/api/v1/auth/otp/verify", json={"phone": PHONE, "code": code})
    assert r.json()["error"]["code"] == "OTP_INVALID"  # locked even with the right code


async def test_otp_request_rate_limit(client) -> None:  # type: ignore[no-untyped-def]
    for _ in range(3):
        assert (await client.post("/api/v1/auth/otp/request", json={"phone": PHONE})).status_code == 202
    r = await client.post("/api/v1/auth/otp/request", json={"phone": PHONE})
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "RATE_LIMITED"
    assert "retry-after" in r.headers


async def test_refresh_rotation_rejects_reused_token(client, fakes) -> None:  # type: ignore[no-untyped-def]
    tokens = await _login(client, fakes)
    first = tokens["refresh_token"]
    r = await client.post("/api/v1/auth/refresh", json={"refresh_token": first})
    assert r.status_code == 200
    second = r.json()["refresh_token"]
    reuse = await client.post("/api/v1/auth/refresh", json={"refresh_token": first})
    assert reuse.status_code == 401
    # Reuse revokes the whole family, including the newest token.
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": second})).status_code == 401


async def test_logout_revokes_refresh(client, fakes) -> None:  # type: ignore[no-untyped-def]
    tokens = await _login(client, fakes)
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
