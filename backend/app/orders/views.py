"""Order responses. Other modules contribute fields (payment, delivery) through ``EXTENSIONS`` so the
orders module never imports them."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.schemas import StoreRef
from app.orders.models import Order
from app.orders.schemas import OrderAddress, OrderItemOut, OrderOut, StatusEvent
from app.stores import service as stores

View = Literal["customer", "seller", "staff", "rider"]
Extension = Callable[[AsyncSession, Order, View], Awaitable[dict[str, Any]]]

EXTENSIONS: list[Extension] = []


def register_extension(ext: Extension) -> None:
    if ext not in EXTENSIONS:
        EXTENSIONS.append(ext)


def _address(order: Order, view: View) -> OrderAddress | None:
    snap = order.address_snapshot
    if view in ("customer", "staff"):
        return OrderAddress(
            label=snap.get("label"),
            area=snap.get("area", ""),
            landmark=snap.get("landmark"),
            notes=snap.get("notes"),
            lat=snap.get("lat"),
            lng=snap.get("lng"),
            contact_phone=snap.get("contact_phone"),
        )
    if view == "seller":  # sellers see the area only; phone numbers stay private (SDD §21)
        return OrderAddress(area=snap.get("area", ""))
    return None


async def order_out(session: AsyncSession, order: Order, view: View) -> OrderOut:
    store = await stores.get_data(session, order.store_id)
    out = OrderOut(
        id=order.id,
        code=order.code,
        status=order.status,
        store=StoreRef(id=store.id, name=store.name),
        items=[
            OrderItemOut(
                id=i.id,
                product_id=i.product_id,
                product_name=i.product_name_snapshot,
                image_url=i.image_url_snapshot,
                size=i.size_snapshot,
                colour=i.colour_snapshot,
                quantity=i.quantity,
                unit_price=i.unit_price,
                outcome=i.outcome if i.outcome in ("kept", "returned") else None,  # type: ignore[arg-type]
                returned_quantity=i.returned_quantity,
            )
            for i in order.items
        ],
        subtotal=order.subtotal,
        delivery_fee=order.delivery_fee,
        small_order_fee=order.small_order_fee,
        discount_total=order.discount_total,
        total=order.total,
        payment_method=order.payment_method,
        payment_status=order.payment_status,
        try_at_door=order.try_at_door,
        seller_deadline_at=order.seller_deadline_at,
        promised_by=order.promised_by,
        created_at=order.created_at,
        address=_address(order, view),
        history=[
            StatusEvent(from_status=h.from_status, to_status=h.to_status, reason=h.reason, at=h.created_at)
            for h in order.history
        ],
        can_cancel=view == "customer" and order.status == "PENDING_SELLER",
        commission_amount=order.commission_amount if view in ("seller", "staff") else None,
    )
    for ext in EXTENSIONS:
        for key, value in (await ext(session, order, view)).items():
            setattr(out, key, value)
    return out
