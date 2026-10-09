import uuid
from dataclasses import dataclass, field
from typing import Any

import pytest

from app.core.errors import DomainError
from app.core.events import EventBus, bus
from app.core.state_machine import StateMachine, transition

MACHINE = StateMachine("thing", {"NEW": {"DONE", "CANCELLED"}, "DONE": set()})


class FakeSession:
    def __init__(self) -> None:
        self.added: list[Any] = []
        self.info: dict[str, Any] = {}

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        return None


@dataclass
class Thing:
    status: str
    id: uuid.UUID = field(default_factory=uuid.uuid4)


def test_allowed_and_forbidden() -> None:
    assert MACHINE.can("NEW", "DONE")
    assert not MACHINE.can("DONE", "NEW")
    assert MACHINE.is_terminal("DONE")
    assert MACHINE.states == {"NEW", "DONE", "CANCELLED"}


def test_undefined_transition_rejected() -> None:
    with pytest.raises(DomainError) as exc:
        MACHINE.check("DONE", "NEW")
    assert exc.value.code == "INVALID_TRANSITION"
    assert exc.value.details == {"from": "DONE", "to": "NEW"}


async def test_transition_writes_history_and_events() -> None:
    session = FakeSession()
    thing = Thing("NEW")
    seen: list[str] = []

    async def handler(_: Any, event: Any) -> None:
        seen.append(event.name)

    bus.on("thing.done", handler)
    try:
        await transition(
            session,  # type: ignore[arg-type]
            MACHINE,
            thing,
            "DONE",
            history=lambda a, b: ("history", a, b),
            reason="finished",
        )
    finally:
        bus._in_tx["thing.done"].remove(handler)
    assert thing.status == "DONE"
    assert session.added == [("history", "NEW", "DONE")]
    assert seen == ["thing.done"]
    pending = session.info["kleim_pending_events"]
    assert [e.name for e in pending] == ["thing.status_changed", "thing.done"]


async def test_failed_transition_changes_nothing() -> None:
    session = FakeSession()
    thing = Thing("DONE")
    with pytest.raises(DomainError):
        await transition(session, MACHINE, thing, "NEW", history=lambda a, b: None)  # type: ignore[arg-type]
    assert thing.status == "DONE"
    assert session.added == []


async def test_after_commit_failure_is_isolated() -> None:
    local = EventBus()
    calls: list[str] = []

    async def bad(_: Any) -> None:
        raise RuntimeError("sms down")

    async def good(event: Any) -> None:
        calls.append(event.name)

    local.after_commit("x", bad)
    local.after_commit("*", good)
    session = FakeSession()
    await local.publish(session, "x", {})  # type: ignore[arg-type]
    await local.flush_after_commit(session)  # type: ignore[arg-type]
    assert calls == ["x"]
