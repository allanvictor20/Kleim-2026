"""Double-entry ledger (PAY-04, NFR-12, ADR-007).

post_transaction() rejects anything that does not sum to zero; entries are append-only and balances
are always derived. Posting rules run inside the transaction that caused them, so money and state
never disagree (NFR-03).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.events import DomainEvent
from app.ledger import rules
from app.ledger.models import LedgerAccount, LedgerEntry
from app.ledger.rules import AccountKey, Line

PLATFORM_ID = uuid.UUID(int=0)  # platform accounts use a fixed owner id so the unique key applies


def _owner(owner_id: uuid.UUID | None) -> uuid.UUID:
    return owner_id or PLATFORM_ID


async def account(session: AsyncSession, key: AccountKey) -> LedgerAccount:
    owner_type, owner_id, account_type = key
    acct = await session.scalar(
        select(LedgerAccount).where(
            LedgerAccount.owner_type == owner_type,
            LedgerAccount.owner_id == _owner(owner_id),
            LedgerAccount.account_type == account_type,
        )
    )
    if acct is None:
        acct = LedgerAccount(
            id=uuid.uuid4(),
            owner_type=owner_type,
            owner_id=_owner(owner_id),
            account_type=account_type,
            currency="UGX",
        )
        session.add(acct)
        await session.flush()
    return acct


async def post_transaction(
    session: AsyncSession,
    lines: list[Line],
    *,
    kind: str,
    order_id: uuid.UUID | None = None,
    description: str | None = None,
) -> uuid.UUID:
    """Write one balanced transaction; raises rules.Unbalanced otherwise."""
    checked = rules.check(lines)
    tx = uuid.uuid4()
    now = clock.now()
    for key, amount in checked:
        acct = await account(session, key)
        session.add(
            LedgerEntry(
                transaction_id=tx,
                account_id=acct.id,
                amount=amount,
                order_id=order_id,
                kind=kind,
                description=description,
                created_at=now,
            )
        )
    await session.flush()
    return tx


async def balance(session: AsyncSession, key: AccountKey, *, before: datetime | None = None) -> int:
    owner_type, owner_id, account_type = key
    stmt = (
        select(func.coalesce(func.sum(LedgerEntry.amount), 0))
        .join(LedgerAccount, LedgerAccount.id == LedgerEntry.account_id)
        .where(
            LedgerAccount.owner_type == owner_type,
            LedgerAccount.owner_id == _owner(owner_id),
            LedgerAccount.account_type == account_type,
        )
    )
    if before is not None:
        stmt = stmt.where(LedgerEntry.created_at < before)
    return int(await session.scalar(stmt) or 0)


async def rider_cash_held(session: AsyncSession, rider_id: uuid.UUID) -> int:
    return await balance(session, rules.rider_cash(rider_id))


async def rider_earnings_due(session: AsyncSession, rider_id: uuid.UUID) -> int:
    return -await balance(session, rules.rider_earnings(rider_id))


async def seller_payable(
    session: AsyncSession, store_id: uuid.UUID, *, before: datetime | None = None
) -> int:
    return -await balance(session, rules.seller(store_id), before=before)


async def has_posting(session: AsyncSession, order_id: uuid.UUID, kind: str) -> bool:
    found = await session.scalar(
        select(LedgerEntry.id).where(LedgerEntry.order_id == order_id, LedgerEntry.kind == kind).limit(1)
    )
    return found is not None


async def entries_for_account(
    session: AsyncSession, key: AccountKey, limit: int = 200
) -> list[tuple[LedgerEntry, str]]:
    owner_type, owner_id, account_type = key
    rows = await session.execute(
        select(LedgerEntry, LedgerAccount.account_type)
        .join(LedgerAccount, LedgerAccount.id == LedgerEntry.account_id)
        .where(
            LedgerAccount.owner_type == owner_type,
            LedgerAccount.owner_id == _owner(owner_id),
            LedgerAccount.account_type == account_type,
        )
        .order_by(LedgerEntry.created_at.desc(), LedgerEntry.id.desc())
        .limit(limit)
    )
    return [(r[0], r[1]) for r in rows]


async def amount_since(
    session: AsyncSession, key: AccountKey, since: datetime, kind: str | None = None
) -> int:
    owner_type, owner_id, account_type = key
    stmt = (
        select(func.coalesce(func.sum(LedgerEntry.amount), 0))
        .join(LedgerAccount, LedgerAccount.id == LedgerEntry.account_id)
        .where(
            LedgerAccount.owner_type == owner_type,
            LedgerAccount.owner_id == _owner(owner_id),
            LedgerAccount.account_type == account_type,
            LedgerEntry.created_at >= since,
        )
    )
    if kind:
        stmt = stmt.where(LedgerEntry.kind == kind)
    return int(await session.scalar(stmt) or 0)


async def unbalanced_transactions(session: AsyncSession) -> list[uuid.UUID]:
    """Nightly check (Database Design §5.4): must return nothing."""
    rows = await session.scalars(
        select(LedgerEntry.transaction_id)
        .group_by(LedgerEntry.transaction_id)
        .having(func.sum(LedgerEntry.amount) != 0)
    )
    return list(rows.all())


async def totals_by_account(
    session: AsyncSession, start: datetime | None, end: datetime | None
) -> list[dict[str, Any]]:
    stmt = (
        select(
            LedgerAccount.owner_type,
            LedgerAccount.owner_id,
            LedgerAccount.account_type,
            func.coalesce(func.sum(LedgerEntry.amount), 0),
        )
        .join(LedgerEntry, LedgerEntry.account_id == LedgerAccount.id)
        .group_by(LedgerAccount.owner_type, LedgerAccount.owner_id, LedgerAccount.account_type)
        .order_by(LedgerAccount.owner_type, LedgerAccount.account_type)
    )
    if start:
        stmt = stmt.where(LedgerEntry.created_at >= start)
    if end:
        stmt = stmt.where(LedgerEntry.created_at < end)
    return [
        {
            "owner_type": r[0],
            "owner_id": None if r[1] == PLATFORM_ID else r[1],
            "account_type": r[2],
            "balance": int(r[3]),
            "display": rules.display(r[2], int(r[3])),
        }
        for r in await session.execute(stmt)
    ]


async def per_order_breakdown(
    session: AsyncSession, store_id: uuid.UUID, limit: int = 50
) -> list[dict[str, Any]]:
    """Seller payable per order (net after commission and seller-funded discounts) for the payouts tab."""
    rows = await session.execute(
        select(LedgerEntry.order_id, func.sum(LedgerEntry.amount), func.max(LedgerEntry.created_at))
        .join(LedgerAccount, LedgerAccount.id == LedgerEntry.account_id)
        .where(
            LedgerAccount.owner_type == "seller",
            LedgerAccount.owner_id == store_id,
            LedgerEntry.kind == "delivery",
            LedgerEntry.order_id.is_not(None),
        )
        .group_by(LedgerEntry.order_id)
        .order_by(func.max(LedgerEntry.created_at).desc())
        .limit(limit)
    )
    return [{"order_id": r[0], "net": -int(r[1]), "at": r[2]} for r in rows]


# ------------------------------------------------------------------ posting rules on events (in transaction)


async def on_payment_succeeded(session: AsyncSession, event: DomainEvent) -> None:
    p = event.payload
    await post_transaction(
        session,
        rules.payment_received(int(p["amount"])),
        kind="payment",
        order_id=uuid.UUID(p["order_id"]),
        description=f"Mobile money for order {p.get('order_code')}",
    )


async def on_delivery_completed(session: AsyncSession, event: DomainEvent) -> None:
    p = event.payload
    order_id = uuid.UUID(p["order_id"])
    if await has_posting(session, order_id, "delivery"):
        return
    rider_id = uuid.UUID(p["rider_id"]) if p.get("rider_id") else None
    s = p.get("settlement")
    if s is None:  # everything returned after a failure: the rider is still paid for the trip
        earning = int(p.get("rider_earning", 0))
        if rider_id and earning:
            await post_transaction(
                session,
                [(rules.platform("delivery_revenue"), earning), (rules.rider_earnings(rider_id), -earning)],
                kind="delivery",
                order_id=order_id,
                description="Failed delivery: rider trip",
            )
        return
    posting = rules.DeliveryPosting(
        store_id=uuid.UUID(p["store_id"]),
        rider_id=rider_id,
        cod=p.get("payment_method") == "cod",
        customer_total=int(s["customer_total"]),
        seller_net=int(s["seller_net"]),
        commission=int(s["commission"]),
        rider_earning=int(s["rider_earning"]),
        delivery_fee_charged=int(s["delivery_fee"]),
        small_order_fee=int(s["small_order_fee"]),
        platform_discount=int(s["platform_discount"]),
    )
    await post_transaction(
        session,
        rules.delivery_completed(posting),
        kind="delivery",
        order_id=order_id,
        description=f"Order {p.get('order_status', '').lower()}",
    )


async def on_refund_recorded(session: AsyncSession, event: DomainEvent) -> None:
    p = event.payload
    await post_transaction(
        session,
        rules.refund_recorded(int(p["amount"]), bool(p.get("prepaid"))),
        kind="refund",
        order_id=uuid.UUID(p["order_id"]) if p.get("order_id") else None,
        description="Refund recorded",
    )


async def on_refund_succeeded(session: AsyncSession, event: DomainEvent) -> None:
    p = event.payload
    await post_transaction(
        session,
        rules.refund_paid(int(p["amount"]), bool(p.get("prepaid"))),
        kind="refund_paid",
        order_id=uuid.UUID(p["order_id"]) if p.get("order_id") else None,
        description="Refund paid",
    )


async def owners(session: AsyncSession, owner_type: str) -> list[uuid.UUID]:
    rows = await session.scalars(
        select(LedgerAccount.owner_id).where(LedgerAccount.owner_type == owner_type).distinct()
    )
    return [r for r in rows.all() if r is not None]
