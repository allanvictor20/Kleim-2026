"""Payments behind the provider adapter (SDD §13, PAY-01..03, NFR-02, NFR-11).

* The mobile-money prompt is sent only after the seller accepts (ADR-006).
* Webhooks are the source of truth; the reconciliation job only fills gaps.
* A duplicate webhook never changes anything twice.
"""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit
from app.core import clock
from app.core.config import settings
from app.core.config_store import get_configs
from app.core.db import commit, sessionmaker
from app.core.errors import DomainError, Forbidden, NotFound, Unauthorized
from app.core.events import DomainEvent, bus
from app.identity import service as identity
from app.identity.service import CurrentUser
from app.integrations.payments import InvalidSignature, SimulatedProvider, get_provider
from app.orders import service as orders
from app.orders.schemas import PaymentInfo
from app.orders.service import Order
from app.payments import repository
from app.payments.models import Payment, Refund

log = logging.getLogger("kleim.payments")

FINAL = {"succeeded", "failed", "expired", "cancelled"}


async def _limits(session: AsyncSession) -> tuple[int, int]:
    cfg = await get_configs(session, ["payments.max_prompts", "timers.payment_window_minutes"])
    return int(cfg["payments.max_prompts"]), int(cfg["timers.payment_window_minutes"])


async def _new_attempt(session: AsyncSession, order: Order, attempt: int, expires_at: Any) -> Payment:
    payment = Payment(
        id=uuid.uuid4(),
        order_id=order.id,
        provider=settings.payment_provider,
        method=order.payment_method,
        amount=order.total,
        status="pending",
        attempt=attempt,
        expires_at=expires_at,
        created_at=clock.now(),
    )
    payment.idempotency_key = f"pay-{payment.id}"
    await repository.add(session, payment)
    order.payment_status = "pending"
    await bus.publish(
        session,
        "payment.requested",
        {
            "payment_id": str(payment.id),
            "order_id": str(order.id),
            "customer_id": str(order.customer_id),
            "attempt": attempt,
        },
    )
    return payment


# ------------------------------------------------------------------ event handlers


async def on_order_accepted(session: AsyncSession, event: DomainEvent) -> None:
    """In the accept transaction: mobile-money orders wait for payment (PAY-03)."""
    if event.payload.get("payment_method") == "cod":
        return
    order = await orders.system_transition(
        session, uuid.UUID(event.payload["order_id"]), "AWAITING_PAYMENT", reason="payment requested"
    )
    _max, window = await _limits(session)
    await _new_attempt(session, order, 1, clock.now() + timedelta(minutes=window))


async def send_prompt(event: DomainEvent) -> None:
    """After commit: ask the provider to prompt the customer's phone. Failures never undo the order."""
    async with sessionmaker()() as session:
        payment = await repository.get(session, uuid.UUID(event.payload["payment_id"]), lock=True)
        if payment is None or payment.status != "pending" or payment.provider_reference:
            return
        order = await orders.get_order(session, payment.order_id)
        phone = (await identity.phones_for(session, [order.customer_id])).get(order.customer_id, "")
        try:
            intent = await get_provider(payment.provider).request_payment(
                order.id, payment.amount, phone, payment.idempotency_key or str(payment.id), payment.method
            )
        except Exception:
            log.exception("Payment prompt failed; the customer can retry")
            return
        payment.provider_reference = intent.provider_reference
        payment.raw_response = intent.raw
        await commit(session)


# ------------------------------------------------------------------ customer actions


async def pay(
    session: AsyncSession, user: CurrentUser, order_id: uuid.UUID, method: str, idempotency_key: str
) -> Payment | None:
    """Start or retry the prompt, or switch to cash on delivery (returns None)."""
    order = await orders.get_order(session, order_id, lock=True)
    if order.customer_id != user.id:
        raise NotFound("Order")
    if order.status != "AWAITING_PAYMENT":
        raise DomainError(
            "INVALID_TRANSITION",
            "This order isn’t waiting for payment",
            {"from": order.status, "to": "AWAITING_PAYMENT"},
        )
    attempts = list(await repository.for_order(session, order.id))
    if method == "cod":
        for p in attempts:
            if p.status == "pending":
                p.status = "cancelled"
        await orders.switch_to_cod(session, order, user.id)
        await commit(session)
        return None
    existing = await repository.by_idempotency_key(session, f"retry-{idempotency_key}")
    if existing is not None:
        return existing
    max_prompts, window = await _limits(session)
    expires_at = attempts[0].expires_at if attempts else clock.now() + timedelta(minutes=window)
    if len(attempts) >= max_prompts or (expires_at and expires_at <= clock.now()):
        raise DomainError(
            "PAYMENT_FAILED",
            "No more payment prompts. Switch to cash on delivery or order again.",
            {"attempts": len(attempts)},
        )
    for p in attempts:
        if p.status == "pending":
            p.status = "cancelled"
    order.payment_method = method
    payment = await _new_attempt(session, order, len(attempts) + 1, expires_at)
    payment.idempotency_key = f"retry-{idempotency_key}"
    await commit(session)
    return payment


