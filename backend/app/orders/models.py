import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, created_at_col, updated_at_col, uuid_pk
from app.orders.states import ORDER_STATES

_STATES = ", ".join(f"'{s}'" for s in sorted(ORDER_STATES))


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(f"status IN ({_STATES})", name="status"),
        CheckConstraint("subtotal >= 0 AND delivery_fee >= 0 AND total >= 0", name="amounts"),
        CheckConstraint("payment_method IN ('cod', 'mtn', 'airtel')", name="payment_method"),
        Index("ix_orders_customer_id_created_at", "customer_id", text("created_at DESC")),
        Index("ix_orders_store_id_status", "store_id", "status"),
        Index(
            "ix_orders_seller_deadline_at",
            "seller_deadline_at",
            postgresql_where=text("status = 'PENDING_SELLER'"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id"), nullable=False)
    address_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, index=True)
    subtotal: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_fee: Mapped[int] = mapped_column(Integer, nullable=False)
    small_order_fee: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    discount_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    discount_funded_by: Mapped[str | None] = mapped_column(String)
    commission_amount: Mapped[int | None] = mapped_column(Integer)
    total: Mapped[int] = mapped_column(Integer, nullable=False)
    payment_method: Mapped[str] = mapped_column(String, nullable=False)
    payment_status: Mapped[str] = mapped_column(String, nullable=False)
    try_at_door: Mapped[bool] = mapped_column(Boolean, nullable=False)
    seller_deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    seller_reminded: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    idempotency_key: Mapped[str | None] = mapped_column(String, unique=True)
    promised_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    distance_m: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()

    items: Mapped[list["OrderItem"]] = relationship(lazy="selectin", cascade="all, delete-orphan")
    history: Mapped[list["OrderStatusHistory"]] = relationship(
        lazy="selectin", order_by="OrderStatusHistory.id", cascade="all, delete-orphan"
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("outcome IS NULL OR outcome IN ('kept', 'returned')", name="outcome"),
        CheckConstraint("returned_quantity BETWEEN 0 AND quantity", name="returned_quantity"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    variant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("product_variants.id")
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    category_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    product_name_snapshot: Mapped[str] = mapped_column(String, nullable=False)
    size_snapshot: Mapped[str] = mapped_column(String, nullable=False)
    colour_snapshot: Mapped[str] = mapped_column(String, nullable=False)
    image_url_snapshot: Mapped[str | None] = mapped_column(String)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[int] = mapped_column(Integer, nullable=False)
    outcome: Mapped[str | None] = mapped_column(String)
    returned_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    return_reason: Mapped[str | None] = mapped_column(String)


class OrderStatusHistory(Base):
    __tablename__ = "order_status_history"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status: Mapped[str | None] = mapped_column(String)
    to_status: Mapped[str] = mapped_column(String, nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    reason: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
