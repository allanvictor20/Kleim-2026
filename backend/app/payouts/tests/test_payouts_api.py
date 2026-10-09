"""M9 end to end: balanced postings for a delivered COD order; hold, batch, mark paid, remittance,
cash limit."""

from datetime import timedelta

import pytest

from app.audit.service import search as audit_search
from app.core import clock
from app.delivery import codes
from app.delivery.service import cod_allowed
from app.delivery.tests.test_delivery_api import delivery_of, make_rider, ready_order
from app.ledger.service import rider_cash_held, unbalanced_transactions
from tests.factories import auth, make_user

pytestmark = pytest.mark.db


async def deliver(client, session):  # type: ignore[no-untyped-def]
    rider, rh = await make_rider(session)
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
    await client.post(f"/api/v1/rider/deliveries/{did}/arrive", json={"stage": "dropoff"}, headers=rh)
    await client.post(
        f"/api/v1/rider/deliveries/{did}/complete",
        json={"code": codes.reveal(d.id, "dropoff", d.dropoff_code_hash)},
        headers=rh,
    )
    return shop, rider, rh, order


async def test_delivered_order_posts_and_payout_flow(client, session) -> None:  # type: ignore[no-untyped-def]
    shop, rider, rh, order = await deliver(client, session)
    assert await unbalanced_transactions(session) == []
    balance = (await client.get("/api/v1/seller/balance", headers=shop.seller_h)).json()
    net = 145000 - 17400  # sale minus 12% commission
    assert balance["payable_total"] == net and balance["held"] == net and balance["available"] == 0
    earnings = (await client.get("/api/v1/rider/earnings", headers=rh)).json()
    assert earnings["cash_held"] == order["total"] and earnings["today"] == order["delivery_fee"] * 8 // 10

    finance = await make_user(session, "finance")
    fh = auth(finance)
    clock.set_now(clock.now() + timedelta(hours=49))  # past the holding period
    assert (await client.get("/api/v1/seller/balance", headers=shop.seller_h)).json()["available"] == net
    batch = (await client.post("/api/v1/finance/payouts/batch", headers=fh)).json()
    seller_payout = next(p for p in batch["payouts"] if p["beneficiary_type"] == "seller")
    assert seller_payout["amount"] == net
    assert not any(p["beneficiary_type"] == "rider" for p in batch["payouts"])  # earnings netted against cash
    paid = await client.post(
        f"/api/v1/finance/payouts/{seller_payout['id']}/mark-paid",
        json={"reference": "MP240101.1234"},
        headers=fh,
    )
    assert paid.json()["status"] == "paid"
    after = (await client.get("/api/v1/seller/balance", headers=shop.seller_h)).json()
    assert after["payable_total"] == 0 and after["paid_total"] == net
    assert await audit_search(session, action="payout.mark_paid")
    breakdown = (await client.get("/api/v1/seller/payouts", headers=shop.seller_h)).json()
    assert breakdown["orders"][0]["net"] == net

    held = await rider_cash_held(session, rider.id)
    r = await client.post(
        "/api/v1/finance/remittances",
        headers=fh,
        json={"rider_id": str(rider.id), "amount": held, "method": "mtn", "reference": "R1"},
    )
    assert r.status_code == 201
    assert await rider_cash_held(session, rider.id) == 0
    assert await unbalanced_transactions(session) == []


async def test_cash_limit_blocks_cod_offers(client, session) -> None:  # type: ignore[no-untyped-def]
    _shop, rider, _rh, order = await deliver(client, session)
    from app.delivery.models import RiderProfile

    profile = await session.get(RiderProfile, rider.id)
    profile.cash_limit = order["total"] + 1000
    await session.commit()
    assert await cod_allowed(session, rider.id, 500) is True
    assert await cod_allowed(session, rider.id, 5000) is False


async def test_finance_endpoints_need_finance_role(client, session) -> None:  # type: ignore[no-untyped-def]
    support = await make_user(session, "support")
    assert (await client.post("/api/v1/finance/payouts/batch", headers=auth(support))).status_code == 403
    assert (await client.get("/api/v1/finance/reports/ledger", headers=auth(support))).status_code == 403
