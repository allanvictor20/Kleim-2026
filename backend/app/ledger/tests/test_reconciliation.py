"""Reconciliation on 50 seeded orders: full, partial return, all returned, failed, COD and mobile money.

Seller, rider and platform totals must match an independent calculation to the shilling (M9 exit).
"""

import random
import uuid
from collections import defaultdict
from typing import Any

import pytest

from app.ledger import rules
from app.pricing.calc import DeliveryRules, SettleLine, apply_bps, delivery_fee, settle

STORES = [uuid.UUID(int=i) for i in range(1, 6)]
RIDERS = [uuid.UUID(int=100 + i) for i in range(1, 4)]


def build_orders() -> list[dict]:  # type: ignore[type-arg]
    rnd = random.Random(42)
    outcomes = ["full"] * 25 + ["partial"] * 10 + ["all_returned"] * 8 + ["failed"] * 7
    orders = []
    for i, outcome in enumerate(outcomes):
        lines = [
            (rnd.choice([15000, 35000, 60000, 145000, 250000]), rnd.choice([1, 1, 2]))
            for _ in range(rnd.choice([1, 2, 3]))
        ]
        subtotal = sum(p * q for p, q in lines)
        discount = rnd.choice([0, 0, 5000, apply_bps(subtotal, 1000)])
        orders.append(
            {
                "store": STORES[i % 5],
                "rider": RIDERS[i % 3],
                "cod": i % 2 == 0,
                "outcome": outcome,
                "lines": lines,
                "fee": delivery_fee(rnd.randint(300, 14000), DeliveryRules()),
                "small": 1000 if subtotal < 20000 else 0,
                "discount": min(discount, subtotal),
                "funded_by": "seller" if i % 4 == 0 else "platform",
                "bps": [rnd.choice([1000, 1200, 1500]) for _ in lines],
            }
        )
    return orders


def kept_quantities(order: dict) -> list[int]:  # type: ignore[type-arg]
    if order["outcome"] in ("all_returned", "failed"):
        return [0 for _ in order["lines"]]
    if order["outcome"] == "partial":
        return [q - 1 if idx == 0 else q for idx, (_p, q) in enumerate(order["lines"])]
    return [q for _p, q in order["lines"]]


def test_fifty_orders_reconcile_to_the_shilling() -> None:
    balances: dict = defaultdict(int)  # type: ignore[type-arg]
    expected: dict[Any, int] = defaultdict(int)
    for order in build_orders():
        kept = kept_quantities(order)
        lines = [
            SettleLine(p, q, k, b) for (p, q), k, b in zip(order["lines"], kept, order["bps"], strict=True)
        ]
        full_total = sum(p * q for p, q in order["lines"]) - order["discount"] + order["fee"] + order["small"]
        postings = []
        if not order["cod"]:  # mobile money is paid before pickup
            postings.append(rules.payment_received(full_total))
        if order["outcome"] == "failed":
            earning = apply_bps(order["fee"], 8000)
            postings.append(
                rules.check(
                    [
                        (rules.platform("delivery_revenue"), earning),
                        (rules.rider_earnings(order["rider"]), -earning),
                    ]
                )
            )
            if not order["cod"]:
                postings.append(rules.refund_recorded(full_total, prepaid=True))
            expected[("rider", order["rider"])] += earning
        else:
            s = settle(
                lines,
                delivery_fee=order["fee"],
                small_order_fee=order["small"],
                discount=order["discount"],
                discount_funded_by=order["funded_by"],
                rider_share_bps=8000,
            )
            postings.append(
                rules.delivery_completed(
                    rules.DeliveryPosting(
                        store_id=order["store"],
                        rider_id=order["rider"],
                        cod=order["cod"],
                        customer_total=s.customer_total,
                        seller_net=s.seller_net,
                        commission=s.commission,
                        rider_earning=s.rider_earning,
                        delivery_fee_charged=s.delivery_fee,
                        small_order_fee=s.small_order_fee,
                        platform_discount=s.platform_discount,
                    )
                )
            )
            if not order["cod"] and full_total - s.customer_total > 0:
                postings.append(rules.refund_recorded(full_total - s.customer_total, prepaid=True))
            # independent expectation from first principles
            kept_value = sum(p * k for (p, _q), k in zip(order["lines"], kept, strict=True))
            commission = sum(
                apply_bps(p * k, b) for (p, _q), k, b in zip(order["lines"], kept, order["bps"], strict=True)
            )
            seller_disc = s.discount if order["funded_by"] == "seller" else 0
            expected[("seller", order["store"])] += kept_value - commission - seller_disc
            expected[("rider", order["rider"])] += apply_bps(order["fee"], 8000)
            expected["commission"] += commission
            if order["cod"]:
                expected[("cash", order["rider"])] += s.customer_total
        for tx in postings:
            assert sum(a for _k, a in tx) == 0  # every transaction balances
            for key, amount in tx:
                balances[key] += amount

    for store in STORES:
        assert -balances[rules.seller(store)] == expected[("seller", store)]
    for rider in RIDERS:
        assert -balances[rules.rider_earnings(rider)] == expected[("rider", rider)]
        assert balances[rules.rider_cash(rider)] == expected[("cash", rider)]
    assert -balances[rules.platform("commission_revenue")] == expected["commission"]
    assert balances[rules.platform("customer_prepaid")] == 0  # every prepaid shilling is used or refunded
    assert sum(balances.values()) == 0


def test_unbalanced_transaction_rejected() -> None:
    with pytest.raises(rules.Unbalanced):
        rules.check([(rules.platform("cash"), 1000), (rules.seller(STORES[0]), -999)])


def test_payout_and_remittance_rules() -> None:
    rider = RIDERS[0]
    assert rules.cash_remitted(rider, 50000) == [
        (rules.platform("cash"), 50000),
        (rules.rider_cash(rider), -50000),
    ]
    assert rules.rider_netting(rider, 3000)[0] == (rules.rider_earnings(rider), 3000)
    assert rules.payout_paid(rules.seller(STORES[0]), 127600)[1] == (rules.platform("cash"), -127600)
    assert rules.display("payable", -127600) == 127600 and rules.display("cash_held", 5000) == 5000
