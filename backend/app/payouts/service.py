"""Payout batches, holding period, COD cash limits and remittances (FIN-01, SEL-08, RID-05, SDD §4.4–4.5)."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit
from app.core import clock
from app.core.config_store import get_configs
from app.core.db import commit
from app.core.errors import DomainError, NotFound, validation_error
from app.core.events import bus
from app.identity import service as identity
from app.ledger import rules
from app.ledger import service as ledger
from app.payouts.models import CashRemittance, Payout
from app.stores import service as stores


async def _pending_total(session: AsyncSession, beneficiary_type: str, beneficiary_id: uuid.UUID) -> int:
    value = await session.scalar(
        select(func.coalesce(func.sum(Payout.amount), 0)).where(
            Payout.beneficiary_type == beneficiary_type,
            Payout.beneficiary_id == beneficiary_id,
            Payout.status == "pending",
        )
    )
    return int(value or 0)


async def _paid_total(session: AsyncSession, beneficiary_type: str, beneficiary_id: uuid.UUID) -> int:
    value = await session.scalar(
        select(func.coalesce(func.sum(Payout.amount), 0)).where(
            Payout.beneficiary_type == beneficiary_type,
            Payout.beneficiary_id == beneficiary_id,
            Payout.status == "paid",
        )
    )
    return int(value or 0)


async def seller_balance(session: AsyncSession, store_id: uuid.UUID) -> dict[str, int]:
    """Payable after the 48-hour holding period, held, pending payout and paid (SEL-08, SDD §4.4)."""
    hold = int((await get_configs(session, ["payout.hold_hours"]))["payout.hold_hours"])
    payable = await ledger.seller_payable(session, store_id)
    released = await ledger.seller_payable(session, store_id, before=clock.now() - timedelta(hours=hold))
    pending = await _pending_total(session, "seller", store_id)
    held = max(0, payable - released)
    return {
        "payable_total": payable,
        "held": held,
        "pending_payout": pending,
        "available": max(0, released - pending),
        "paid_total": await _paid_total(session, "seller", store_id),
        "hold_hours": hold,
    }


async def payouts_for(
    session: AsyncSession, beneficiary_type: str, beneficiary_id: uuid.UUID
) -> list[Payout]:
    return list(
        (
            await session.scalars(
                select(Payout)
                .where(Payout.beneficiary_type == beneficiary_type, Payout.beneficiary_id == beneficiary_id)
                .order_by(Payout.created_at.desc())
            )
        ).all()
    )


async def list_payouts(session: AsyncSession, status: str | None) -> list[Payout]:
    stmt = select(Payout).order_by(Payout.created_at.desc()).limit(500)
    if status:
        stmt = stmt.where(Payout.status == status)
    return list((await session.scalars(stmt)).all())


async def create_batch(session: AsyncSession, actor: uuid.UUID | None) -> tuple[uuid.UUID, list[Payout]]:
    """Weekly batch (Appendix C #8): sellers past the hold, riders after netting cash held."""
    minimum = int((await get_configs(session, ["payout.minimum"]))["payout.minimum"])
    batch_id = uuid.uuid4()
    created: list[Payout] = []
    for store_id in await ledger.owners(session, "seller"):
        available = (await seller_balance(session, store_id))["available"]
        if available >= max(minimum, 1):
            store = await stores.get_data(session, store_id)
            p = Payout(
                id=uuid.uuid4(),
                beneficiary_type="seller",
                beneficiary_id=store_id,
                amount=available,
                method=store.payout_method or "mtn",
                account=store.payout_account,
                status="pending",
                batch_id=batch_id,
                created_at=clock.now(),
            )
            session.add(p)
            created.append(p)
    for rider_id in await ledger.owners(session, "rider"):
        earnings = await ledger.rider_earnings_due(session, rider_id)
        cash = await ledger.rider_cash_held(session, rider_id)
        net = min(max(earnings, 0), max(cash, 0))
        if net > 0:  # earnings pay down cash held first (SDD §4.5)
            await ledger.post_transaction(
                session,
                rules.rider_netting(rider_id, net),
                kind="netting",
                description="Earnings netted against cash held",
            )
            earnings -= net
        due = earnings - await _pending_total(session, "rider", rider_id)
        if due >= max(minimum, 1):
            phone = (await identity.phones_for(session, [rider_id])).get(rider_id)
            p = Payout(
                id=uuid.uuid4(),
                beneficiary_type="rider",
                beneficiary_id=rider_id,
                amount=due,
                method="mtn",
                account=phone,
                status="pending",
                batch_id=batch_id,
                created_at=clock.now(),
            )
            session.add(p)
            created.append(p)
    await session.flush()
    await record_audit(
        session,
        actor,
        "payout.batch",
        "payout_batch",
        batch_id,
        None,
        {"payouts": len(created), "total": sum(p.amount for p in created)},
    )
    await commit(session)
    return batch_id, created


async def mark_paid(session: AsyncSession, payout_id: uuid.UUID, reference: str, actor: uuid.UUID) -> Payout:
    """Finance records the transfer reference; the ledger moves money out of the payable (FIN-01)."""
    if len(reference.strip()) < 3:
        raise validation_error("Enter the transfer reference", reference="required")
    payout = await session.scalar(select(Payout).where(Payout.id == payout_id).with_for_update())
    if payout is None:
        raise NotFound("Payout")
    if payout.status != "pending":
        raise DomainError(
            "INVALID_TRANSITION", "This payout is not pending", {"from": payout.status, "to": "paid"}
        )
    key = (
        rules.seller(payout.beneficiary_id)
        if payout.beneficiary_type == "seller"
        else rules.rider_earnings(payout.beneficiary_id)
    )
    await ledger.post_transaction(
        session,
        rules.payout_paid(key, payout.amount),
        kind="payout",
        description=f"Payout {reference.strip()}",
    )
    payout.status = "paid"
    payout.reference = reference.strip()
    payout.paid_at = clock.now()
    await record_audit(
        session,
        actor,
        "payout.mark_paid",
        "payout",
        payout.id,
        {"status": "pending"},
        {"status": "paid", "reference": payout.reference, "amount": payout.amount},
    )
    recipient = payout.beneficiary_id
    if payout.beneficiary_type == "seller":
        recipient = (await stores.get_data(session, payout.beneficiary_id)).owner_user_id
    await bus.publish(
        session,
        "payout.paid",
        {
            "payout_id": str(payout.id),
            "beneficiary_type": payout.beneficiary_type,
            "beneficiary_id": str(recipient),
            "amount": payout.amount,
            "reference": payout.reference,
        },
    )
    await commit(session)
    return payout


async def record_remittance(
    session: AsyncSession,
    rider_id: uuid.UUID,
    amount: int,
    method: str,
    reference: str | None,
    actor: uuid.UUID,
) -> CashRemittance:
    """Rider hands over COD cash; finance records it with a reference (SDD §4.5)."""
    held = await ledger.rider_cash_held(session, rider_id)
    if amount <= 0 or amount > held:
        raise validation_error(f"The rider holds UGX {held:,}", amount=f"must be between 1 and {held}")
    remittance = CashRemittance(
        id=uuid.uuid4(),
        rider_id=rider_id,
        amount=amount,
        method=method,
        reference=reference,
        recorded_by=actor,
        created_at=clock.now(),
    )
    session.add(remittance)
    await ledger.post_transaction(
        session,
        rules.cash_remitted(rider_id, amount),
        kind="remittance",
        description=f"Cash remitted {reference or ''}".strip(),
    )
    await record_audit(
        session,
        actor,
        "remittance.record",
        "rider",
        rider_id,
        {"cash_held": held},
        {"cash_held": held - amount, "amount": amount, "reference": reference},
    )
    await commit(session)
    return remittance


async def remittances(session: AsyncSession, rider_id: uuid.UUID | None = None) -> list[CashRemittance]:
    stmt = select(CashRemittance).order_by(CashRemittance.created_at.desc()).limit(200)
    if rider_id:
        stmt = stmt.where(CashRemittance.rider_id == rider_id)
    return list((await session.scalars(stmt)).all())


async def rider_summary(session: AsyncSession, rider_id: uuid.UUID) -> dict[str, Any]:
    """Earnings today and this week, earnings due, cash held, remittances (RID-05)."""
    local_midnight = clock.now_eat().replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = local_midnight - timedelta(days=local_midnight.weekday())
    key = rules.rider_earnings(rider_id)
    return {
        "today": -await ledger.amount_since(session, key, local_midnight, "delivery"),
        "week": -await ledger.amount_since(session, key, week_start, "delivery"),
        "earnings_due": await ledger.rider_earnings_due(session, rider_id),
        "cash_held": await ledger.rider_cash_held(session, rider_id),
        "pending_payout": await _pending_total(session, "rider", rider_id),
        "paid_total": await _paid_total(session, "rider", rider_id),
    }


async def cash_overdue(session: AsyncSession) -> list[dict[str, Any]]:
    """Riders holding cash with no remittance for N days (SDD §4.5 alert)."""
    days = int((await get_configs(session, ["cod.overdue_days"]))["cod.overdue_days"])
    cutoff = clock.now() - timedelta(days=days)
    out = []
    for rider_id in await ledger.owners(session, "rider"):
        held = await ledger.rider_cash_held(session, rider_id)
        if held <= 0:
            continue
        held_before = await ledger.balance(session, rules.rider_cash(rider_id), before=cutoff)
        if held_before > 0:  # cash older than the limit is still with the rider
            out.append({"rider_id": rider_id, "cash_held": held, "overdue_amount": min(held, held_before)})
    return out


async def riders_cash(session: AsyncSession) -> list[dict[str, Any]]:
    rider_ids = await ledger.owners(session, "rider")
    phones = await identity.phones_for(session, rider_ids)
    return [
        {
            "rider_id": rider_id,
            "phone": phones.get(rider_id),
            "cash_held": await ledger.rider_cash_held(session, rider_id),
            "earnings_due": await ledger.rider_earnings_due(session, rider_id),
        }
        for rider_id in rider_ids
    ]
