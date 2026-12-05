from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.schemas import RequestModel

TryOnCategory = Literal["tops", "bottoms", "one-pieces"]
GarmentPhotoType = Literal["model", "flat-lay"]


class TryOnPhotoStatus(BaseModel):
    has_photo: bool
    updated_at: datetime | None = None


class TryOnSupport(BaseModel):
    supported: bool
    category: TryOnCategory | None = Field(
        default=None, description="Garment type the model uses; null when the product can't be tried on"
    )


class TryOnInput(RequestModel):
    photo_type: GarmentPhotoType = Field(
        default="model",
        description='"model" when the product photo shows someone wearing it, "flat-lay" when laid flat',
    )


class TryOnResult(BaseModel):
    image: str = Field(description="Generated picture as a data URL (image/jpeg); not stored by Kleim")
    category: TryOnCategory
    photo_type: GarmentPhotoType
    generated_in_ms: int
