"""Registers every module's domain-event handlers on the shared bus (API and worker)."""

from app.core.events import bus

_registered = False


def register_handlers() -> None:
    global _registered
    if _registered:
        return
    _registered = True
    _ = bus  # modules register here as they are added
