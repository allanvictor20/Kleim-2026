import pytest

from tests.factories import auth, make_user

pytestmark = pytest.mark.db


async def test_customer_sets_usual_size(client, session) -> None:  # type: ignore[no-untyped-def]
    user = await make_user(session, "customer")
    r = await client.patch(
        "/api/v1/me",
        json={"display_name": "Amara", "usual_size": "M", "preferred_styles": ["Elegant", "casual"]},
        headers=auth(user),
    )
    assert r.status_code == 200
    profile = r.json()["profile"]
    assert profile["usual_size"] == "M"
    assert profile["preferred_styles"] == ["elegant", "casual"]


async def test_duplicate_email_rejected(client, session) -> None:  # type: ignore[no-untyped-def]
    a = await make_user(session, "customer")
    b = await make_user(session, "customer")
    assert (
        await client.patch("/api/v1/me", json={"email": "a@example.com"}, headers=auth(a))
    ).status_code == 200
    r = await client.patch("/api/v1/me", json={"email": "a@example.com"}, headers=auth(b))
    assert r.status_code == 422
