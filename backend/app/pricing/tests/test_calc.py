"""Table-driven pricing tests (Implementation Plan M4: 0.5, 3.4, 7.9 and 15 km; caps; rounding)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.pricing.calc import (
    CouponRejected,
    CouponRules,
    DeliveryRules,
    SettleLine,
    apply_bps,
    billable_distance_m,
    coupon_discount,
    delivery_fee,
    round_half_up,
    settle,
    totals,
)

RULES = DeliveryRules()  # Appendix C defaults: 2,500 + 1,000/km, min 3,000, max 15,000, step 500


@pytest.mark.parametrize(
    ("distance_m", "surcharge", "expected"),
    [
        (500, 0, 3000),  # 2,500 + 500 = 3,000
        (3400, 0, 6000),  # 5,900 rounds up to 6,000 (API example)
        (7900, 0, 10500),  # 10,400 -> 10,500
        (15000, 0, 15000),  # 17,500 capped at 15,000
        (0, 0, 3000),  # minimum
        (250, 0, 3000),  # 2,750 -> 3,000 (rounding then minimum)
        (2240, 0, 4500),  # 4,740 -> 4,500 (rounds down below the half step)
        (2250, 0, 5000),  # 4,750 -> 5,000 (half rounds up)
        (3400, 1000, 7000),  # zone surcharge added before rounding
        (12000, 2000, 15000),  # surcharge cannot break the cap
    ],
)
def test_delivery_fee_table(distance_m: int, surcharge: int, expected: int) -> None:
    assert delivery_fee(distance_m, RULES, surcharge) == expected


def test_fee_rules_come_from_config() -> None:
    rules = DeliveryRules(base_fee=3000, per_km=1500, min_fee=4000, max_fee=20000, rounding=1000)
    assert delivery_fee(3400, rules) == 8000  # 8,100 -> 8,000


def test_straight_line_fallback_uses_road_factor() -> None:
    assert billable_distance_m(None, 2615.4, 130) == 3400
    assert billable_distance_m(3100, 2615.4, 130) == 3100  # road distance wins when known


def test_rounding_helpers() -> None:
    assert round_half_up(5, 2) == 3
    assert round_half_up(4, 2) == 2
    assert round_half_up(-5, 2) == -3
    assert apply_bps(145000, 1200) == 17400
    assert apply_bps(12345, 1200) == 1481  # 1,481.4 -> 1,481


NOW = datetime(2026, 10, 2, 12, tzinfo=UTC)


def coupon(**kw) -> CouponRules:  # type: ignore[no-untyped-def]
    base = {
        "code": "KLEIM10",
        "type": "percent",
        "value": 1000,
        "min_subtotal": 50000,
        "funded_by": "platform",
        "max_uses": 100,
        "per_user_limit": 1,
        "starts_at": NOW - timedelta(days=1),
        "ends_at": NOW + timedelta(days=1),
        "active": True,
    }
    base.update(kw)
    return CouponRules(**base)  # type: ignore[arg-type]


def test_percent_and_fixed_coupons() -> None:
    assert coupon_discount(coupon(), 145000, at=NOW, uses=0, uses_by_user=0) == 14500
    assert coupon_discount(coupon(type="fixed", value=5000), 145000, at=NOW, uses=0, uses_by_user=0) == 5000
    assert (
        coupon_discount(
            coupon(type="fixed", value=90000, min_subtotal=None), 60000, at=NOW, uses=0, uses_by_user=0
        )
        == 60000
    )  # never more than the subtotal


@pytest.mark.parametrize(
    ("override", "subtotal", "uses", "by_user", "reason"),
    [
        ({"ends_at": NOW}, 145000, 0, 0, "expired"),
        ({"starts_at": NOW + timedelta(hours=1)}, 145000, 0, 0, "isn’t active yet"),
        ({"active": False}, 145000, 0, 0, "no longer active"),
        ({}, 40000, 0, 0, "Spend at least"),
        ({}, 145000, 100, 0, "fully used"),
        ({}, 145000, 3, 1, "already used"),
    ],
)
def test_coupon_edge_cases(override: dict, subtotal: int, uses: int, by_user: int, reason: str) -> None:  # type: ignore[type-arg]
    with pytest.raises(CouponRejected) as exc:
        coupon_discount(coupon(**override), subtotal, at=NOW, uses=uses, uses_by_user=by_user)
    assert reason in exc.value.reason


def test_small_order_fee() -> None:
    assert totals(15000, 3000, 0, small_order_threshold=20000, small_order_fee=1000).total == 19000
    assert totals(20000, 3000, 0, small_order_threshold=20000, small_order_fee=1000).small_order_fee == 0


# Ten sample carts: (unit prices x qty, km, coupon discount) -> expected total, checked by hand.
SAMPLE_CARTS = [
    ([(145000, 1)], 3400, 0, 151000),
    ([(55000, 2)], 500, 0, 113000),
    ([(35000, 1)], 7900, 0, 45500),
    ([(15000, 1)], 1000, 0, 19500),  # 15,000 + 3,500 + 1,000 small-order fee
    ([(380000, 1), (40000, 1)], 15000, 0, 435000),
    ([(60000, 1), (60000, 1)], 2250, 12000, 113000),
    ([(250000, 1)], 12000, 25000, 239500),  # fee 14,500
    ([(45000, 3)], 4100, 0, 141500),  # 6,600 rounds to 6,500
    ([(19500, 1)], 0, 0, 23500),
    ([(120000, 1), (65000, 2)], 6000, 5000, 253500),
]


@pytest.mark.parametrize(("lines", "km_m", "discount", "expected"), SAMPLE_CARTS)
def test_quote_matches_manual_calculation(lines: list, km_m: int, discount: int, expected: int) -> None:  # type: ignore[type-arg]
    subtotal = sum(p * q for p, q in lines)
    fee = delivery_fee(km_m, RULES)
    assert (
        totals(subtotal, fee, discount, small_order_threshold=20000, small_order_fee=1000).total == expected
    )


def test_settle_full_delivery() -> None:
    s = settle(
        [SettleLine(145000, 1, 1, 1200)],
        delivery_fee=6000,
        small_order_fee=0,
        discount=0,
        discount_funded_by="platform",
        rider_share_bps=8000,
    )
    assert (s.customer_total, s.commission, s.seller_net, s.rider_earning, s.platform_delivery_share) == (
        151000,
        17400,
        127600,
        4800,
        1200,
    )


def test_settle_partial_return_pays_only_kept_items() -> None:
    lines = [SettleLine(100000, 1, 1, 1200), SettleLine(50000, 1, 0, 1200)]
    s = settle(
        lines,
        delivery_fee=5000,
        small_order_fee=0,
        discount=15000,
        discount_funded_by="seller",
        rider_share_bps=8000,
    )
    assert s.kept_subtotal == 100000 and s.returned_value == 50000
    assert s.discount == 10000  # two thirds of the discount
    assert s.customer_total == 95000
    assert s.seller_net == 100000 - 12000 - 10000


def test_settle_everything_returned_waives_fees_but_pays_rider() -> None:
    s = settle(
        [SettleLine(80000, 2, 0, 1200)],
        delivery_fee=6000,
        small_order_fee=0,
        discount=8000,
        discount_funded_by="platform",
        rider_share_bps=8000,
    )
    assert s.customer_total == 0 and s.commission == 0 and s.seller_net == 0
    assert s.rider_earning == 4800 and s.platform_delivery_share == -4800
