"""Opening hours in the shop's wall clock (East Africa Time; Database Design §2.4).

opening_hours = {"mon": {"open": "09:00", "close": "20:00"}, ..., "sun": null}
"""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Any

from app.core.clock import EAT

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _t(value: str) -> time:
    h, m = value.split(":")
    return time(int(h), int(m))


def validate_hours(hours: dict[str, Any]) -> dict[str, Any]:
    """Return a normalised copy or raise ValueError with a readable message."""
    out: dict[str, Any] = {}
    for key, value in hours.items():
        if key not in DAYS:
            raise ValueError(f"Unknown day {key!r}; use mon..sun")
        if value is None:
            out[key] = None
            continue
        if not isinstance(value, dict) or "open" not in value or "close" not in value:
            raise ValueError(f"{key} needs open and close times or null")
        try:
            opens, closes = _t(value["open"]), _t(value["close"])
        except (ValueError, AttributeError) as exc:
            raise ValueError(f"{key} times must be HH:MM") from exc
        if opens >= closes:
            raise ValueError(f"{key} must open before it closes")
        out[key] = {"open": opens.strftime("%H:%M"), "close": closes.strftime("%H:%M")}
    for day in DAYS:
        out.setdefault(day, None)
    return out


def window_on(hours: dict[str, Any], day: datetime) -> tuple[datetime, datetime] | None:
    """Open/close datetimes (EAT) for the calendar day of ``day`` (EAT)."""
    local = day.astimezone(EAT)
    spec = hours.get(DAYS[local.weekday()])
    if not spec:
        return None
    d = local.date()
    return (
        datetime.combine(d, _t(spec["open"]), EAT),
        datetime.combine(d, _t(spec["close"]), EAT),
    )


def is_open(hours: dict[str, Any], at: datetime) -> bool:
    win = window_on(hours, at)
    return bool(win and win[0] <= at.astimezone(EAT) < win[1])


def closing_time(hours: dict[str, Any], at: datetime) -> datetime | None:
    """Today's closing time if the store is open at ``at``."""
    win = window_on(hours, at)
    if win and win[0] <= at.astimezone(EAT) < win[1]:
        return win[1]
    return None


def add_open_minutes(hours: dict[str, Any], start: datetime, minutes: int) -> datetime:
    """Advance ``minutes`` counting only time when the store is open (seller window, SDD §12.3).

    If the store never opens in the next 14 days the plain clock is used.
    """
    remaining = timedelta(minutes=minutes)
    cursor = start.astimezone(EAT)
    for _ in range(15):
        win = window_on(hours, cursor)
        if win:
            begin = max(cursor, win[0])
            if begin < win[1]:
                available = win[1] - begin
                if available >= remaining:
                    return (begin + remaining).astimezone(start.tzinfo)
                remaining -= available
        next_day = (cursor + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        cursor = next_day
    return start + timedelta(minutes=minutes)
