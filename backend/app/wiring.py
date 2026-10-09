"""Registers every module's domain-event handlers on the shared bus (API and worker)."""

from app.core.events import bus
from app.delivery import events as delivery_events
from app.payments import events as payments_events
from app.profiles import events as profiles_events

_registered = False


def register_handlers() -> None:
    global _registered
    if _registered:
        return
    _registered = True
    for module in (profiles_events, payments_events, delivery_events):
        module.register(bus)
