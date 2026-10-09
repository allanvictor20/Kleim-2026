import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.core.geo import GeoPoint
from app.core.schemas import RequestModel
from app.stores.hours import validate_hours


class _HoursMixin(RequestModel):
    @field_validator("opening_hours", check_fields=False)
    @classmethod
    def _hours(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        return validate_hours(v) if v is not None else None


class StoreInput(_HoursMixin):
    name: str = Field(min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=600)
    location: GeoPoint
    address_text: str | None = Field(default=None, max_length=160)
    opening_hours: dict[str, Any]
    prep_minutes: int = Field(ge=5, le=120)
    service_radius_km: int = Field(ge=1, le=30)
    payout_method: Literal["mtn", "airtel", "bank"] | None = None
    payout_account: str | None = Field(default=None, max_length=40)


class StorePatch(_HoursMixin):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=600)
    location: GeoPoint | None = None
    address_text: str | None = Field(default=None, max_length=160)
    opening_hours: dict[str, Any] | None = None
    prep_minutes: int | None = Field(default=None, ge=5, le=120)
    service_radius_km: int | None = Field(default=None, ge=1, le=30)
    payout_method: Literal["mtn", "airtel", "bank"] | None = None
    payout_account: str | None = Field(default=None, max_length=40)
    kyc_documents: dict[str, str] | None = None


class StoreOut(BaseModel):
    """Public store card (customer app)."""

    id: uuid.UUID
    name: str
    description: str | None = None
    area: str | None = None
    status: str
    is_open: bool
    distance_km: float | None = None
    reliability_score: int
    location: GeoPoint | None = None


class SellerStoreOut(StoreOut):
    address_text: str | None = None
    opening_hours: dict[str, Any]
    prep_minutes: int
    service_radius_km: int
    payout_method: str | None = None
    payout_account: str | None = None
    kyc_status: str
    kyc_documents: dict[str, Any] | None = None


class StorePage(BaseModel):
    items: list[StoreOut]
    next_cursor: str | None = None
