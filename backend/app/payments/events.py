"""Payments consume ``order.accepted`` (in the accept transaction) and send prompts after commit.

Published: payment.requested, payment.succeeded, payment.failed, refund.recorded, refund.succeeded,
refund.failed. The ledger (M9) posts entries for payment.succeeded and refunds.
"""

from app.core.events import EventBus
from app.orders.views import register_extension
from app.payments import service


def register(bus: EventBus) -> None:
    bus.on("order.accepted", service.on_order_accepted)
    bus.after_commit("payment.requested", service.send_prompt)
    register_extension(service.order_extension)  # type: ignore[arg-type]
