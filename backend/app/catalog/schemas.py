import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.core.schemas import RequestModel

ProductStatus = Literal["draft", "active", "hidden", "removed"]


class VariantInput(RequestModel):
    sku: str | None = Field(default=None, max_length=40)
    size: str = Field(min_length=1, max_length=12)
    colour: str = Field(min_length=1, max_length=30)
    price_override: int | None = Field(default=None, ge=500)
    stock_quantity: int = Field(ge=0, le=100000)

    @field_validator("size")
    @classmethod
    def _size(cls, v: str) -> str:
        return v.strip().upper()

    @field_validator("colour")
    @classmethod
    def _colour(cls, v: str) -> str:
        return v.strip().lower()


class VariantOut(BaseModel):
    id: uuid.UUID
    sku: str | None = None
    size: str
    colour: str
    price_override: int | None = None
    price: int
    stock_quantity: int
    reserved_quantity: int = 0
    available: int
    active: bool


class ProductCreate(RequestModel):
    store_id: uuid.UUID | None = None
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    category_id: uuid.UUID | None = None
    base_price: int = Field(ge=500, le=50_000_000)
    style_tags: list[str] = Field(default_factory=list, max_length=8)
    occasion_tags: list[str] = Field(default_factory=list, max_length=9)
    attributes: dict[str, Any] | None = None
    status: Literal["draft", "active"] = "draft"
    variants: list[VariantInput] = Field(default_factory=list, max_length=60)


class ProductPatch(RequestModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    category_id: uuid.UUID | None = None
    base_price: int | None = Field(default=None, ge=500, le=50_000_000)
    style_tags: list[str] | None = Field(default=None, max_length=8)
    occasion_tags: list[str] | None = Field(default=None, max_length=9)
    attributes: dict[str, Any] | None = None
    status: ProductStatus | None = None
    variants: list[VariantInput] | None = Field(default=None, max_length=60)


class ImageInput(RequestModel):
    url: str = Field(min_length=8, max_length=600)
    alt_text: str | None = Field(default=None, max_length=160)
    sort_order: int | None = Field(default=None, ge=0, le=20)


class ImageOut(BaseModel):
    id: uuid.UUID
    url: str
    alt_text: str | None = None
    sort_order: int


class StoreRef(BaseModel):
    id: uuid.UUID
    name: str


class ProductSummary(BaseModel):
    id: uuid.UUID
    name: str
    price: int
    image_url: str | None = None
    store: StoreRef
    distance_km: float | None = None
    in_stock: bool
    arrives: str | None = None
    reasons: list[str] = []


class ProductDetail(ProductSummary):
    description: str | None = None
    images: list[ImageOut] = []
    style_tags: list[str] = []
    occasion_tags: list[str] = []
    variants: list[VariantOut] = []
    status: str
    category_id: uuid.UUID | None = None
    attributes: dict[str, Any] | None = None
    arrives_by: datetime | None = None
    reliability_score: int | None = None


class SellerProduct(ProductDetail):
    base_price: int
    stock_confirmed_at: datetime | None = None
    low_stock: bool = False
    created_at: datetime


class SellerProductPage(BaseModel):
    items: list[SellerProduct]
    next_cursor: str | None = None


class StockUpdate(RequestModel):
    stock_quantity: int = Field(ge=0, le=100000)


class Tag(BaseModel):
    key: str
    label: str


class TagsOut(BaseModel):
    occasions: list[Tag]
    styles: list[Tag]


class CategoryOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    children: list["CategoryOut"] = []


class UploadSignature(BaseModel):
    upload_url: str
    params: dict[str, Any]


class ImportResult(BaseModel):
    products_created: int
    variants_created: int


class StockConfirm(RequestModel):
    product_ids: list[uuid.UUID] | None = None
    store_id: uuid.UUID | None = None
