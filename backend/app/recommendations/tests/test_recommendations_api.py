"""M11 end to end: feed with reasons, style quiz, seller reliability card, jobs."""

from datetime import timedelta

import pytest

from app.core import clock
from app.notifications.models import Notification
from app.recommendations import service
from app.stores.models import Store
from tests.factories import auth, make_user
from tests.factories_catalog import make_product, make_store, make_zone
from tests.factories_orders import customer_with_bag, make_shop, place

pytestmark = pytest.mark.db


async def test_anonymous_feed_and_occasion(client, session) -> None:  # type: ignore[no-untyped-def]
    seller = await make_user(session, "customer", "seller")
    store = await make_store(session, seller)
    await make_zone(session)
    await make_product(session, store, name="Wedding gomesi", occasions=["wedding"])
    await make_product(session, store, name="Casual tee", occasions=["casual"], price=30000)

    feed = await client.get("/api/v1/recommendations")
    assert feed.status_code == 200 and feed.json()["personalised"] is False
    assert len(feed.json()["items"]) == 2

    occ = await client.post("/api/v1/recommendations/occasion", json={"occasion": "wedding"})
    items = occ.json()["items"]
    assert [i["name"] for i in items] == ["Wedding gomesi"]
    assert "Fits wedding" in items[0]["reasons"]
    bad = await client.post("/api/v1/recommendations/occasion", json={"occasion": "moon-landing"})
    assert bad.status_code == 422


async def test_style_quiz_personalises_reasons(client, session) -> None:  # type: ignore[no-untyped-def]
    seller = await make_user(session, "customer", "seller")
    store = await make_store(session, seller)
    await make_zone(session)
    await make_product(session, store, name="Elegant dress", styles=["elegant"], stock={("M", "red"): 2})
    await make_product(session, store, name="Street jacket", styles=["street"], stock={("L", "black"): 2})
    customer = await make_user(session, "customer")
    h = auth(customer)
    quiz = {
        "styles": ["elegant"],
        "colours": ["red"],
        "usual_size": "M",
        "budget_max": 200000,
        "occasions": ["wedding"],
    }
    r = await client.post("/api/v1/me/style-quiz", json=quiz, headers=h)
    assert r.status_code == 200 and r.json()["profile"]["usual_size"] == "M"
    bad = await client.post("/api/v1/me/style-quiz", json={**quiz, "styles": ["not-a-style"]}, headers=h)
    assert bad.status_code == 422

    feed = (await client.get("/api/v1/recommendations", headers=h)).json()
    assert feed["personalised"] is True
    top = feed["items"][0]
    assert top["name"] == "Elegant dress"
    assert {"Elegant style", "Your size"} <= set(top["reasons"])


async def test_seller_reliability_card_and_nightly_job(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session, stock={("M", "red"): 10})
    for _ in range(4):
        h, addr = await customer_with_bag(client, session, shop)
        order = (await place(client, h, addr)).json()
        await client.post(
            f"/api/v1/seller/orders/{order['id']}/reject",
            json={"reason": "out_of_stock"},
            headers=shop.seller_h,
        )
    scores = await service.refresh_reliability(session)
    assert scores[shop.store.id] < 100
    session.expire_all()
    assert (await session.get(Store, shop.store.id)).reliability_score == scores[shop.store.id]  # type: ignore[union-attr]

    card = (await client.get("/api/v1/seller/reliability", headers=shop.seller_h)).json()[0]
    assert card["stock_rejections"] == 4 and card["score"] == scores[shop.store.id]
    assert card["active_products"] == 1


async def test_stock_reminder_once_per_day(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    shop.product.stock_confirmed_at = clock.now() - timedelta(days=2)
    await session.commit()
    assert await service.send_stock_reminders(session) == 1
    assert await service.send_stock_reminders(session) == 0
    r = await client.post("/api/v1/seller/stock/confirm", json={}, headers=shop.seller_h)
    assert r.status_code in (200, 204)
    card = (await client.get("/api/v1/seller/reliability", headers=shop.seller_h)).json()[0]
    assert card["confirmed_today"] is True and card["stale_products"] == 0


async def test_missed_promise_notifies_customer_once(client, session) -> None:  # type: ignore[no-untyped-def]
    shop = await make_shop(session)
    h, addr = await customer_with_bag(client, session, shop)
    order = (await place(client, h, addr)).json()
    await client.post(f"/api/v1/seller/orders/{order['id']}/accept", headers=shop.seller_h)
    clock.set_now(clock.now() + timedelta(hours=12))
    assert await service.notify_missed_promises(session) == 1
    assert await service.notify_missed_promises(session) == 0
    from sqlalchemy import select

    rows = (await session.scalars(select(Notification).where(Notification.type == "promise.missed"))).all()
    assert rows and all(n.title == "Running late" for n in rows)


async def test_popularity_job_feeds_ranking(client, session) -> None:  # type: ignore[no-untyped-def]
    seller = await make_user(session, "customer", "seller")
    store = await make_store(session, seller)
    await make_zone(session)
    a = await make_product(session, store, name="A dress")
    b = await make_product(session, store, name="B dress")
    for _ in range(5):
        await client.post(
            "/api/v1/events",
            json={
                "event_type": "add_to_cart",
                "target_type": "product",
                "target_id": str(b.id),
                "position": 1,
            },
        )
    assert await service.refresh_popularity(session) >= 1
    names = [i["name"] for i in (await client.get("/api/v1/recommendations")).json()["items"]]
    assert names.index("B dress") < names.index("A dress")
    assert a.id != b.id
