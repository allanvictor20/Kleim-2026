"""Notifications subscribe (after commit) to every event in the SDD §18 matrix."""

from app.core.events import EventBus
from app.notifications import service


def register(bus: EventBus) -> None:
    service.register(bus)
