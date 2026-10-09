import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.catalog.schemas import StoreRef
from app.core.geo import GeoPoint
from app.core.schemas import RequestModel


class QuoteRequest(RequestModel):
    address_id: uuid.UUID
    coupon_code: str | None = Field(default=None, max_length=40)


class QuoteLineOut(BaseModel):
    variant_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    image_url: str | None
    size: str
    colour: str
    quantity: int
    unit_price: int
    price_changed: bool


class QuoteOut(BaseModel):
    store: StoreRef
    items: list[QuoteLineOut]
    subtotal: int
    delivery_fee: int
    small_order_fee: int
    discount: int
    total: int
    distance_km: float
    zone: str
    arrives_by: datetime
    arrives_today: bool
    warnings: list[str] = []


class ZoneInput(RequestModel):
    name: str = Field(min_length=2, max_length=60)
    area: list[GeoPoint] = Field(min_length=3, max_length=200)
    surcharge: int = Field(default=0, ge=0, le=50000)
    active: bool = True


class ZoneOut(BaseModel):
    id: uuid.UUID
    name: str
    area: list[GeoPoint]
    surcharge: int
    active: bool


class CouponInput(RequestModel):
    code: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    type: Literal["percent", "fixed"]
    value: int = Field(gt=0, description="percent: basis points (1000 = 10%); fixed: UGX")
    min_subtotal: int | None = Field(default=None, ge=0)
    funded_by: Literal["platform", "seller"] = "platform"
    max_uses: int | None = Field(default=None, ge=1)
    per_user_limit: int | None = Field(default=None, ge=1)
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class CouponOut(CouponInput):
    model_config = {"extra": "ignore", "from_attributes": True}

    id: uuid.UUID
    active: bool
