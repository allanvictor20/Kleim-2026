"""Profiles consume identity and address events."""

from app.core.events import EventBus
from app.profiles import service


def register(bus: EventBus) -> None:
    bus.on("user.registered", service.on_user_registered)
    bus.on("address.created", service.on_address_created)
    bus.on("address.deleted", service.on_address_deleted)
