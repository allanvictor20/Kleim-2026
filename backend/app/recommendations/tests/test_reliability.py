"""SEL-10 reliability on a synthetic history; popularity time decay."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from app.recommendations.popularity import decayed_scores
from app.recommendations.reliability import HistoryRow, compute

T0 = datetime(2026, 10, 1, 10, 0, tzinfo=UTC)


def history(store: uuid.UUID, decisions: Sequence[tuple[str, float, str | None]]) -> list[HistoryRow]:
    rows: list[HistoryRow] = []
    for i, (status, minutes, reason) in enumerate(decisions):
        created = T0 + timedelta(hours=i)
        oid = uuid.uuid4()
        rows.append((oid, store, None, "PENDING_SELLER", created, None, created))
        rows.append(
            (oid, store, "PENDING_SELLER", status, created + timedelta(minutes=minutes), reason, created)
        )
    return rows


def test_fast_accepting_store_scores_high() -> None:
    s = uuid.uuid4()
    r = compute(history(s, [("ACCEPTED", 1.5, None)] * 10))[s]
    assert r.score == 100 and r.acceptance_rate == 1.0 and r.median_response_minutes == 1.5


def test_rejections_expiries_and_slowness_lower_the_score() -> None:
    good, bad = uuid.uuid4(), uuid.uuid4()
    rows = history(good, [("ACCEPTED", 2, None)] * 8) + history(
        bad,
        [("ACCEPTED", 8, None)] * 4
        + [("REJECTED", 6, "out_of_stock")] * 3
        + [("REJECTED", 4, "closing")]
        + [("EXPIRED", 10, None)] * 2,
    )
    scores = compute(rows)
    assert scores[good].score > scores[bad].score
    b = scores[bad]
    assert (b.accepted, b.rejected, b.stock_rejections, b.expired, b.orders) == (4, 4, 3, 2, 10)
    # acceptance (4+3)/13, speed from median of responses + prior, stock 3/13, expiry 2/13
    assert 45 <= b.score <= 65


def test_one_bad_day_does_not_sink_a_new_store() -> None:
    s = uuid.uuid4()
    assert compute(history(s, [("REJECTED", 2, "out_of_stock")]))[s].score >= 75


def test_first_decision_per_order_counts_once() -> None:
    s = uuid.uuid4()
    rows = history(s, [("ACCEPTED", 2, None)])
    oid, created = rows[0][0], rows[0][6]
    rows.append((oid, s, "ACCEPTED", "PREPARING", created + timedelta(minutes=5), None, created))
    assert compute(rows)[s].orders == 1


def test_popularity_decays_with_age_and_normalises() -> None:
    a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    now = T0
    events = [
        (a, "purchase", now - timedelta(days=1)),
        (b, "purchase", now - timedelta(days=15)),
        (c, "view", now),
    ]
    s = decayed_scores(events, now)
    assert s[a] == 1.0 and 0 < s[b] < s[a] and s[c] < s[a]
    assert decayed_scores([], now) == {}
