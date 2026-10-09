"""Opening hours are the shop's wall clock in East Africa Time (UTC+3)."""

from datetime import UTC, datetime

import pytest

from app.stores.hours import add_open_minutes, closing_time, is_open, validate_hours

HOURS = validate_hours(
    {d: {"open": "09:00", "close": "20:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")}
)


def utc(y: int, mo: int, d: int, h: int, mi: int = 0) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=UTC)


# 2026-10-05 is a Monday. 09:00 EAT = 06:00 UTC; 20:00 EAT = 17:00 UTC.


@pytest.mark.parametrize(
    ("at", "expected"),
    [
        (utc(2026, 10, 5, 5, 59), False),
        (utc(2026, 10, 5, 6, 0), True),
        (utc(2026, 10, 5, 16, 59), True),
        (utc(2026, 10, 5, 17, 0), False),
        (utc(2026, 10, 11, 10, 0), False),  # Sunday closed
    ],
)
def test_is_open(at: datetime, expected: bool) -> None:
    assert is_open(HOURS, at) is expected


def test_window_counts_only_open_time() -> None:
    # Placed 5 minutes before closing on Monday: 5 minutes today, 5 minutes after Tuesday opening.
    deadline = add_open_minutes(HOURS, utc(2026, 10, 5, 16, 55), 10)
    assert deadline == utc(2026, 10, 6, 6, 5)


def test_window_while_open() -> None:
    assert add_open_minutes(HOURS, utc(2026, 10, 5, 8, 0), 10) == utc(2026, 10, 5, 8, 10)


def test_window_placed_while_closed_starts_at_opening() -> None:
    # Saturday 21:00 EAT -> Sunday closed -> Monday 09:10 EAT
    assert add_open_minutes(HOURS, utc(2026, 10, 10, 18, 0), 10) == utc(2026, 10, 12, 6, 10)


def test_closing_time() -> None:
    assert closing_time(HOURS, utc(2026, 10, 5, 10, 0)) == utc(2026, 10, 5, 17, 0)
    assert closing_time(HOURS, utc(2026, 10, 5, 18, 0)) is None


@pytest.mark.parametrize(
    "bad",
    [
        {"funday": None},
        {"mon": {"open": "20:00", "close": "09:00"}},
        {"mon": {"open": "9am", "close": "5pm"}},
        {"mon": {"open": "09:00"}},
    ],
)
def test_invalid_hours_rejected(bad: dict) -> None:  # type: ignore[type-arg]
    with pytest.raises(ValueError):
        validate_hours(bad)
