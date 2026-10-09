"""Posting rules (SDD §4.3, ADR-007). Pure functions: each returns balanced lines.

Sign convention: debit is positive, credit is negative. Liabilities owed to sellers and riders carry
credit (negative) balances; ``display`` flips them so people see positive amounts owed.

Accounts are keyed (owner_type, owner_id, account_type):

* ("platform", None, …): provider_clearing, cash, commission_revenue, delivery_revenue, fee_revenue,
  discount_expense, customer_prepaid, refunds_payable, refund_expense
* ("seller", store_id, "payable")
* ("rider", rider_id, "earnings") and ("rider", rider_id, "cash_held")
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

AccountKey = tuple[str, uuid.UUID | None, str]
Line = tuple[AccountKey, int]


class Unbalanced(Exception):
    pass


def platform(account_type: str) -> AccountKey:
    return ("platform", None, account_type)


def seller(store_id: uuid.UUID) -> AccountKey:
    return ("seller", store_id, "payable")


def rider_earnings(rider_id: uuid.UUID) -> AccountKey:
    return ("rider", rider_id, "earnings")


def rider_cash(rider_id: uuid.UUID) -> AccountKey:
    return ("rider", rider_id, "cash_held")


def check(lines: list[Line]) -> list[Line]:
    """Drop zero lines and reject anything that does not sum to zero."""
    kept = [(k, a) for k, a in lines if a != 0]
    total = sum(a for _k, a in kept)
    if total != 0:
        raise Unbalanced(f"Transaction does not balance: {total:+d}")
    return kept


@dataclass(frozen=True)
class DeliveryPosting:
    store_id: uuid.UUID
    rider_id: uuid.UUID | None
    cod: bool
    customer_total: int
    seller_net: int
    commission: int
    rider_earning: int
    delivery_fee_charged: int
    small_order_fee: int
    platform_discount: int


def payment_received(amount: int) -> list[Line]:
    """Mobile money arrives: the platform holds it for the customer until delivery."""
    return check([(platform("provider_clearing"), amount), (platform("customer_prepaid"), -amount)])


def delivery_completed(p: DeliveryPosting) -> list[Line]:
    """Seller receivable, commission, rider earning, platform delivery share and fees (SDD §4.2)."""
    source = rider_cash(p.rider_id) if p.cod and p.rider_id else platform("customer_prepaid")
    lines: list[Line] = [
        (source, p.customer_total),
        (platform("discount_expense"), p.platform_discount),
        (seller(p.store_id), -p.seller_net),
        (platform("commission_revenue"), -p.commission),
        (platform("fee_revenue"), -p.small_order_fee),
        (platform("delivery_revenue"), -(p.delivery_fee_charged - p.rider_earning)),
    ]
    if p.rider_id:
        lines.append((rider_earnings(p.rider_id), -p.rider_earning))
    else:  # no rider to pay (should not happen); the platform keeps the full fee
        lines.append((platform("delivery_revenue"), -p.rider_earning))
    return check(lines)


def refund_recorded(amount: int, prepaid: bool) -> list[Line]:
    """Prepaid money goes back to the customer; other refunds are a platform expense."""
    source = platform("customer_prepaid") if prepaid else platform("refund_expense")
    return check([(source, amount), (platform("refunds_payable"), -amount)])


def refund_paid(amount: int, prepaid: bool) -> list[Line]:
    out = platform("provider_clearing") if prepaid else platform("cash")
    return check([(platform("refunds_payable"), amount), (out, -amount)])


def cash_remitted(rider_id: uuid.UUID, amount: int) -> list[Line]:
    """Rider hands COD cash to the platform (SDD §4.5)."""
    return check([(platform("cash"), amount), (rider_cash(rider_id), -amount)])


def rider_netting(rider_id: uuid.UUID, amount: int) -> list[Line]:
    """Earnings due are netted against cash held before a rider payout (SDD §4.5)."""
    return check([(rider_earnings(rider_id), amount), (rider_cash(rider_id), -amount)])


def payout_paid(account: AccountKey, amount: int) -> list[Line]:
    return check([(account, amount), (platform("cash"), -amount)])


def display(account_type: str, balance: int) -> int:
    """Liabilities and revenue are shown as positive amounts."""
    liability = account_type in {
        "payable",
        "earnings",
        "customer_prepaid",
        "refunds_payable",
        "commission_revenue",
        "delivery_revenue",
        "fee_revenue",
    }
    return -balance if liability else balance
