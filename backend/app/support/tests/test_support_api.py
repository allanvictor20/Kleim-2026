"""M10: report a problem → ticket → refund decision → finance marks paid; review rules."""

import pytest

from app.audit.service import search as audit_search
from app.payouts.tests.test_payouts_api import deliver
from tests.factories import auth, make_user
from tests.factories_orders import customer_with_bag, make_shop, place

pytestmark = pytest.mark.db


async def test_ticket_to_refund_flow(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    order = (await place(client, h, addr)).json()
    support, finance = await make_user(session, "support"), await make_user(session, "finance")

    r = await client.post(
        "/api/v1/support/tickets",
        json={"order_id": order["id"], "type": "damaged", "description": "Torn seam"},
        headers=h,
    )
    assert r.status_code == 201
    ticket = r.json()
    assert [t["id"] for t in (await client.get("/api/v1/support/tickets", headers=h)).json()] == [
        ticket["id"]
    ]

    url = f"/api/v1/ops/tickets/{ticket['id']}"
    taken = (await client.patch(url, json={"assign_to_me": True}, headers=auth(support))).json()
    assert taken["status"] == "in_progress" and taken["assigned_to"] == str(support.id)

    no_note = await client.patch(url, json={"status": "resolved"}, headers=auth(support))
    assert no_note.status_code == 422
    too_much = await client.patch(url, json={"refund_amount": order["total"] + 1}, headers=auth(support))
    assert too_much.status_code == 422

    done = await client.patch(
        url,
        json={"status": "resolved", "resolution": "Refund half", "refund_amount": 50000},
        headers=auth(support),
    )
    assert done.status_code == 200 and done.json()["refund_id"]
    assert await audit_search(session, action="ticket.update")

    refunds = (await client.get(f"/api/v1/ops/orders/{order['id']}/refunds", headers=auth(support))).json()
    assert refunds[0]["amount"] == 50000 and refunds[0]["status"] == "pending"
    denied = await client.post(
        f"/api/v1/finance/refunds/{refunds[0]['id']}/mark",
        json={"status": "succeeded"},
        headers=auth(support),
    )
    assert denied.status_code == 403
    paid = await client.post(
        f"/api/v1/finance/refunds/{refunds[0]['id']}/mark",
        json={"status": "succeeded", "reference": "MTN123"},
        headers=auth(finance),
    )
    assert paid.json()["status"] == "succeeded"


async def test_customer_cannot_ticket_someone_elses_order(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    order = (await place(client, h, addr)).json()
    stranger = await make_user(session, "customer")
    r = await client.post(
        "/api/v1/support/tickets", json={"order_id": order["id"], "type": "late"}, headers=auth(stranger)
    )
    assert r.status_code == 404


async def test_reviews_only_after_delivery(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    pending = (await place(client, h, addr)).json()
    early = await client.post("/api/v1/reviews", json={"order_id": pending["id"], "rating": 5}, headers=h)
    assert early.status_code == 409

    shop2, _rider, _rh, order = await deliver(client, session)
    from app.orders.models import Order

    customer_id = (await session.get(Order, order["id"])).customer_id  # type: ignore[union-attr]
    ch = auth(customer_id)
    body = {
        "order_id": order["id"],
        "product_id": str(shop2.product.id),
        "rating": 4,
        "comment": "Lovely fit",
    }
    assert (await client.post("/api/v1/reviews", json=body, headers=ch)).status_code == 201
    assert (await client.post("/api/v1/reviews", json=body, headers=ch)).status_code == 409

    listed = (await client.get(f"/api/v1/stores/{shop2.store.id}/reviews")).json()
    assert listed["average"] == 4.0 and len(listed["items"]) == 1

    admin = await make_user(session, "admin")
    hidden = await client.post(
        f"/api/v1/admin/reviews/{listed['items'][0]['id']}/moderate",
        json={"visible": False, "reason": "contains a phone number"},
        headers=auth(admin),
    )
    assert hidden.json()["status"] == "hidden"
    assert (await client.get(f"/api/v1/stores/{shop2.store.id}/reviews")).json()["items"] == []
