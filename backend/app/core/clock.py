"""Single source of the current time so tests can control it.

Always call ``now()`` instead of ``datetime.now()`` (CONTRIBUTING §5).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

EAT = ZoneInfo("Africa/Kampala")

_frozen: datetime | None = None


def now() -> datetime:
    """Current time in UTC (timezone-aware)."""
    return _frozen if _frozen is not None else datetime.now(UTC)


def now_eat() -> datetime:
    return now().astimezone(EAT)


def set_now(value: datetime | None) -> None:
    global _frozen
    if value is not None and value.tzinfo is None:
        raise ValueError("clock.set_now needs a timezone-aware datetime")
    _frozen = value


def advance(delta: timedelta) -> datetime:
    global _frozen
    _frozen = now() + delta
    return _frozen


@contextmanager
def frozen(at: datetime) -> Iterator[None]:
    previous = _frozen
    set_now(at)
    try:
        yield
    finally:
        set_now(previous)
