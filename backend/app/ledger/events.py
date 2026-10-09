"""Posting rules run inside the transaction of the event that caused them (NFR-03)."""

from app.core.events import EventBus
from app.ledger import service


def register(bus: EventBus) -> None:
    bus.on("payment.succeeded", service.on_payment_succeeded)
    bus.on("delivery.completed", service.on_delivery_completed)
    bus.on("refund.recorded", service.on_refund_recorded)
    bus.on("refund.succeeded", service.on_refund_succeeded)
