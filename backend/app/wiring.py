"""Registers every module's domain-event handlers on the shared bus (API and worker)."""

from app.core.events import bus
from app.delivery import events as delivery_events
from app.ledger import events as ledger_events
from app.notifications import events as notifications_events
from app.payments import events as payments_events
from app.profiles import events as profiles_events
from app.tracking import events as tracking_events

_registered = False


def register_handlers() -> None:
    global _registered
    if _registered:
        return
    _registered = True
    for module in (
        profiles_events,
        payments_events,
        delivery_events,
        ledger_events,
        tracking_events,
        notifications_events,
    ):
        module.register(bus)
