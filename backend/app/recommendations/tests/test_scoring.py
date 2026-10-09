"""SDD §16.2 weighted score with fixed inputs; reasons come from the factors that scored."""

import uuid
from datetime import UTC, datetime, timedelta

from app.recommendations.scoring import DEFAULT_WEIGHTS, factors, score_candidates
from app.search.ranking import Candidate, RankContext, rank

NOW = datetime(2026, 10, 7, 9, 0, tzinfo=UTC)


def cand(name: str, **kw) -> Candidate:  # type: ignore[no-untyped-def]
    base = dict(
        product_id=uuid.uuid4(),
        name=name,
        price=100000,
        store_id=uuid.uuid4(),
        distance_m=4000.0,
        occasion_tags=[],
        style_tags=[],
        sizes_in_stock={"M"},
        colours={"red"},
        created_at=NOW - timedelta(days=10),
        stock_confirmed_at=NOW - timedelta(hours=2),
        reliability=100,
        popularity=0.0,
    )
    base.update(kw)
    return Candidate(**base)  # type: ignore[arg-type]


def ctx(**kw) -> RankContext:  # type: ignore[no-untyped-def]
    return RankContext(**{"at": NOW, "personalised": True, "has_origin": True, **kw})


def test_score_with_fixed_inputs() -> None:
    c = cand(
        "Kitenge",
        occasion_tags=["wedding"],
        style_tags=["elegant"],
        distance_m=3000.0,
        popularity=0.5,
        reliability=80,
    )
    ranked = score_candidates(
        [c], ctx(occasion="wedding", styles=["elegant"], usual_size="M", colours=["red"], budget_max=150000)
    )
    expected = (
        0.25 * 1.0  # style
        + 0.20 * 1.0  # occasion
        + 0.15 * 1.0  # size
        + 0.08 * 1.0  # colour
        + 0.10 * (1 - 3000 / 15000)  # distance
        + 0.07 * 0.5  # popularity
        + 0.05 * 1.0  # price
        + 0.07 * 0.8  # reliability
        + 0.03 * 1.0  # freshness
    )
    assert abs(ranked[0].score - expected) < 1e-6


def test_reasons_are_the_top_contributing_factors() -> None:
    c = cand("Dress", occasion_tags=["wedding"], style_tags=["elegant"], distance_m=3400.0)
    reasons = score_candidates([c], ctx(occasion="wedding", styles=["elegant"], usual_size="M"))[0].reasons
    assert reasons == ["Elegant style", "Fits wedding", "Your size"]


def test_reasons_only_for_factors_that_scored() -> None:
    c = cand("Plain", distance_m=9000.0, sizes_in_stock={"L"}, stock_confirmed_at=None, reliability=60)
    reasons = score_candidates([c], ctx(occasion="wedding", usual_size="M"))[0].reasons
    assert reasons == []  # no occasion, wrong size, far, unconfirmed, unreliable


def test_distance_reason_needs_an_address() -> None:
    c = cand("Near", distance_m=1200.0)
    assert "1.2 km away" in score_candidates([c], ctx(has_origin=True))[0].reasons
    assert all("km" not in r for r in score_candidates([c], ctx(has_origin=False))[0].reasons)


def test_at_most_three_reasons() -> None:
    c = cand("All", occasion_tags=["wedding"], style_tags=["elegant"], distance_m=500.0, popularity=1.0)
    r = score_candidates(
        [c], ctx(occasion="wedding", styles=["elegant"], usual_size="M", colours=["red"], budget_max=200000)
    )[0]
    assert len(r.reasons) == 3


def test_unconfirmed_or_unreliable_store_ranks_lower() -> None:
    """Milestone B exit: identical items, one from a stale or unreliable store."""
    good = cand("Good")
    stale = cand("Stale", stock_confirmed_at=NOW - timedelta(days=5))
    unreliable = cand("Unreliable", reliability=40)
    names = [r.candidate.name for r in score_candidates([stale, unreliable, good], ctx())]
    assert names[0] == "Good"
    assert set(names[1:]) == {"Stale", "Unreliable"}


def test_freshness_decays_across_the_window() -> None:
    fresh = factors(cand("a", stock_confirmed_at=NOW - timedelta(hours=10)), ctx())[-1].value
    middle = factors(cand("b", stock_confirmed_at=NOW - timedelta(hours=36)), ctx())[-1].value
    old = factors(cand("c", stock_confirmed_at=NOW - timedelta(hours=60)), ctx())[-1].value
    assert fresh == 1.0 and 0 < middle < 1 and old == 0.0


def test_cold_start_ignores_stored_preferences() -> None:
    """Signed-out: popularity + proximity + occasion (SDD §16.3)."""
    styled = cand("Styled", style_tags=["elegant"], distance_m=8000.0)
    popular = cand("Popular", distance_m=8000.0, popularity=0.9)
    anon = ctx(personalised=False, styles=["elegant"], usual_size="L")
    assert [r.candidate.name for r in score_candidates([styled, popular], anon)] == ["Popular", "Styled"]
    signed_in = ctx(styles=["elegant"])
    assert score_candidates([styled, popular], signed_in)[0].candidate.name == "Styled"


def test_weights_come_from_configuration() -> None:
    near = cand("Near", distance_m=500.0)
    styled = cand("Styled", style_tags=["street"], distance_m=12000.0)
    c = ctx(styles=["street"])
    assert score_candidates([near, styled], c)[0].candidate.name == "Styled"
    tuned = {**DEFAULT_WEIGHTS, "style": 0.0, "distance": 1.0}
    assert score_candidates([near, styled], c, tuned)[0].candidate.name == "Near"


def test_text_relevance_counts() -> None:
    match = cand("Match", text_score=0.6)
    other = cand("Other", occasion_tags=["wedding"])
    assert score_candidates([other, match], ctx(occasion="wedding"))[0].candidate.name == "Match"


def test_search_rank_delegates_to_the_m11_scorer() -> None:
    c = cand("Dress", occasion_tags=["wedding"])
    assert rank([c], ctx(occasion="wedding"))[0].reasons[0] == "Fits wedding"
