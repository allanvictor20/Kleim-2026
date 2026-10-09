"""Generic state-machine helper reused by orders and deliveries (SDD §12).

Never assign ``status`` directly: call ``transition()``, which validates the move, writes a history
row, and publishes ``<entity>.status_changed`` plus ``<entity>.<new_status lower>`` events.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterable, Mapping
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.core.events import bus


class StateMachine:
    def __init__(self, entity: str, transitions: Mapping[str, Iterable[str]]) -> None:
        self.entity = entity
        self.transitions: dict[str, frozenset[str]] = {k: frozenset(v) for k, v in transitions.items()}
        targets = {t for ts in self.transitions.values() for t in ts}
        self.states: frozenset[str] = frozenset(self.transitions) | targets

    def can(self, src: str | None, dst: str) -> bool:
        if src is None:
            return dst in self.states
        return dst in self.transitions.get(src, frozenset())

    def is_terminal(self, state: str) -> bool:
        return not self.transitions.get(state)

    def check(self, src: str | None, dst: str) -> None:
        if not self.can(src, dst):
            raise DomainError(
                "INVALID_TRANSITION",
                f"This {self.entity} cannot move from {src} to {dst}",
                {"from": src, "to": dst},
            )


class HasStatus(Protocol):
    id: uuid.UUID
    status: str


async def transition(
    session: AsyncSession,
    machine: StateMachine,
    entity: HasStatus,
    to_status: str,
    *,
    history: Callable[[str | None, str], Any],
    actor_user_id: uuid.UUID | None = None,
    reason: str | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    """Validate and apply a transition; ``history(from, to)`` returns the history row to add."""
    src = entity.status
    machine.check(src, to_status)
    entity.status = to_status
    session.add(history(src, to_status))
    await session.flush()
    data: dict[str, Any] = {
        f"{machine.entity}_id": str(entity.id),
        "from_status": src,
        "to_status": to_status,
        "actor_user_id": str(actor_user_id) if actor_user_id else None,
        "reason": reason,
        **(payload or {}),
    }
    await bus.publish(session, f"{machine.entity}.status_changed", data)
    await bus.publish(session, f"{machine.entity}.{to_status.lower()}", data)
