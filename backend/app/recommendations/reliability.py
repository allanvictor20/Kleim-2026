"""Seller reliability score 0–100 (SEL-10), recalculated nightly from order history. Pure.

Inputs over the last 30 days, per store: acceptance rate, median response time, stock-related rejections
and expiries. A prior of three quick acceptances keeps one bad day from sinking a new store.

score = 100 × (0.50·acceptance + 0.20·speed + 0.15·(1 − stock_rejection_rate) + 0.15·(1 − expiry_rate))
speed = 1 at or under 3 minutes, falling to 0 at the response window.
"""

from __future__ import annotations

import statistics
import uuid
from dataclasses import dataclass
from datetime import datetime

PRIOR_ACCEPTED = 3
PRIOR_RESPONSE_MIN = 2.0
FAST_MINUTES = 3.0
DECISIONS = ("ACCEPTED", "REJECTED", "EXPIRED")
STOCK_REASONS = ("out_of_stock", "stock", "sold_out")

HistoryRow = tuple[uuid.UUID, uuid.UUID, str | None, str, datetime, str | None, datetime]


@dataclass(frozen=True)
class Reliability:
    store_id: uuid.UUID
    score: int
    orders: int
    accepted: int
    rejected: int
    stock_rejections: int
    expired: int
    median_response_minutes: float | None

    @property
    def acceptance_rate(self) -> float:
        return self.accepted / self.orders if self.orders else 1.0


def compute(history: list[HistoryRow], window_minutes: int = 10) -> dict[uuid.UUID, Reliability]:
    """history rows: (order_id, store_id, from_status, to_status, at, reason, order_created_at)."""
    decided: dict[uuid.UUID, dict[uuid.UUID, tuple[str, str | None, float]]] = {}
    for order_id, store_id, _src, dst, at, reason, created in history:
        if dst not in DECISIONS:
            continue
        minutes = max(0.0, (at - created).total_seconds() / 60)
        decided.setdefault(store_id, {}).setdefault(order_id, (dst, reason, minutes))  # first decision wins

    out: dict[uuid.UUID, Reliability] = {}
    for store_id, orders in decided.items():
        accepted = sum(1 for d, _r, _m in orders.values() if d == "ACCEPTED")
        rejected = sum(1 for d, _r, _m in orders.values() if d == "REJECTED")
        stock = sum(
            1 for d, r, _m in orders.values() if d == "REJECTED" and (r or "").lower() in STOCK_REASONS
        )
        expired = sum(1 for d, _r, _m in orders.values() if d == "EXPIRED")
        responses = [m for d, _r, m in orders.values() if d in ("ACCEPTED", "REJECTED")]
        median = statistics.median(responses) if responses else None

        n = len(orders) + PRIOR_ACCEPTED
        acceptance = (accepted + PRIOR_ACCEPTED) / n
        speed_input = statistics.median(responses + [PRIOR_RESPONSE_MIN] * PRIOR_ACCEPTED)
        span = max(1.0, window_minutes - FAST_MINUTES)
        speed = 1.0 if speed_input <= FAST_MINUTES else max(0.0, 1 - (speed_input - FAST_MINUTES) / span)
        score = 100 * (0.50 * acceptance + 0.20 * speed + 0.15 * (1 - stock / n) + 0.15 * (1 - expired / n))
        out[store_id] = Reliability(
            store_id=store_id,
            score=max(0, min(100, round(score))),
            orders=len(orders),
            accepted=accepted,
            rejected=rejected,
            stock_rejections=stock,
            expired=expired,
            median_response_minutes=round(median, 1) if median is not None else None,
        )
    return out
