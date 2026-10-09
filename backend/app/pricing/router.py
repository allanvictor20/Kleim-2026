from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.schemas import StoreRef
from app.core.db import get_session
from app.identity.deps import require_customer
from app.identity.service import CurrentUser
from app.pricing import service
from app.pricing.schemas import QuoteLineOut, QuoteOut, QuoteRequest

router = APIRouter(tags=["Cart"])


@router.post(
    "/checkout/quote",
    response_model=QuoteOut,
    summary="Revalidate stock and compute totals, fee and arrives-by",
)
async def checkout_quote(
    body: QuoteRequest,
    user: CurrentUser = Depends(require_customer),
    session: AsyncSession = Depends(get_session),
) -> QuoteOut:
    q = await service.quote(session, user.id, body.address_id, body.coupon_code)
    return QuoteOut(
        store=StoreRef(id=q.store.id, name=q.store.name),
        items=[
            QuoteLineOut(
                variant_id=line.variant_id,
                product_id=line.product_id,
                product_name=line.product_name,
                image_url=line.image_url,
                size=line.size,
                colour=line.colour,
                quantity=line.quantity,
                unit_price=line.unit_price,
                price_changed=line.unit_price != line.snapshot_price,
            )
            for line in q.lines
        ],
        subtotal=q.subtotal,
        delivery_fee=q.delivery_fee,
        small_order_fee=q.small_order_fee,
        discount=q.discount,
        total=q.total,
        distance_km=round(q.distance_m / 1000, 1),
        zone=q.zone_name,
        arrives_by=q.arrives_by,
        arrives_today=q.arrives_today,
        warnings=q.warnings,
    )
