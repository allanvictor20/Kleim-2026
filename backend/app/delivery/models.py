import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, created_at_col, updated_at_col, uuid_pk
from app.delivery.states import DELIVERY_STATES

_STATES = ", ".join(f"'{s}'" for s in sorted(DELIVERY_STATES))
POINT = Geography(geometry_type="POINT", srid=4326, spatial_index=False)


class RiderProfile(Base):
    __tablename__ = "rider_profiles"
    __table_args__ = (
        CheckConstraint("availability_status IN ('offline', 'online')", name="availability_status"),
        Index(
            "ix_rider_profiles_current_location",
            "current_location",
            postgresql_using="gist",
            postgresql_where=text("availability_status = 'online'"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), primary_key=True)
    availability_status: Mapped[str] = mapped_column(String, nullable=False, default="offline")
    vehicle_type: Mapped[str | None] = mapped_column(String, default="boda")
    plate_number: Mapped[str | None] = mapped_column(String)
    id_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    current_location: Mapped[Any] = mapped_column(POINT, nullable=True)
    last_location_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cash_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    kyc_documents: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    kyc_status: Mapped[str] = mapped_column(
        String, nullable=False, default="not_submitted", server_default="not_submitted"
    )


class Delivery(Base):
    __tablename__ = "deliveries"
    __table_args__ = (
        CheckConstraint(f"status IN ({_STATES})", name="status"),
        Index("ix_deliveries_rider_id_status", "rider_id", "status"),
        Index("ix_deliveries_status", "status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id"), unique=True, nullable=False
    )
    rider_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String, nullable=False)
    pickup_location: Mapped[Any] = mapped_column(POINT, nullable=False)
    dropoff_location: Mapped[Any] = mapped_column(POINT, nullable=False)
    distance_km: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    fee: Mapped[int] = mapped_column(Integer, nullable=False)
    rider_earning: Mapped[int] = mapped_column(Integer, nullable=False)
    cod_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    cash_collected: Mapped[int | None] = mapped_column(Integer)
    pickup_code_hash: Mapped[str | None] = mapped_column(String)
    dropoff_code_hash: Mapped[str | None] = mapped_column(String)
    return_code_hash: Mapped[str | None] = mapped_column(String)
    failure_reason: Mapped[str | None] = mapped_column(String)
    arrived_dropoff_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    picked_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class DeliveryStatusHistory(Base):
    __tablename__ = "delivery_status_history"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    delivery_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deliveries.id"), index=True
    )
    from_status: Mapped[str | None] = mapped_column(String)
    to_status: Mapped[str] = mapped_column(String, nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    reason: Mapped[str | None] = mapped_column(String)
    location: Mapped[Any] = mapped_column(POINT, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DeliveryOffer(Base):
    __tablename__ = "delivery_offers"
    __table_args__ = (
        CheckConstraint(
            "response IS NULL OR response IN ('accepted', 'declined', 'expired', 'withdrawn')",
            name="response",
        ),
        Index("ix_delivery_offers_open", "expires_at", postgresql_where=text("response IS NULL")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    delivery_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deliveries.id"), index=True
    )
    rider_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), index=True)
    offered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    response: Mapped[str | None] = mapped_column(String)
