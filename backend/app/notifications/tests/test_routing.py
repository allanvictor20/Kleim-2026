"""Routing table and templates for every event in the SDD §18 matrix."""

import pytest

from app.notifications.routing import MATRIX, render

CTX = {
    "order_id": "o1",
    "code": "K7M4QX",
    "store_name": "Bella Boutique",
    "items": "1x Kitenge wrap dress M",
    "window": 10,
    "promised_by": "2026-10-02T14:40:00+00:00",
    "dropoff_code": "7305",
    "earning": 4800,
    "amount_paid": 151000,
    "amount": 250000,
    "reference": "MP123",
    "role": "seller",
}


@pytest.mark.parametrize(
    ("event", "audience"), [(e, r.audience) for e, routes in MATRIX.items() for r in routes]
)
def test_every_route_renders(event: str, audience: str) -> None:
    msg = render(event, audience, CTX)
    assert msg.title and msg.body
    if msg.sms:
        assert msg.sms.startswith("Kleim:")
        assert len(msg.sms) <= 160
        for private in ("Kikoni", "landmark", "gate", "MTN", "PIN"):
            assert private not in msg.sms  # no addresses or payment details in SMS


def test_matrix_matches_sdd_for_key_events() -> None:
    seller_new = next(r for r in MATRIX["order.placed"] if r.audience == "seller")
    assert set(seller_new.channels) == {"sms", "in_app", "push"} and seller_new.critical
    assert {r.audience for r in MATRIX["order.delivered"]} == {"customer", "seller", "rider"}
    assert "sms" in next(r for r in MATRIX["order.rejected"] if r.audience == "customer").channels
    assert MATRIX["seller.reminder"][0].channels[0] == "sms"


def test_rider_arriving_sms_carries_the_dropoff_code() -> None:
    msg = render("order.in_transit", "customer", CTX)
    assert msg.sms and "7305" in msg.sms
    assert "5:40 pm" in msg.body
