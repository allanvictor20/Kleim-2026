"""SDD §17 “Arrives today”: scripted scenarios across times of day, distances and edge conditions.

Store open 09:00–20:00 every day except where noted, prep 15 min, response window 10 min, pickup buffer
15 min, 20 km/h off-peak, 12 km/h at peak (07:00–09:30, 17:00–19:30), cut-off 20:00 (EAT).
Wednesday 7 October 2026 is the reference day.
"""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from app.core.clock import EAT
from app.recommendations.deliver_today import Rules, compute, in_peak, label_for, travel_minutes

DAILY = {d: {"open": "09:00", "close": "20:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}
NO_SUNDAY = {**DAILY, "sun": None}
EARLY = {d: {"open": "07:00", "close": "20:00"} for d in DAILY}
RULES = Rules()


def wed(hh: int, mm: int = 0) -> datetime:
    return datetime(2026, 10, 7, hh, mm, tzinfo=EAT)


def hhmm(at: datetime) -> str:
    return at.astimezone(EAT).strftime("%H:%M")


SCENARIOS = [
    # (id, at, distance m, hours, rules, extra kwargs, expected arrival HH:MM, today, reason)
    ("mid-morning 3 km", wed(10), 3000, DAILY, RULES, {}, "10:50", True, None),
    ("same street", wed(10), 0, DAILY, RULES, {}, "10:45", True, None),
    ("edge of radius 15 km", wed(10), 15000, DAILY, RULES, {}, "11:25", True, None),
    ("evening peak departure", wed(16, 30), 3000, DAILY, RULES, {}, "17:25", True, None),
    ("just before peak", wed(16), 3000, DAILY, RULES, {}, "16:50", True, None),
    ("before opening", wed(7, 30), 3000, DAILY, RULES, {}, "09:50", False, "store_closed"),
    ("late order misses cut-off", wed(19, 20), 3000, DAILY, RULES, {}, "20:10", False, "cutoff"),
    ("prep runs past closing", wed(19, 40), 3000, DAILY, RULES, {}, None, False, "store_closing"),
    ("peak 5 km fits", wed(18, 30), 5000, DAILY, RULES, {}, "19:35", True, None),
    ("peak 15 km misses cut-off", wed(18, 30), 15000, DAILY, RULES, {}, "20:25", False, "cutoff"),
    (
        "fresh stock",
        wed(12),
        3000,
        DAILY,
        RULES,
        {"stock_confirmed_at": wed(10), "check_freshness": True},
        "12:50",
        True,
        None,
    ),
    (
        "stale stock",
        wed(12),
        3000,
        DAILY,
        RULES,
        {"stock_confirmed_at": wed(12) - timedelta(hours=50), "check_freshness": True},
        "12:50",
        False,
        "stock_unconfirmed",
    ),
    (
        "never confirmed",
        wed(12),
        3000,
        DAILY,
        RULES,
        {"check_freshness": True},
        "12:50",
        False,
        "stock_unconfirmed",
    ),
    (
        "outside zone or radius",
        wed(12),
        3000,
        DAILY,
        RULES,
        {"in_area": False},
        "12:50",
        False,
        "outside_area",
    ),
    (
        "closed on Sunday",
        datetime(2026, 10, 11, 12, 0, tzinfo=EAT),
        3000,
        NO_SUNDAY,
        RULES,
        {},
        None,
        False,
        "store_closed",
    ),
    ("ten minutes before opening", wed(8, 50), 3000, DAILY, RULES, {}, "09:50", False, "store_closed"),
    ("right at opening", wed(9), 3000, DAILY, RULES, {}, "09:50", True, None),
    ("morning peak", wed(7), 3000, EARLY, RULES, {}, "07:55", True, None),
    ("earlier cut-off fits", wed(17), 3000, DAILY, replace(RULES, cutoff="18:00"), {}, "17:55", True, None),
    (
        "earlier cut-off missed",
        wed(17, 10),
        3000,
        DAILY,
        replace(RULES, cutoff="18:00"),
        {},
        "18:05",
        False,
        "cutoff",
    ),
    ("lunchtime 6 km", wed(13), 6000, DAILY, RULES, {}, "14:00", True, None),
    ("after closing", wed(20, 30), 3000, DAILY, RULES, {}, None, False, "store_closed"),
]


@pytest.mark.parametrize(
    "at,distance,hours,rules,kwargs,arrives,today,reason",
    [s[1:] for s in SCENARIOS],
    ids=[s[0] for s in SCENARIOS],
)
def test_scenarios(at, distance, hours, rules, kwargs, arrives, today, reason) -> None:  # type: ignore[no-untyped-def]
    p = compute(at, hours, 15, distance, rules, **kwargs)
    assert p.today is today
    assert p.reason == reason
    if arrives is not None:
        assert hhmm(p.arrives_by) == arrives
    assert p.arrives_by > at


def test_at_least_twenty_scenarios() -> None:
    assert len(SCENARIOS) >= 20


def test_next_day_promise_after_closing() -> None:
    p = compute(wed(20, 30), DAILY, 15, 3000, RULES)
    assert p.arrives_by.astimezone(EAT).date() == wed(0).date() + timedelta(days=1)
    assert label_for(p.arrives_by, p.today, at=wed(20, 30)) == "tomorrow"


def test_labels() -> None:
    assert label_for(wed(17, 40), True, at=wed(16)) == "today 5:40 pm"
    assert label_for(wed(9, 50), False, at=wed(7, 30)) == "later today 9:50 am"
    assert label_for(wed(12) + timedelta(days=3), False, at=wed(12)) == "Sat"


def test_peak_windows_and_travel() -> None:
    assert in_peak(wed(8), RULES) and in_peak(wed(17), RULES)
    assert not in_peak(wed(9, 30), RULES) and not in_peak(wed(12), RULES)
    assert travel_minutes(3000, wed(12), RULES) == 9
    assert travel_minutes(3000, wed(18), RULES) == 15
