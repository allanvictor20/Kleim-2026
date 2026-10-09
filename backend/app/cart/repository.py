import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cart.models import Cart


async def active_cart(session: AsyncSession, customer_id: uuid.UUID, *, lock: bool = False) -> Cart | None:
    stmt = select(Cart).where(Cart.customer_id == customer_id, Cart.status == "active")
    if lock:
        stmt = stmt.with_for_update()
    return await session.scalar(stmt)


async def add(session: AsyncSession, cart: Cart) -> Cart:
    session.add(cart)
    await session.flush()
    return cart
