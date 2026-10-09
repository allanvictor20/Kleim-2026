"""The single ranking entry point used by search (Implementation Plan M3).

``rank()`` delegates to the M11 weighted scorer in ``app.recommendations.scoring`` when available; the
interim rule below (occasion match, in stock for the user's size, distance) is the fallback.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Candidate:
    product_id: uuid.UUID
    name: str
    price: int
    store_id: uuid.UUID
    distance_m: float | None
    occasion_tags: list[str]
    style_tags: list[str]
    sizes_in_stock: set[str]
    colours: set[str]
    created_at: datetime
    stock_confirmed_at: datetime | None
    reliability: int
    text_score: float = 0.0
    popularity: float = 0.0


@dataclass
class RankContext:
    occasion: str | None = None
    size: str | None = None
    usual_size: str | None = None
    styles: list[str] = field(default_factory=list)
    colours: list[str] = field(default_factory=list)
    budget_min: int | None = None
    budget_max: int | None = None
    has_origin: bool = False
    personalised: bool = False
    freshness_hours: int = 48
    at: datetime | None = None


@dataclass
class Ranked:
    candidate: Candidate
    score: float
    reasons: list[str]


def interim_rank(candidates: list[Candidate], ctx: RankContext) -> list[Ranked]:
    size = ctx.size or ctx.usual_size
    out = []
    for c in candidates:
        score = c.text_score * 2
        reasons = []
        if ctx.occasion and ctx.occasion in c.occasion_tags:
            score += 1.0
            reasons.append(f"Fits {ctx.occasion}")
        if size and size in c.sizes_in_stock:
            score += 1.0
            reasons.append("Your size")
        if c.distance_m is not None:
            score += max(0.0, 1 - c.distance_m / 15000)
            if c.distance_m <= 5000:
                reasons.append(f"{c.distance_m / 1000:.1f} km away")
        out.append(Ranked(c, score, reasons[:3]))
    return sorted(out, key=lambda r: (-r.score, r.candidate.name))


def rank(
    candidates: list[Candidate], ctx: RankContext, weights: dict[str, float] | None = None
) -> list[Ranked]:
    try:
        from app.recommendations.scoring import score_candidates
    except ImportError:
        return interim_rank(candidates, ctx)
    return score_candidates(candidates, ctx, weights)
