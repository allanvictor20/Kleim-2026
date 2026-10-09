"""Payment provider adapter (SDD §13.2). The simulated provider ships with the MVP (ADR-003).

Order logic only ever sees ``PaymentProvider``; swapping in Flutterwave or Pesapal in M12 means
adding a class here.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass
from typing import Any, Literal, Protocol, cast

from app.core.config import settings
from app.core.redis import get_redis

PaymentStatus = Literal["pending", "succeeded", "failed", "expired"]
SIGNATURE_HEADER = "x-kleim-signature"


@dataclass(frozen=True)
class PaymentIntent:
    provider_reference: str
    status: PaymentStatus
    raw: dict[str, Any]


@dataclass(frozen=True)
class RefundResult:
    reference: str
    status: Literal["pending", "succeeded", "failed"]


@dataclass(frozen=True)
class WebhookEvent:
    provider_reference: str
    status: PaymentStatus
    raw: dict[str, Any]


class InvalidSignature(Exception):
    pass


class PaymentProvider(Protocol):
    name: str

    async def request_payment(
        self, order_id: uuid.UUID, amount_ugx: int, phone: str, idempotency_key: str, method: str
    ) -> PaymentIntent: ...

    async def get_status(self, provider_reference: str) -> PaymentStatus: ...

    async def refund(self, provider_reference: str, amount_ugx: int, reason: str) -> RefundResult: ...

    def verify_webhook(self, headers: dict[str, str], body: bytes) -> WebhookEvent: ...


def sign_body(body: bytes, secret: str | None = None) -> str:
    return hmac.new((secret or settings.webhook_secret).encode(), body, hashlib.sha256).hexdigest()


class SimulatedProvider:
    """Every request stays pending until a developer forces an outcome (POST /dev/payments/{id}/simulate)."""

    name = "simulated"

    async def request_payment(
        self, order_id: uuid.UUID, amount_ugx: int, phone: str, idempotency_key: str, method: str
    ) -> PaymentIntent:
        redis = get_redis()
        existing = await redis.get(f"simpay:idem:{idempotency_key}")
        if existing:
            return PaymentIntent(existing, await self.get_status(existing), {"replayed": True})
        reference = f"SIM-{uuid.uuid4().hex[:16].upper()}"
        await redis.set(f"simpay:idem:{idempotency_key}", reference, ex=86400)
        await redis.set(f"simpay:{reference}", "pending", ex=86400)
        return PaymentIntent(
            reference,
            "pending",
            {"order_id": str(order_id), "amount": amount_ugx, "method": method, "prompt": "sent"},
        )

    async def get_status(self, provider_reference: str) -> PaymentStatus:
        value = await get_redis().get(f"simpay:{provider_reference}")
        if value in ("pending", "succeeded", "failed", "expired"):
            return cast(PaymentStatus, value)
        return "pending"

    async def set_outcome(self, provider_reference: str, status: PaymentStatus) -> None:
        await get_redis().set(f"simpay:{provider_reference}", status, ex=86400)

    async def refund(self, provider_reference: str, amount_ugx: int, reason: str) -> RefundResult:
        return RefundResult(f"SIMR-{uuid.uuid4().hex[:12].upper()}", "succeeded")

    def verify_webhook(self, headers: dict[str, str], body: bytes) -> WebhookEvent:
        given = {k.lower(): v for k, v in headers.items()}.get(SIGNATURE_HEADER, "")
        if not hmac.compare_digest(given, sign_body(body)):
            raise InvalidSignature("Bad webhook signature")
        data = json.loads(body)
        status = data.get("status")
        if status not in ("pending", "succeeded", "failed", "expired"):
            raise InvalidSignature("Unknown status")
        return WebhookEvent(str(data["provider_reference"]), status, data)

    @staticmethod
    def webhook_payload(provider_reference: str, status: PaymentStatus) -> bytes:
        return json.dumps(
            {"provider_reference": provider_reference, "status": status, "event_id": uuid.uuid4().hex}
        ).encode()


_providers: dict[str, PaymentProvider] = {}


def get_provider(name: str | None = None) -> PaymentProvider:
    key = name or settings.payment_provider
    if key not in _providers:
        if key == "simulated":
            _providers[key] = SimulatedProvider()
        else:  # real aggregators arrive in M12 behind this same interface (ADR-003)
            raise LookupError(f"Payment provider {key!r} is not configured")
    return _providers[key]


def set_provider(name: str, provider: PaymentProvider) -> None:
    _providers[name] = provider
