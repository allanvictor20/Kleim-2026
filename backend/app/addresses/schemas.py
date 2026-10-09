import uuid

from pydantic import BaseModel, Field

from app.core.geo import GeoPoint
from app.core.schemas import RequestModel

PHONE_PATTERN = r"^\+?[0-9 ]{9,16}$"


class AddressInput(RequestModel):
    label: str = Field(min_length=1, max_length=40, examples=["Hostel"])
    location: GeoPoint
    area: str = Field(min_length=2, max_length=80, examples=["Kikoni"])
    landmark: str | None = Field(default=None, max_length=160)
    notes: str | None = Field(default=None, max_length=300)
    contact_phone: str = Field(pattern=PHONE_PATTERN)


class AddressPatch(RequestModel):
    label: str | None = Field(default=None, min_length=1, max_length=40)
    location: GeoPoint | None = None
    area: str | None = Field(default=None, min_length=2, max_length=80)
    landmark: str | None = Field(default=None, max_length=160)
    notes: str | None = Field(default=None, max_length=300)
    contact_phone: str | None = Field(default=None, pattern=PHONE_PATTERN)


class AddressOut(BaseModel):
    id: uuid.UUID
    label: str
    location: GeoPoint
    area: str
    landmark: str | None
    notes: str | None
    contact_phone: str
    zone: str | None = None
    is_default: bool = False
