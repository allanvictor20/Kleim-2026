"""Event-to-channel matrix (SDD §18) and message templates (Style Guide §7).

SMS starts with "Kleim:" and never contains full addresses or payment details (M8 rule).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.core.clock import EAT


@dataclass(frozen=True)
class Route:
    audience: str  # customer | seller | rider
    channels: tuple[str, ...]
    critical: bool = False  # cannot be muted


@dataclass(frozen=True)
class Message:
    title: str
    body: str
    sms: str | None = None
    data: dict[str, Any] = field(default_factory=dict)


# SDD §18 notification matrix.
MATRIX: dict[str, tuple[Route, ...]] = {
    "order.placed": (
        Route("customer", ("in_app",)),
        Route("seller", ("sms", "in_app", "push"), critical=True),
    ),
    "seller.reminder": (Route("seller", ("sms", "push"), critical=True),),
    "order.accepted": (Route("customer", ("in_app", "push")), Route("seller", ("in_app",))),
    "order.rejected": (Route("customer", ("in_app", "push", "sms")), Route("seller", ("in_app",))),
    "order.expired": (Route("customer", ("in_app", "push")), Route("seller", ("in_app",))),
    "payment.requested": (Route("customer", ("in_app", "sms"), critical=True),),
    "payment.failed": (Route("customer", ("in_app", "sms"), critical=True),),
    "delivery.offered": (Route("rider", ("push",), critical=True),),
    "delivery.accepted": (Route("customer", ("in_app", "push")), Route("seller", ("in_app",))),
    "order.in_transit": (
        Route("customer", ("in_app", "push", "sms"), critical=True),
        Route("seller", ("in_app",)),
    ),
    "order.delivered": (
        Route("customer", ("in_app", "sms")),
        Route("seller", ("in_app", "sms")),
        Route("rider", ("in_app",)),
    ),
    "order.partially_delivered": (
        Route("customer", ("in_app", "sms")),
        Route("seller", ("in_app", "sms")),
        Route("rider", ("in_app",)),
    ),
    "order.returned": (
        Route("customer", ("in_app", "sms")),
        Route("seller", ("in_app", "sms")),
        Route("rider", ("in_app",)),
    ),
    "order.delivery_failed": (Route("customer", ("in_app", "push")), Route("seller", ("in_app",))),
    "order.cancelled": (Route("customer", ("in_app", "push", "sms")), Route("seller", ("in_app", "sms"))),
    "payout.paid": (Route("seller", ("sms", "in_app")), Route("rider", ("sms", "in_app"))),
    "promise.missed": (Route("customer", ("in_app", "push", "sms")),),
    "stock.confirm_reminder": (Route("seller", ("sms", "in_app")),),
    "role.approved": (Route("self", ("sms", "in_app")),),
}


def _time(iso: str | None) -> str:
    """'5:40 pm' in East Africa Time."""
    if not iso:
        return ""
    dt = datetime.fromisoformat(iso).astimezone(EAT)
    return f"{dt.hour % 12 or 12}:{dt.minute:02d} {'am' if dt.hour < 12 else 'pm'}"


def render(event: str, audience: str, ctx: dict[str, Any]) -> Message:
    code = ctx.get("code", "")
    store = ctx.get("store_name", "the store")
    data = {"order_id": ctx.get("order_id"), "event": event}
    if event == "order.placed":
        if audience == "seller":
            return Message(
                "New order",
                f"Order #{code}: {ctx.get('items', 'items')}. Accept within {ctx.get('window', 10)} minutes.",
                f"Kleim: new order #{code} ({ctx.get('items', 'items')}). Open Kleim Seller to accept "
                f"within {ctx.get('window', 10)} min.",
                data,
            )
        return Message("Order placed", f"Waiting for {store} to confirm order #{code}.", data=data)
    if event == "seller.reminder":
        return Message(
            "Order waiting",
            f"Order #{code} expires in 3 minutes.",
            f"Kleim: order #{code} expires in 3 minutes. Accept or mark out of stock now.",
            data,
        )
    if event == "order.accepted":
        if audience == "seller":
            return Message("Order accepted", f"Start packing order #{code}.", data=data)
        return Message("Store confirmed", f"{store} confirmed order #{code}.", data=data)
    if event == "order.rejected":
        if audience == "seller":
            return Message("Order rejected", f"Order #{code} was rejected.", data=data)
        return Message(
            "Store couldn’t fulfil your order",
            f"{store} couldn’t fulfil order #{code}. Nothing was charged. See similar items nearby.",
            f"Kleim: {store} couldn't fulfil order #{code}. Nothing was charged.",
            data,
        )
    if event == "order.expired":
        if audience == "seller":
            return Message("Order expired", f"Order #{code} expired without a response.", data=data)
        return Message(
            "Store didn’t respond in time",
            f"Order #{code} expired. Nothing was charged. Try a similar item from another store.",
            data=data,
        )
    if event == "payment.requested":
        return Message(
            "Approve the payment prompt",
            f"Approve the payment for order #{code} on your phone.",
            f"Kleim: approve the mobile money prompt for order #{code} on your phone.",
            data,
        )
    if event == "payment.failed":
        return Message(
            "Payment not completed",
            f"The payment for order #{code} didn’t go through. Try again or switch to cash.",
            f"Kleim: payment for order #{code} didn't go through. Open Kleim to retry or pay cash.",
            data,
        )
    if event == "delivery.offered":
        return Message(
            "New delivery offer",
            f"Earn UGX {int(ctx.get('earning', 0)):,}. Accept within 45 seconds.",
            "Kleim: new delivery offer. Open Kleim Rider within 45 seconds.",
            data,
        )
    if event == "delivery.accepted":
        if audience == "seller":
            return Message("Rider assigned", f"A rider is coming for order #{code}.", data=data)
        return Message("Rider assigned", f"A rider is on the way to {store}.", data=data)
    if event == "order.in_transit":
        if audience == "seller":
            return Message("Picked up", f"Order #{code} left with the rider.", data=data)
        arrives = _time(ctx.get("promised_by"))
        return Message(
            "On the way",
            f"Your order #{code} is on the way" + (f", arriving by {arrives}." if arrives else "."),
            f"Kleim: order #{code} is on the way. Give the rider code {ctx.get('dropoff_code')} at the door.",
            data,
        )
    if event in ("order.delivered", "order.partially_delivered", "order.returned"):
        total = int(ctx.get("amount_paid", 0))
        word = {
            "order.delivered": "Delivered",
            "order.partially_delivered": "Delivered, some items returned",
            "order.returned": "All items returned",
        }[event]
        if audience == "seller":
            return Message(
                word, f"Order #{code}: {word.lower()}.", f"Kleim: order #{code} {word.lower()}.", data
            )
        if audience == "rider":
            return Message(word, f"Order #{code} done. Earned UGX {int(ctx.get('earning', 0)):,}.", data=data)
        body = "Delivered. Enjoy your outfit!" if event == "order.delivered" else f"{word}."
        return Message(
            word,
            f"{body} Order #{code}.",
            f"Kleim: order #{code} {word.lower()}. Paid UGX {total:,}. Thank you."
            if total
            else f"Kleim: order #{code} {word.lower()}. Nothing was charged.",
            data,
        )
    if event == "order.delivery_failed":
        return Message(
            "Delivery failed", f"We couldn’t deliver order #{code}. Support will contact you.", data=data
        )
    if event == "order.cancelled":
        return Message(
            "Order cancelled",
            f"Order #{code} was cancelled by Kleim support. {ctx.get('reason') or ''}",
            f"Kleim: order #{code} was cancelled. Nothing was charged.",
            data,
        )
    if event == "payout.paid":
        amount = int(ctx.get("amount", 0))
        return Message(
            "Payout sent",
            f"UGX {amount:,} was sent to your account.",
            f"Kleim: payout of UGX {amount:,} sent. Ref {ctx.get('reference', '')}.",
            data,
        )
    if event == "promise.missed":
        return Message(
            "Running late",
            f"Order #{code} is running late. We’re on it.",
            f"Kleim: order #{code} is running late. Sorry, we're on it.",
            data,
        )
    if event == "stock.confirm_reminder":
        return Message(
            "Confirm today’s stock",
            "Confirm your stock so your items rank higher today.",
            "Kleim: confirm today's stock in Kleim Seller so customers see your items.",
            data,
        )
    if event == "role.approved":
        return Message(
            "You’re approved",
            f"Your {ctx.get('role')} account is approved. Welcome to Kleim.",
            f"Kleim: your {ctx.get('role')} account is approved.",
            data,
        )
    return Message(event, event, data=data)
