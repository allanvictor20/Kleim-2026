import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.geo import GeoPoint
from app.core.schemas import RequestModel


class AvailabilityInput(RequestModel):
    online: bool
    location: GeoPoint | None = None


class RiderProfileInput(RequestModel):
    vehicle_type: Literal["boda", "bicycle", "car", "foot"] | None = None
    plate_number: str | None = Field(default=None, max_length=20)
    kyc_documents: dict[str, str] | None = None


class RiderProfileOut(BaseModel):
    online: bool
    vehicle_type: str | None
    plate_number: str | None
    id_verified: bool
    cash_limit: int
    kyc_status: str
    location: GeoPoint | None = None
    last_location_at: datetime | None = None


class ArriveInput(RequestModel):
    stage: Literal["pickup", "dropoff"]


class CodeInput(RequestModel):
    code: str = Field(pattern=r"^[0-9]{4}$")


class ItemOutcome(RequestModel):
    id: uuid.UUID
    returned_quantity: int = Field(ge=0, le=20)
    reason: Literal["too_small", "too_big", "not_as_pictured", "changed_mind", "damaged", "other"] | None = (
        None
    )


class CompleteInput(RequestModel):
    code: str = Field(pattern=r"^[0-9]{4}$")
    items: list[ItemOutcome] = []


class FailInput(RequestModel):
    reason: Literal["unreachable", "refused", "unsafe", "other"]
    note: str | None = Field(default=None, max_length=200)


class AssignInput(RequestModel):
    rider_id: uuid.UUID


class OpsActionInput(RequestModel):
    reason: str = Field(min_length=3, max_length=300)


class ReissueInput(RequestModel):
    kind: Literal["pickup", "dropoff", "return"]


class Stop(BaseModel):
    name: str
    area: str | None = None
    landmark: str | None = None
    notes: str | None = None
    location: GeoPoint
    phone: str | None = Field(default=None, description="Only during an active delivery (SDD §21)")


class JobItem(BaseModel):
    id: uuid.UUID
    product_name: str
    size: str
    colour: str
    quantity: int
    unit_price: int
    returned_quantity: int = 0


class DeliveryJob(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    order_code: str
    status: str
    title: str
    pickup: Stop
    dropoff: Stop
    items: list[JobItem]
    try_at_door: bool
    distance_km: float
    fee: int
    earning: int
    cod_amount: int = Field(description="Cash to collect if everything is kept")
    cash_collected: int | None = None
    offer_expires_at: datetime | None = None
    arrived_dropoff_at: datetime | None = None
    try_on_minutes: int = 10
    failure_reason: str | None = None


class RiderDeliveries(BaseModel):
    offer: DeliveryJob | None = None
    current: DeliveryJob | None = None
    recent: list[DeliveryJob] = []
