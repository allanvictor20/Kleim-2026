"""In-process domain event bus used by all modules (SDD §10).

Two phases:

* ``in_tx`` handlers run immediately inside the publisher's transaction. Use them for effects that
  must be consistent with the change (create a delivery when an order is ready, post ledger lines).
* ``after_commit`` handlers run only after the transaction commits. Use them for side effects that
  must never block or roll back a state change (notifications, SSE fan-out, job enqueueing; NFR-02).

Subscribe with ``"*"`` to receive every event.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import now

log = logging.getLogger("kleim.events")

Phase = Literal["in_tx", "after_commit"]


@dataclass(frozen=True)
class DomainEvent:
    name: str
    payload: dict[str, Any]
    at: str = field(default_factory=lambda: now().isoformat())


InTxHandler = Callable[[AsyncSession, DomainEvent], Awaitable[None]]
AfterCommitHandler = Callable[[DomainEvent], Awaitable[None]]

_PENDING = "kleim_pending_events"


class EventBus:
    def __init__(self) -> None:
        self._in_tx: dict[str, list[InTxHandler]] = defaultdict(list)
        self._after: dict[str, list[AfterCommitHandler]] = defaultdict(list)

    def on(self, name: str, handler: InTxHandler) -> None:
        if handler not in self._in_tx[name]:
            self._in_tx[name].append(handler)

    def after_commit(self, name: str, handler: AfterCommitHandler) -> None:
        if handler not in self._after[name]:
            self._after[name].append(handler)

    def clear(self) -> None:
        self._in_tx.clear()
        self._after.clear()

    async def publish(self, session: AsyncSession, name: str, payload: dict[str, Any]) -> DomainEvent:
        event = DomainEvent(name, payload)
        for handler in [*self._in_tx.get(name, []), *self._in_tx.get("*", [])]:
            await handler(session, event)
        session.info.setdefault(_PENDING, []).append(event)
        return event

    async def flush_after_commit(self, session: AsyncSession) -> None:
        pending: list[DomainEvent] = session.info.pop(_PENDING, [])
        for event in pending:
            await self.dispatch_after_commit(event)

    async def dispatch_after_commit(self, event: DomainEvent) -> None:
        for handler in [*self._after.get(event.name, []), *self._after.get("*", [])]:
            try:
                await handler(event)
            except Exception:  # never let a side effect break the caller (NFR-02)
                log.exception("after_commit handler failed", extra={"data": {"event": event.name}})

    def discard_pending(self, session: AsyncSession) -> None:
        session.info.pop(_PENDING, None)


bus = EventBus()
