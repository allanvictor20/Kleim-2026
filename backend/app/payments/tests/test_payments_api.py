"""M6: simulated outcomes, retries, timeout, duplicate and forged webhooks, switch to cash."""

import json
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.catalog.models import ProductVariant
from app.core import clock
from app.integrations.payments import SIGNATURE_HEADER, sign_body
from app.payments.service import reconcile
from tests.factories_catalog import variant
from tests.factories_orders import customer_with_bag, make_shop, place

pytestmark = pytest.mark.db


async def _awaiting(client, session, method="mtn"):  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    order = (await place(client, h, addr, method=method)).json()
    accepted = await client.post(f"/api/v1/seller/orders/{order['id']}/accept", headers=shop.seller_h)
    return shop, h, accepted.json()


async def _reserved(session, shop) -> int:  # type: ignore[no-untyped-def]
    session.expire_all()
    v = await session.scalar(
        select(ProductVariant).where(ProductVariant.id == variant(shop.product, "M", "red").id)
    )
    return v.reserved_quantity


async def test_prompt_only_after_acceptance_then_success(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    order = (await place(client, h, addr, method="mtn")).json()
    assert order["payment"] is None  # nothing requested before the seller accepts (PAY-03)
    accepted = (
        await client.post(f"/api/v1/seller/orders/{order['id']}/accept", headers=shop.seller_h)
    ).json()
    assert accepted["status"] == "AWAITING_PAYMENT"
    payment = accepted["payment"]
    assert payment["prompts_sent"] == 1
    r = await client.post(
        f"/api/v1/dev/payments/{payment['id']}/simulate", json={"outcome": "success"}, headers=h
    )
    assert r.json()["status"] == "succeeded"
    detail = (await client.get(f"/api/v1/orders/{order['id']}", headers=h)).json()
    assert detail["status"] == "PREPARING" and detail["payment_status"] == "paid"
    assert [e["to_status"] for e in detail["history"]][-3:] == ["AWAITING_PAYMENT", "CONFIRMED", "PREPARING"]


async def test_decline_allows_retry_then_three_strikes(client, session) -> None:  # type: ignore[no-untyped-def]
    shop, h, order = await _awaiting(client, session)
    url = f"/api/v1/orders/{order['id']}"
    for attempt in range(1, 4):
        current = (await client.get(url, headers=h)).json()
        await client.post(
            f"/api/v1/dev/payments/{current['payment']['id']}/simulate",
            json={"outcome": "failure"},
            headers=h,
        )
        after = (await client.get(url, headers=h)).json()
        if attempt < 3:
            assert after["status"] == "AWAITING_PAYMENT"
            retry = await client.post(
                f"{url}/pay", json={"method": "mtn"}, headers={**h, "Idempotency-Key": str(uuid.uuid4())}
            )
            assert retry.json()["payment"]["prompts_sent"] == attempt + 1
    final = (await client.get(url, headers=h)).json()
    assert final["status"] == "PAYMENT_FAILED"
    assert await _reserved(session, shop) == 0  # declined payment leaves no reserved stock


async def test_timeout_releases_stock(client, session) -> None:  # type: ignore[no-untyped-def]
    shop, h, order = await _awaiting(client, session)
    clock.set_now(clock.now() + timedelta(minutes=11))
    assert (await reconcile(session))["expired"] == 1
    detail = (await client.get(f"/api/v1/orders/{order['id']}", headers=h)).json()
    assert detail["status"] == "PAYMENT_FAILED"
    assert await _reserved(session, shop) == 0


async def test_duplicate_webhook_changes_nothing(client, session) -> None:  # type: ignore[no-untyped-def]
    _shop, h, order = await _awaiting(client, session)
    pay = (await client.get(f"/api/v1/orders/{order['id']}/payment", headers=h)).json()
    ref = pay["provider_reference"]
    body = json.dumps({"provider_reference": ref, "status": "succeeded", "event_id": "e1"}).encode()
    headers = {SIGNATURE_HEADER: sign_body(body), "content-type": "application/json"}
    first = await client.post("/api/v1/payments/webhooks/simulated", content=body, headers=headers)
    second = await client.post("/api/v1/payments/webhooks/simulated", content=body, headers=headers)
    assert first.json()["changed"] is True and second.json()["changed"] is False
    detail = (await client.get(f"/api/v1/orders/{order['id']}", headers=h)).json()
    assert [e["to_status"] for e in detail["history"]].count("CONFIRMED") == 1


async def test_invalid_signature_rejected(client, session) -> None:  # type: ignore[no-untyped-def]
    _shop, h, order = await _awaiting(client, session)
    pay = (await client.get(f"/api/v1/orders/{order['id']}/payment", headers=h)).json()
    body = json.dumps({"provider_reference": pay["provider_reference"], "status": "succeeded"}).encode()
    r = await client.post(
        "/api/v1/payments/webhooks/simulated", content=body, headers={SIGNATURE_HEADER: "forged"}
    )
    assert r.status_code == 401
    assert (await client.get(f"/api/v1/orders/{order['id']}", headers=h)).json()[
        "status"
    ] == "AWAITING_PAYMENT"


async def test_switch_to_cash_after_failure(client, session) -> None:  # type: ignore[no-untyped-def]
    _shop, h, order = await _awaiting(client, session)
    pay = (await client.get(f"/api/v1/orders/{order['id']}/payment", headers=h)).json()
    await client.post(f"/api/v1/dev/payments/{pay['id']}/simulate", json={"outcome": "failure"}, headers=h)
    r = await client.post(
        f"/api/v1/orders/{order['id']}/pay",
        json={"method": "cod"},
        headers={**h, "Idempotency-Key": str(uuid.uuid4())},
    )
    body = r.json()
    assert body["status"] == "PREPARING"
    assert body["payment_method"] == "cod" and body["payment_status"] == "cod_due"


async def test_cod_never_creates_payment(client, session) -> None:  # type: ignore[no-untyped-def]
    _shop, h, order = await _awaiting(client, session, method="cod")
    assert order["status"] == "PREPARING" and order["payment"] is None
