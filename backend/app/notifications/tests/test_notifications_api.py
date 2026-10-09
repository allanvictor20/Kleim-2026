"""New-order SMS to the seller, inbox, and SMS outage never failing the order (NFR-02)."""

import uuid

import pytest
from sqlalchemy import select

from app.notifications.models import Notification
from app.notifications.service import send
from tests.factories_orders import customer_with_bag, make_shop, place

pytestmark = pytest.mark.db


class BrokenSms:
    async def send(self, to: str, message: str) -> str:
        raise RuntimeError("Africa's Talking is down")


async def test_seller_gets_sms_for_new_order(client, session, fakes) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    order = (await place(client, h, addr)).json()
    rows = (await session.scalars(select(Notification).where(Notification.user_id == shop.seller.id))).all()
    sms = next(n for n in rows if n.channel == "sms")
    assert sms.status == "queued" and order["code"] in sms.body
    assert ("send_notification", (str(sms.id),)) in fakes.jobs.calls
    assert await send(session, sms.id) == "sent"
    assert fakes.sms.last_to(shop.seller.phone).startswith("Kleim: new order")
    inbox = (await client.get("/api/v1/notifications", headers=shop.seller_h)).json()
    assert inbox["unread"] >= 1 and inbox["items"][0]["type"] == "order.placed"
    nid = inbox["items"][0]["id"]
    assert (await client.post(f"/api/v1/notifications/{nid}/read", headers=shop.seller_h)).status_code == 204


async def test_sms_outage_does_not_fail_the_order(client, session, fakes) -> None:  # type: ignore[no-untyped-def]
    from app.integrations.sms import set_sms

    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    set_sms(BrokenSms())
    r = await place(client, h, addr)
    assert r.status_code == 201
    sms = await session.scalar(
        select(Notification).where(Notification.user_id == shop.seller.id, Notification.channel == "sms")
    )
    with pytest.raises(RuntimeError):
        await send(session, sms.id)  # the worker retries with backoff
    session.expire_all()
    assert (await session.get(Notification, sms.id)).status == "queued"


async def test_cannot_read_someone_elses_notification(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    await place(client, h, addr)
    seller_note = (await client.get("/api/v1/notifications", headers=shop.seller_h)).json()["items"][0]["id"]
    assert (await client.post(f"/api/v1/notifications/{seller_note}/read", headers=h)).status_code == 404
    assert (await client.post(f"/api/v1/notifications/{uuid.uuid4()}/read", headers=h)).status_code == 404
