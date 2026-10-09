"""Builders for stores, products and variants (M2 onward)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.models import Product, ProductImage, ProductVariant
from app.core.clock import now
from app.core.geo import point_wkt
from app.identity.models import User
from app.stores.models import Store

OPEN_ALL_DAY = {
    d: {"open": "00:00", "close": "23:59"} for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
}


async def make_store(
    session: AsyncSession,
    owner: User,
    *,
    status: str = "active",
    lat: float = 0.3136,
    lng: float = 32.5811,
    hours: dict[str, Any] | None = None,
    radius_km: int = 10,
    name: str = "Bella Boutique",
    prep_minutes: int = 15,
) -> Store:
    store = Store(
        owner_user_id=owner.id,
        name=name,
        location=point_wkt(lat, lng),
        address_text="Kampala Road",
        status=status,
        opening_hours=hours or OPEN_ALL_DAY,
        prep_minutes=prep_minutes,
        service_radius_km=radius_km,
        payout_method="mtn",
        payout_account=owner.phone,
    )
    session.add(store)
    await session.commit()
    await session.refresh(store)
    return store


async def make_product(
    session: AsyncSession,
    store: Store,
    *,
    name: str = "Kitenge wrap dress",
    price: int = 145000,
    stock: dict[tuple[str, str], int] | None = None,
    status: str = "active",
    occasions: list[str] | None = None,
    styles: list[str] | None = None,
    image: bool = True,
) -> Product:
    stock = stock if stock is not None else {("M", "red"): 3, ("L", "red"): 1}
    product = Product(
        store_id=store.id,
        name=name,
        base_price=price,
        status=status,
        occasion_tags=occasions if occasions is not None else ["wedding"],
        style_tags=styles or ["elegant"],
        stock_confirmed_at=now(),
        images=[ProductImage(url="https://example.com/a.jpg", sort_order=0, alt_text=name)] if image else [],
        variants=[
            ProductVariant(size=s, colour=c, stock_quantity=q, reserved_quantity=0, active=True)
            for (s, c), q in stock.items()
        ],
    )
    session.add(product)
    await session.commit()
    await session.refresh(product)
    return product


def variant(product: Product, size: str, colour: str) -> ProductVariant:
    return next(v for v in product.variants if v.size == size and v.colour == colour)


async def make_zone(
    session: AsyncSession,
    *,
    name: str = "Kampala Central",
    ring: list[tuple[float, float]] | None = None,
    surcharge: int = 0,
    active: bool = True,
) -> Any:
    from app.core.geo import polygon_wkt
    from app.pricing.models import DeliveryZone

    zone = DeliveryZone(
        name=name,
        area=polygon_wkt(ring or [(0.28, 32.54), (0.28, 32.63), (0.37, 32.63), (0.37, 32.54)]),
        surcharge=surcharge,
        active=active,
    )
    session.add(zone)
    await session.commit()
    return zone
