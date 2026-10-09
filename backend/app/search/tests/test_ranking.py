"""Interim rank(): occasion match, in-stock for the user's size, distance (M3)."""

import uuid
from datetime import UTC, datetime

from app.search.ranking import Candidate, RankContext, interim_rank


def cand(name: str, *, occasions: list[str], sizes: set[str], distance: float | None) -> Candidate:
    return Candidate(
        product_id=uuid.uuid4(),
        name=name,
        price=100000,
        store_id=uuid.uuid4(),
        distance_m=distance,
        occasion_tags=occasions,
        style_tags=[],
        sizes_in_stock=sizes,
        colours={"red"},
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        stock_confirmed_at=None,
        reliability=100,
    )


def test_occasion_and_size_outrank_distance() -> None:
    near = cand("Near", occasions=["casual"], sizes={"L"}, distance=500)
    fit = cand("Fit", occasions=["wedding"], sizes={"M"}, distance=6000)
    ranked = interim_rank([near, fit], RankContext(occasion="wedding", usual_size="M"))
    assert [r.candidate.name for r in ranked] == ["Fit", "Near"]
    assert ranked[0].reasons[:2] == ["Fits wedding", "Your size"]


def test_distance_breaks_ties_and_is_a_reason_when_close() -> None:
    a = cand("A", occasions=[], sizes=set(), distance=3400)
    b = cand("B", occasions=[], sizes=set(), distance=9000)
    ranked = interim_rank([b, a], RankContext())
    assert ranked[0].candidate.name == "A"
    assert ranked[0].reasons == ["3.4 km away"]


def test_at_most_three_reasons() -> None:
    c = cand("C", occasions=["wedding"], sizes={"M"}, distance=1000)
    assert len(interim_rank([c], RankContext(occasion="wedding", size="M"))[0].reasons) <= 3
