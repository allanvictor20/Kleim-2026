"""Delivery state machine: SDD §12.2 plus the transitions the spec'd flows need (ADR-014).

Additions: PARTIALLY_DELIVERED → RETURNING (declined items go back), FAILED → EN_ROUTE (ops reattempt),
FAILED → RETURNING (ops return), ACCEPTED/AT_PICKUP → UNASSIGNED (ops reassignment before pickup).
"""

from __future__ import annotations

from app.core.state_machine import StateMachine

TRANSITIONS: dict[str, set[str]] = {
    "UNASSIGNED": {"OFFERED", "ACCEPTED", "CANCELLED"},
    "OFFERED": {"ACCEPTED", "UNASSIGNED", "CANCELLED"},
    "ACCEPTED": {"AT_PICKUP", "UNASSIGNED", "CANCELLED"},
    "AT_PICKUP": {"PICKED_UP", "UNASSIGNED", "CANCELLED"},
    "PICKED_UP": {"EN_ROUTE", "FAILED"},
    "EN_ROUTE": {"AT_DROPOFF", "FAILED"},
    "AT_DROPOFF": {"DELIVERED", "PARTIALLY_DELIVERED", "RETURNING", "FAILED"},
    "PARTIALLY_DELIVERED": {"RETURNING"},
    "RETURNING": {"RETURNED_TO_SELLER"},
    "FAILED": {"EN_ROUTE", "RETURNING"},
    "DELIVERED": set(),
    "RETURNED_TO_SELLER": set(),
    "CANCELLED": set(),
}

DELIVERY_STATES = frozenset(TRANSITIONS)
RIDER_ACTIVE = frozenset(
    {
        "ACCEPTED",
        "AT_PICKUP",
        "PICKED_UP",
        "EN_ROUTE",
        "AT_DROPOFF",
        "PARTIALLY_DELIVERED",
        "RETURNING",
        "FAILED",
    }
)
AFTER_PICKUP = frozenset(
    {"PICKED_UP", "EN_ROUTE", "AT_DROPOFF", "PARTIALLY_DELIVERED", "RETURNING", "FAILED"}
)
FAIL_REASONS = {"unreachable", "refused", "unsafe", "other"}

# The next physical action is the rider screen title (Style Guide §6.3).
NEXT_ACTION = {
    "OFFERED": "New delivery offer",
    "ACCEPTED": "Head to the store",
    "AT_PICKUP": "Collect the items",
    "PICKED_UP": "Head to the customer",
    "EN_ROUTE": "Head to the customer",
    "AT_DROPOFF": "Hand over the items",
    "PARTIALLY_DELIVERED": "Return the declined items",
    "RETURNING": "Return items to the store",
    "FAILED": "Wait for Kleim support",
    "DELIVERED": "Delivered",
    "RETURNED_TO_SELLER": "Returned to the store",
    "CANCELLED": "Cancelled",
    "UNASSIGNED": "Finding a rider",
}

machine = StateMachine("delivery", TRANSITIONS)
