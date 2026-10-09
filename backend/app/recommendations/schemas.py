import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.catalog.schemas import ProductSummary
from app.core.schemas import RequestModel


class Recommendations(BaseModel):
    items: list[ProductSummary]
    personalised: bool


class OccasionRequest(RequestModel):
    occasion: str = Field(min_length=2, max_length=40)
    budget_max: int | None = Field(default=None, gt=0)
    size: str | None = Field(default=None, max_length=8)
    deliver_today: bool = False
    address_id: uuid.UUID | None = None


class StyleQuiz(RequestModel):
    """About 30 seconds (SDD §16.3): looks you like, usual size, budget, occasions."""

    styles: list[str] = Field(default_factory=list, max_length=8)
    colours: list[str] = Field(default_factory=list, max_length=8)
    usual_size: str | None = Field(default=None, max_length=8)
    budget_max: int | None = Field(default=None, gt=0, le=10_000_000)
    occasions: list[str] = Field(default_factory=list, max_length=9)


class SellerReliability(BaseModel):
    store_id: uuid.UUID
    store_name: str
    score: int
    orders: int
    acceptance_rate: float | None
    median_response_minutes: float | None
    stock_rejections: int
    expired: int
    active_products: int
    stale_products: int
    confirmed_today: bool
    last_confirmed_at: datetime | None
