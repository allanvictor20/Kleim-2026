"""Pure money arithmetic in integer UGX (ADR-002). No I/O; every rule is table-tested.

Percentages are basis points (1200 = 12%). Rounding is half up, at one place: ``round_half_up``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


def round_half_up(numerator: int, denominator: int) -> int:
    """Integer division rounding halves away from zero (for non-negative inputs: up)."""
    if denominator <= 0:
        raise ValueError("denominator must be positive")
    if numerator < 0:
        return -round_half_up(-numerator, denominator)
    return (2 * numerator + denominator) // (2 * denominator)


def apply_bps(amount: int, bps: int) -> int:
    return round_half_up(amount * bps, 10_000)


def round_to_step(amount: int, step: int) -> int:
    return round_half_up(amount, step) * step


@dataclass(frozen=True)
class DeliveryRules:
    base_fee: int = 2500
    per_km: int = 1000
    min_fee: int = 3000
    max_fee: int = 15000
    rounding: int = 500
    road_factor_pct: int = 130


def billable_distance_m(road_m: int | None, straight_m: float, road_factor_pct: int) -> int:
    """Road distance when the maps provider answers; otherwise straight line × factor (SDD §14)."""
    if road_m is not None:
        return road_m
    return round_half_up(int(round(straight_m)) * road_factor_pct, 100)


def delivery_fee(distance_m: int, rules: DeliveryRules, surcharge: int = 0) -> int:
    """base + per_km × km + zone surcharge, rounded to the step, within min and max caps."""
    raw_thousandths = rules.base_fee * 1000 + rules.per_km * distance_m + surcharge * 1000
    raw = round_half_up(raw_thousandths, 1000)
    fee = round_to_step(raw, rules.rounding)
    return max(rules.min_fee, min(rules.max_fee, fee))


@dataclass(frozen=True)
class CouponRules:
    code: str
    type: str  # percent | fixed
    value: int  # percent: basis points; fixed: UGX
    min_subtotal: int | None
    funded_by: str  # platform | seller
    max_uses: int | None
    per_user_limit: int | None
    starts_at: datetime | None
    ends_at: datetime | None
    active: bool


class CouponRejected(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def coupon_discount(coupon: CouponRules, subtotal: int, *, at: datetime, uses: int, uses_by_user: int) -> int:
    if not coupon.active:
        raise CouponRejected("This code is no longer active")
    if coupon.starts_at and at < coupon.starts_at:
        raise CouponRejected("This code isn’t active yet")
    if coupon.ends_at and at >= coupon.ends_at:
        raise CouponRejected("This code has expired")
    if coupon.max_uses is not None and uses >= coupon.max_uses:
        raise CouponRejected("This code has been fully used")
    if coupon.per_user_limit is not None and uses_by_user >= coupon.per_user_limit:
        raise CouponRejected("You’ve already used this code")
    if coupon.min_subtotal and subtotal < coupon.min_subtotal:
        raise CouponRejected(f"Spend at least UGX {coupon.min_subtotal:,} to use this code")
    amount = apply_bps(subtotal, coupon.value) if coupon.type == "percent" else coupon.value
    return max(0, min(amount, subtotal))


@dataclass(frozen=True)
class Totals:
    subtotal: int
    delivery_fee: int
    small_order_fee: int
    discount: int
    total: int


def totals(
    subtotal: int, delivery: int, discount: int, *, small_order_threshold: int, small_order_fee: int
) -> Totals:
    small = small_order_fee if 0 < subtotal < small_order_threshold else 0
    discount = min(discount, subtotal)
    return Totals(subtotal, delivery, small, discount, subtotal + delivery + small - discount)


@dataclass(frozen=True)
class SettleLine:
    unit_price: int
    quantity: int
    kept_quantity: int
    commission_bps: int


@dataclass(frozen=True)
class Settlement:
    """What the customer pays and who earns what once door outcomes are known (SDD §4.2, ORD-05)."""

    kept_subtotal: int
    discount: int
    delivery_fee: int
    small_order_fee: int
    customer_total: int
    commission: int
    seller_discount: int
    platform_discount: int
    seller_net: int
    rider_earning: int
    platform_delivery_share: int
    returned_value: int
    lines_commission: list[int] = field(default_factory=list)


def settle(
    lines: list[SettleLine],
    *,
    delivery_fee: int,
    small_order_fee: int,
    discount: int,
    discount_funded_by: str,
    rider_share_bps: int,
    return_trip_fee: int = 0,
) -> Settlement:
    """Customer pays only for kept items; the discount shrinks pro rata with the kept share.

    If nothing is kept the delivery and small-order fees are waived (free return trips during the
    pilot, Appendix C #3) unless ``return_trip_fee`` is set. The rider is paid for the trip either way.
    """
    full = sum(line.unit_price * line.quantity for line in lines)
    kept = sum(line.unit_price * line.kept_quantity for line in lines)
    nothing_kept = kept == 0
    kept_discount = 0 if full == 0 else min(kept, round_half_up(discount * kept, full))
    lines_commission = [
        apply_bps(line.unit_price * line.kept_quantity, line.commission_bps) for line in lines
    ]
    commission = sum(lines_commission)
    fee = return_trip_fee if nothing_kept else delivery_fee
    small = 0 if nothing_kept else small_order_fee
    seller_discount = kept_discount if discount_funded_by == "seller" else 0
    platform_discount = kept_discount - seller_discount
    rider = apply_bps(delivery_fee, rider_share_bps)
    return Settlement(
        kept_subtotal=kept,
        discount=kept_discount,
        delivery_fee=fee,
        small_order_fee=small,
        customer_total=kept - kept_discount + fee + small,
        commission=commission,
        seller_discount=seller_discount,
        platform_discount=platform_discount,
        seller_net=kept - commission - seller_discount,
        rider_earning=rider,
        platform_delivery_share=fee - rider,
        returned_value=full - kept,
        lines_commission=lines_commission,
    )
