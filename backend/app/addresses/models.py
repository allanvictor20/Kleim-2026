import uuid
from datetime import datetime
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, created_at_col, updated_at_col, uuid_pk


class Address(Base):
    """Pin-first address with landmark and a required contact phone (ADDR-01, SDD §14)."""

    __tablename__ = "addresses"
    __table_args__ = (Index("ix_addresses_location", "location", postgresql_using="gist"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String, nullable=False)
    location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False), nullable=False
    )
    area: Mapped[str] = mapped_column(String, nullable=False)
    landmark: Mapped[str | None] = mapped_column(String)
    notes: Mapped[str | None] = mapped_column(String)
    contact_phone: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()
