"""SDD §16.2 weighted ranking score with explainable reasons (REC-01). Pure: no I/O.

score = Σ weight[f] · factor[f] for f in style, occasion, size, colour, distance, popularity, price,
reliability, freshness; every factor is in [0, 1]. Text relevance (search queries) is added on top so a
typed query still beats preference signals. Weights come from configuration (``ranking.weights``).

Cold start (SDD §16.3): signed-out visitors are ranked on popularity, proximity and occasion; the
personal factors (style, usual size, colour, budget) need a profile. Store reliability and stock
freshness protect every customer and apply to everyone.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from app.search.ranking import Candidate, RankContext, Ranked

DEFAULT_WEIGHTS: dict[str, float] = {
    "style": 0.25,
    "occasion": 0.20,
    "size": 0.15,
    "colour": 0.08,
    "distance": 0.10,
    "popularity": 0.07,
    "price": 0.05,
    "reliability": 0.07,
    "freshness": 0.03,
}
PERSONAL = ("style", "size", "colour", "price")
PROXIMITY_RANGE_M = 15_000
CLOSE_M = 5_000
FRESH_TODAY_HOURS = 24
TEXT_WEIGHT = 1.0


@dataclass(frozen=True)
class Factor:
    name: str
    value: float  # 0..1
    reason: str | None  # shown only when the factor actually scored


def _style(c: Candidate, ctx: RankContext) -> Factor:
    if not ctx.styles:
        return Factor("style", 0.0, None)
    matched = [s for s in ctx.styles if s in c.style_tags]
    value = min(1.0, len(matched) / min(len(ctx.styles), 2))
    return Factor("style", value, f"{matched[0].replace('_', ' ').capitalize()} style" if matched else None)


def _occasion(c: Candidate, ctx: RankContext) -> Factor:
    if ctx.occasion and ctx.occasion in c.occasion_tags:
        return Factor("occasion", 1.0, f"Fits {ctx.occasion.replace('_', ' ')}")
    return Factor("occasion", 0.0, None)


def _size(c: Candidate, ctx: RankContext) -> Factor:
    size = ctx.size or ctx.usual_size
    if size is None:
        return Factor("size", 0.5 if c.sizes_in_stock else 0.0, None)
    if size in c.sizes_in_stock:
        return Factor("size", 1.0, "Your size")
    return Factor("size", 0.0, None)


def _colour(c: Candidate, ctx: RankContext) -> Factor:
    matched = [col for col in ctx.colours if col in c.colours]
    if matched:
        return Factor("colour", 1.0, f"In {matched[0]}")
    return Factor("colour", 0.0, None)


def _distance(c: Candidate, ctx: RankContext) -> Factor:
    if c.distance_m is None:
        return Factor("distance", 0.0, None)
    value = max(0.0, 1 - c.distance_m / PROXIMITY_RANGE_M)
    reason = f"{c.distance_m / 1000:.1f} km away" if ctx.has_origin and c.distance_m <= CLOSE_M else None
    return Factor("distance", value, reason)


def _popularity(c: Candidate, ctx: RankContext) -> Factor:
    value = max(0.0, min(1.0, c.popularity))
    return Factor("popularity", value, "Popular nearby" if value >= 0.5 else None)


def _price(c: Candidate, ctx: RankContext) -> Factor:
    low, high = ctx.budget_min, ctx.budget_max
    if not high and not low:
        return Factor("price", 0.5, None)
    if high and c.price > high:
        return Factor("price", max(0.0, 1 - (c.price - high) / high), None)
    if low and c.price < low:
        return Factor("price", 0.5, None)
    return Factor("price", 1.0, "Within your budget")


def _reliability(c: Candidate, ctx: RankContext) -> Factor:
    value = max(0.0, min(1.0, c.reliability / 100))
    return Factor("reliability", value, "Reliable store" if c.reliability >= 90 else None)


def _freshness(c: Candidate, ctx: RankContext) -> Factor:
    """1 when stock was confirmed in the last day, falling to 0 at the end of the freshness window."""
    if c.stock_confirmed_at is None:
        return Factor("freshness", 0.0, None)
    at = ctx.at or datetime.now(UTC)
    hours = max(0.0, (at - c.stock_confirmed_at).total_seconds() / 3600)
    window = max(ctx.freshness_hours, FRESH_TODAY_HOURS + 1)
    if hours <= FRESH_TODAY_HOURS:
        return Factor("freshness", 1.0, "Stock confirmed today")
    return Factor("freshness", max(0.0, 1 - (hours - FRESH_TODAY_HOURS) / (window - FRESH_TODAY_HOURS)), None)


FACTORS = (_style, _occasion, _size, _colour, _distance, _popularity, _price, _reliability, _freshness)


def factors(c: Candidate, ctx: RankContext) -> list[Factor]:
    out = [f(c, ctx) for f in FACTORS]
    if not ctx.personalised:
        # Cold start: explicit filters still count (a picked size); no stored preferences.
        out = [
            f
            if f.name not in PERSONAL
            or (f.name == "size" and ctx.size)
            or (f.name == "price" and ctx.budget_max)
            else Factor(f.name, 0.0, None)
            for f in out
        ]
    return out


def score_one(c: Candidate, ctx: RankContext, weights: dict[str, float]) -> Ranked:
    parts = [(weights.get(f.name, 0.0) * f.value, f) for f in factors(c, ctx)]
    score = sum(p for p, _f in parts) + TEXT_WEIGHT * c.text_score
    # Reasons come from the factors that contributed most; ties keep the SDD factor order.
    order = sorted(
        ((p, i, f) for i, (p, f) in enumerate(parts) if f.reason and p > 0), key=lambda t: (-t[0], t[1])
    )
    return Ranked(c, round(score, 6), [f.reason for _p, _i, f in order[:3] if f.reason])


def score_candidates(
    candidates: list[Candidate], ctx: RankContext, weights: dict[str, float] | None = None
) -> list[Ranked]:
    w = {**DEFAULT_WEIGHTS, **{k: float(v) for k, v in (weights or {}).items()}}
    ranked = [score_one(c, ctx, w) for c in candidates]
    return sorted(ranked, key=lambda r: (-r.score, r.candidate.name, str(r.candidate.product_id)))
