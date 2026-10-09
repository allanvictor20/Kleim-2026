import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.catalog.schemas import ProductSummary, StoreRef
from app.core.schemas import RequestModel


class ProductPage(BaseModel):
    items: list[ProductSummary]
    next_cursor: str | None = None
    total_estimate: int = 0


class FavoriteInput(RequestModel):
    target_type: Literal["product", "store"]
    target_id: uuid.UUID


class FavoriteOut(BaseModel):
    target_type: str
    target_id: uuid.UUID
    created_at: datetime
    product: ProductSummary | None = None
    store: StoreRef | None = None


class EventInput(RequestModel):
    event_type: Literal["click", "view", "add_to_cart", "remove_from_cart", "share", "filter"]
    target_type: Literal["product", "store"] | None = None
    target_id: uuid.UUID | None = None
    position: int | None = Field(default=None, ge=0, le=1000)
    metadata: dict[str, Any] | None = None
