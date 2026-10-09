import uuid

from pydantic import BaseModel, Field

from app.catalog.schemas import StoreRef
from app.core.schemas import RequestModel


class CartItemInput(RequestModel):
    variant_id: uuid.UUID
    quantity: int = Field(ge=1, le=20)
    replace_cart: bool = False


class CartItemPatch(RequestModel):
    quantity: int = Field(ge=1, le=20)


class CartItemOut(BaseModel):
    id: uuid.UUID
    variant_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    image_url: str | None = None
    size: str
    colour: str
    quantity: int
    unit_price: int
    price_changed: bool = False
    available: int


class CartOut(BaseModel):
    id: uuid.UUID | None = None
    store: StoreRef | None = None
    items: list[CartItemOut] = []
    subtotal: int = 0
    count: int = 0
