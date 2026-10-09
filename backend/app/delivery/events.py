"""Delivery consumes order.ready_for_pickup (creates the delivery) and order.cancelled; dispatches and
pushes offers after commit. Published: delivery.status_changed, delivery.<status>, delivery.created,
delivery.offered, delivery.completed (with the settlement), delivery.returned, delivery.code_reissued,
rider.location, rider.availability."""

from app.core.events import EventBus
from app.delivery import service, views
from app.orders.views import register_extension


def register(bus: EventBus) -> None:
    bus.on("order.ready_for_pickup", service.on_order_ready)
    bus.on("order.cancelled", service.cancel_for_order)
    bus.after_commit("delivery.created", service.dispatch_after_commit)
    bus.after_commit("delivery.offered", service.push_offer)
    register_extension(views.order_extension)  # type: ignore[arg-type]