# ------------------------------------------------------------------ outcomes


async def apply_outcome(
    session: AsyncSession, payment: Payment, status: str, raw: dict[str, Any] | None
) -> bool:
    """Record a provider outcome once. Returns False for duplicates (NFR-11)."""
    if payment.status in FINAL or status == "pending":
        return False
    payment.status = status
    payment.raw_response = {**(payment.raw_response or {}), "outcome": raw or {}}
    order = await orders.get_order(session, payment.order_id, lock=True)
    payload = {
        "payment_id": str(payment.id),
        "order_id": str(order.id),
        "amount": payment.amount,
        "method": payment.method,
        "customer_id": str(order.customer_id),
        "store_id": str(order.store_id),
        "order_code": order.code,
    }
    if status == "succeeded":
        if order.status == "AWAITING_PAYMENT":
            await orders.system_transition(session, order.id, "CONFIRMED", reason="payment received")
            await orders.system_transition(session, order.id, "PREPARING")
            order.payment_status = "paid"
        else:  # money arrived after the order ended: refund it
            order.payment_status = "paid"
            await record_refund(
                session, order.id, payment.amount, "payment after order closed", None, payment.id
            )
        await bus.publish(session, "payment.succeeded", payload)
        return True
    max_prompts, _window = await _limits(session)
    attempts = list(await repository.for_order(session, order.id))
    window_over = bool(payment.expires_at and payment.expires_at <= clock.now())
    if order.status == "AWAITING_PAYMENT" and (
        len(attempts) >= max_prompts or window_over or status == "expired"
    ):
        await orders.system_transition(session, order.id, "PAYMENT_FAILED", reason=f"payment {status}")
        order.payment_status = "failed"
    else:
        order.payment_status = "failed_retryable"
    await bus.publish(session, "payment.failed", {**payload, "final": order.status == "PAYMENT_FAILED"})
    return True


async def handle_webhook(
    session: AsyncSession, provider_name: str, headers: dict[str, str], body: bytes
) -> bool:
    try:
        provider = get_provider(provider_name)
    except LookupError as exc:
        raise NotFound("Payment provider") from exc
    try:
        event = provider.verify_webhook(headers, body)
    except (InvalidSignature, ValueError, KeyError) as exc:
        raise Unauthorized("Invalid webhook signature") from exc
    payment = await repository.by_reference(session, event.provider_reference)
    if payment is None:
        raise NotFound("Payment")
    changed = await apply_outcome(session, payment, event.status, event.raw)
    await commit(session)
    return changed


async def reconcile(session: AsyncSession) -> dict[str, int]:
    """Every 60 s: poll pending payments the webhook missed, then expire finished windows."""
    polled = expired = 0
    for payment in await repository.pending(session):
        if payment.provider_reference:
            status = await get_provider(payment.provider).get_status(payment.provider_reference)
            if status != "pending" and await apply_outcome(session, payment, status, {"source": "reconcile"}):
                polled += 1
                continue
        timed_out = payment.expires_at is not None and payment.expires_at <= clock.now()
        if timed_out and await apply_outcome(session, payment, "expired", {"source": "timeout"}):
            expired += 1
    await commit(session)
    return {"polled": polled, "expired": expired}


