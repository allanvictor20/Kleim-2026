"""Every allowed and forbidden order transition (SDD §12.1), table-driven."""

import itertools

import pytest

from app.core.errors import DomainError
from app.orders.states import ORDER_STATES, TRANSITIONS, machine

ALLOWED = {
    ("PENDING_SELLER", "ACCEPTED"),
    ("PENDING_SELLER", "REJECTED"),
    ("PENDING_SELLER", "EXPIRED"),
    ("PENDING_SELLER", "CANCELLED_BY_CUSTOMER"),
    ("PENDING_SELLER", "CANCELLED"),
    ("ACCEPTED", "CONFIRMED"),
    ("ACCEPTED", "AWAITING_PAYMENT"),
    ("ACCEPTED", "CANCELLED"),
    ("AWAITING_PAYMENT", "CONFIRMED"),
    ("AWAITING_PAYMENT", "PAYMENT_FAILED"),
    ("AWAITING_PAYMENT", "CANCELLED"),
    ("CONFIRMED", "PREPARING"),
    ("CONFIRMED", "CANCELLED"),
    ("PREPARING", "READY_FOR_PICKUP"),
    ("PREPARING", "CANCELLED"),
    ("READY_FOR_PICKUP", "IN_TRANSIT"),
    ("READY_FOR_PICKUP", "CANCELLED"),
    ("IN_TRANSIT", "DELIVERED"),
    ("IN_TRANSIT", "PARTIALLY_DELIVERED"),
    ("IN_TRANSIT", "RETURNED"),
    ("IN_TRANSIT", "DELIVERY_FAILED"),
    ("DELIVERY_FAILED", "IN_TRANSIT"),
    ("DELIVERY_FAILED", "RETURNED"),
}


def test_sixteen_states() -> None:
    assert len(ORDER_STATES) == 16


@pytest.mark.parametrize(("src", "dst"), sorted(itertools.product(sorted(ORDER_STATES), repeat=2)))
def test_transition_table(src: str, dst: str) -> None:
    allowed = (src, dst) in ALLOWED
    assert machine.can(src, dst) is allowed
    if not allowed:
        with pytest.raises(DomainError) as exc:
            machine.check(src, dst)
        assert exc.value.code == "INVALID_TRANSITION"


def test_terminal_states_have_no_exits() -> None:
    terminal = {s for s, targets in TRANSITIONS.items() if not targets}
    assert terminal == {
        "DELIVERED",
        "PARTIALLY_DELIVERED",
        "RETURNED",
        "REJECTED",
        "EXPIRED",
        "CANCELLED_BY_CUSTOMER",
        "PAYMENT_FAILED",
        "CANCELLED",
    }


def test_customer_can_cancel_only_before_acceptance() -> None:
    cancellable = {s for s in ORDER_STATES if machine.can(s, "CANCELLED_BY_CUSTOMER")}
    assert cancellable == {"PENDING_SELLER"}
