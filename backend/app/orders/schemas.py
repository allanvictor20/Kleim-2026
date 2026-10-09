import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.catalog.schemas import StoreRef
from app.core.schemas import RequestModel


class PlaceOrderRequest(RequestModel):
    address_id: uuid.UUID
    payment_method: Literal["cod", "mtn", "airtel"]
    try_at_door: bool
    coupon_code: str | None = Field(default=None, max_length=40)
    expected_total: int | None = Field(
        default=None, ge=0, description="Total the customer saw; 409 PRICE_CHANGED"
    )


class RejectRequest(RequestModel):
    reason: Literal["out_of_stock", "store_closing", "other"]
    note: str | None = Field(default=None, max_length=200)


class OrderItemOut(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID | None
    product_name: str
    image_url: str | None
    size: str
    colour: str
    quantity: int
    unit_price: int
    outcome: Literal["kept", "returned"] | None = None
    returned_quantity: int = 0


class StatusEvent(BaseModel):
    from_status: str | None
    to_status: str
    reason: str | None
    at: datetime


class OrderAddress(BaseModel):
    label: str | None = None
    area: str
    landmark: str | None = None
    notes: str | None = None
    lat: float | None = None
    lng: float | None = None
    contact_phone: str | None = None


class PaymentInfo(BaseModel):
    id: uuid.UUID
    method: str
    status: str
    prompts_sent: int
    max_prompts: int
    expires_at: datetime | None
    provider_reference: str | None = None


class RiderInfo(BaseModel):
    name: str
    phone: str | None = None
    vehicle: str | None = None
    plate: str | None = None
    lat: float | None = None
    lng: float | None = None
    location_at: datetime | None = None


class DeliveryInfo(BaseModel):
    id: uuid.UUID
    status: str
    rider: RiderInfo | None = None
    pickup_code: str | None = Field(default=None, description="Seller only, once the rider is at the store")
    dropoff_code: str | None = Field(default=None, description="Customer only, while in transit")
    return_code: str | None = Field(default=None, description="Seller only, while items are coming back")
    cod_amount: int = 0
    failure_reason: str | None = None


class OrderOut(BaseModel):
    id: uuid.UUID
    code: str
    status: str
    store: StoreRef
    items: list[OrderItemOut]
    subtotal: int
    delivery_fee: int
    small_order_fee: int
    discount_total: int
    total: int
    payment_method: str
    payment_status: str
    try_at_door: bool
    seller_deadline_at: datetime | None
    promised_by: datetime | None
    created_at: datetime
    address: OrderAddress | None = None
    history: list[StatusEvent]
    can_cancel: bool = False
    payment: PaymentInfo | None = None
    delivery: DeliveryInfo | None = None
    commission_amount: int | None = None


class OrderPage(BaseModel):
    items: list[OrderOut]
    next_cursor: str | None = None


class BestSeller(BaseModel):
    product_id: uuid.UUID | None
    name: str
    units: int


class Analytics(BaseModel):
    period: str
    sales_total: int
    orders_count: int
    acceptance_rate: float | None
    rejected: int
    expired: int
    best_sellers: list[BestSeller]


class OpsCancelRequest(RequestModel):
    reason: str = Field(min_length=3, max_length=300)


def as_dict(model: BaseModel) -> dict[str, Any]:
    return model.model_dump()