async def simulate(session: AsyncSession, payment_id: uuid.UUID, outcome: str) -> Payment:
    """Developer page / tests: force success, failure or timeout through the signed webhook path."""
    if settings.is_production:
        raise Forbidden("Not available in production")
    payment = await repository.get(session, payment_id)
    if payment is None:
        raise NotFound("Payment")
    provider = get_provider(payment.provider)
    if not isinstance(provider, SimulatedProvider):
        raise Forbidden("Only the simulated provider can be forced")
    if not payment.provider_reference:
        await send_prompt(DomainEvent("payment.requested", {"payment_id": str(payment.id)}))
        await session.refresh(payment)
    if not payment.provider_reference:
        raise DomainError("PAYMENT_FAILED", "The prompt could not be sent")
    status = {"success": "succeeded", "failure": "failed", "timeout": "expired"}[outcome]
    await provider.set_outcome(payment.provider_reference, status)  # type: ignore[arg-type]
    body = SimulatedProvider.webhook_payload(payment.provider_reference, status)  # type: ignore[arg-type]
    from app.integrations.payments import SIGNATURE_HEADER, sign_body

    await handle_webhook(session, provider.name, {SIGNATURE_HEADER: sign_body(body)}, body)
    await session.refresh(payment)
    return payment


async def pending_payments(session: AsyncSession) -> list[Payment]:
    return list(await repository.pending(session))


async def stuck_payments(session: AsyncSession, minutes: int = 15) -> list[Payment]:
    return list(await repository.pending_stuck(session, clock.now() - timedelta(minutes=minutes)))


# ------------------------------------------------------------------ refunds


async def record_refund(
    session: AsyncSession,
    order_id: uuid.UUID,
    amount: int,
    reason: str,
    actor_id: uuid.UUID | None,
    payment_id: uuid.UUID | None = None,
) -> Refund:
    """Refunds create a record (and ledger entries via the event) even when executed manually (SDD §13.3)."""
    if amount <= 0:
        raise DomainError("VALIDATION_ERROR", "Refund amount must be positive")
    if payment_id is None:
        paid = [p for p in await repository.for_order(session, order_id) if p.status == "succeeded"]
        payment_id = paid[-1].id if paid else None
    refund = Refund(
        id=uuid.uuid4(),
        order_id=order_id,
        payment_id=payment_id,
        amount=amount,
        reason=reason,
        status="pending",
        created_by=actor_id,
        created_at=clock.now(),
    )
    await repository.add(session, refund)
    if actor_id:
        await record_audit(
            session,
            actor_id,
            "refund.record",
            "refund",
            refund.id,
            None,
            {"order_id": str(order_id), "amount": amount, "reason": reason},
        )
    await bus.publish(
        session,
        "refund.recorded",
        {
            "refund_id": str(refund.id),
            "order_id": str(order_id),
            "amount": amount,
            "prepaid": payment_id is not None,
        },
    )
    return refund


async def mark_refund(
    session: AsyncSession, refund_id: uuid.UUID, status: str, reference: str | None, actor_id: uuid.UUID
) -> Refund:
    refund = await repository.get_refund(session, refund_id)
    if refund is None:
        raise NotFound("Refund")
    before = {"status": refund.status}
    refund.status = status
    refund.reference = reference
    await record_audit(
        session,
        actor_id,
        f"refund.{status}",
        "refund",
        refund.id,
        before,
        {"status": status, "reference": reference},
    )
    await bus.publish(
        session,
        f"refund.{status}",
        {
            "refund_id": str(refund.id),
            "order_id": str(refund.order_id),
            "amount": refund.amount,
            "prepaid": refund.payment_id is not None,
        },
    )
    await commit(session)
    return refund


async def refunds_for_order(session: AsyncSession, order_id: uuid.UUID) -> list[Refund]:
    return list(await repository.refunds_for_order(session, order_id))


async def paid_amount(session: AsyncSession, order_id: uuid.UUID) -> int:
    return sum(p.amount for p in await repository.for_order(session, order_id) if p.status == "succeeded")


# ------------------------------------------------------------------ order view extension


async def payment_info(session: AsyncSession, order: Order) -> PaymentInfo | None:
    attempts = list(await repository.for_order(session, order.id))
    if not attempts:
        return None
    latest = attempts[-1]
    max_prompts, _ = await _limits(session)
    return PaymentInfo(
        id=latest.id,
        method=latest.method,
        status=latest.status,
        prompts_sent=len(attempts),
        max_prompts=max_prompts,
        expires_at=attempts[0].expires_at,
        provider_reference=latest.provider_reference,
    )


async def order_extension(session: AsyncSession, order: Order, view: str) -> dict[str, Any]:
    return {"payment": await payment_info(session, order)}
