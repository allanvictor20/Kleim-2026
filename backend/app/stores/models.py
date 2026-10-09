import uuid
from datetime import datetime
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, created_at_col, updated_at_col, uuid_pk

STORE_STATUSES = ("pending", "active", "suspended")


class Store(Base):
    __tablename__ = "stores"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'active', 'suspended')", name="status"),
        CheckConstraint("reliability_score BETWEEN 0 AND 100", name="reliability_score"),
        Index("ix_stores_location", "location", postgresql_using="gist"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(String)
    location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False), nullable=False
    )
    address_text: Mapped[str | None] = mapped_column(String)
    status: Mapped[str] = mapped_column(
        String, nullable=False, default="pending", server_default="pending", index=True
    )
    opening_hours: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    prep_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15, server_default="15")
    service_radius_km: Mapped[int] = mapped_column(Integer, nullable=False)
    reliability_score: Mapped[int] = mapped_column(Integer, default=100, server_default="100")
    payout_method: Mapped[str | None] = mapped_column(String)
    payout_account: Mapped[str | None] = mapped_column(String)
    kyc_documents: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    kyc_status: Mapped[str] = mapped_column(
        String, nullable=False, default="not_submitted", server_default="not_submitted"
    )
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()
