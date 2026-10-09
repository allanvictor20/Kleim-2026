"""Tracking fans domain events out to order streams after commit and keeps rider location history."""

from app.core.events import EventBus
from app.tracking import service


def register(bus: EventBus) -> None:
    bus.after_commit("order.status_changed", service.on_order_status)
    bus.after_commit("delivery.status_changed", service.on_delivery_status)
    bus.after_commit("rider.location", service.on_rider_location)
    bus.on("rider.location", service.record_history)
