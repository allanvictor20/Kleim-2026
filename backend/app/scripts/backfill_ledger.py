"""Post ledger entries for orders completed before the ledger existed (Implementation Plan M9).

    python -m app.scripts.backfill_ledger            # dry run: prints what would be posted
    python -m app.scripts.backfill_ledger --apply    # writes the entries

Safe to run twice: orders that already have delivery postings are skipped.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import asdict

from app import models_registry  # noqa: F401
from app.core.db import sessionmaker
from app.core.events import DomainEvent
from app.delivery import service as delivery
from app.ledger import service as ledger
from app.orders import service as orders
from app.payments import service as payments
from app.pricing import service as pricing


async def main(apply: bool) -> int:
    posted = 0
    async with sessionmaker()() as session:
        done = await orders.orders_with_status(session, ["DELIVERED", "PARTIALLY_DELIVERED", "RETURNED"])
        for order in done:
            if await ledger.has_posting(session, order.id, "delivery"):
                continue
            d = await delivery.by_order(session, order.id)
            if order.payment_method != "cod" and await payments.paid_amount(session, order.id):
                await ledger.on_payment_succeeded(
                    session,
                    DomainEvent(
                        "payment.succeeded",
                        {
                            "order_id": str(order.id),
                            "amount": await payments.paid_amount(session, order.id),
                            "order_code": order.code,
                        },
                    ),
                )
            settlement = await pricing.settle_order(
                session,
                lines=[
                    (i.unit_price, i.quantity, i.quantity - i.returned_quantity, i.category_id)
                    for i in order.items
                ],
                delivery_fee=order.delivery_fee,
                small_order_fee=order.small_order_fee,
                discount=order.discount_total,
                discount_funded_by=order.discount_funded_by or "platform",
                ordered_at=order.created_at,
            )
            await ledger.on_delivery_completed(
                session,
                DomainEvent(
                    "delivery.completed",
                    {
                        "order_id": str(order.id),
                        "store_id": str(order.store_id),
                        "rider_id": str(d.rider_id) if d and d.rider_id else None,
                        "payment_method": order.payment_method,
                        "settlement": asdict(settlement),
                        "order_status": order.status,
                    },
                ),
            )
            for refund in await payments.refunds_for_order(session, order.id):
                await ledger.on_refund_recorded(
                    session,
                    DomainEvent(
                        "refund.recorded",
                        {
                            "order_id": str(order.id),
                            "amount": refund.amount,
                            "prepaid": refund.payment_id is not None,
                        },
                    ),
                )
            posted += 1
            print(
                f"{'post' if apply else 'would post'} order {order.code}: "
                f"customer {settlement.customer_total}, seller {settlement.seller_net}, "
                f"commission {settlement.commission}"
            )
        if apply:
            await session.commit()
        else:
            await session.rollback()
    print(f"{posted} orders {'posted' if apply else 'to post (dry run)'}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    raise SystemExit(asyncio.run(main(args.apply)))
