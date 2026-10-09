"""m7 delivery: rider_profiles, deliveries, delivery_status_history, delivery_offers

Revision ID: 0008_m7_delivery
Revises: 0007_m6_payments
Create Date: 2026-10-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision: str = "0008_m7_delivery"
down_revision: str | None = "0007_m6_payments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = pg.UUID(as_uuid=True)
GEN = sa.text("gen_random_uuid()")
NOW = sa.func.now()
STATES = (
    "'UNASSIGNED', 'OFFERED', 'ACCEPTED', 'AT_PICKUP', 'PICKED_UP', 'EN_ROUTE', 'AT_DROPOFF', 'DELIVERED', "
    "'PARTIALLY_DELIVERED', 'RETURNING', 'RETURNED_TO_SELLER', 'FAILED', 'CANCELLED'"
)


def point() -> Geography:
    return Geography(geometry_type="POINT", srid=4326, spatial_index=False)


def upgrade() -> None:
    op.create_table(
        "rider_profiles",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("availability_status", sa.String(), nullable=False),
        sa.Column("vehicle_type", sa.String()),
        sa.Column("plate_number", sa.String()),
        sa.Column("id_verified", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("current_location", point()),
        sa.Column("last_location_at", sa.DateTime(timezone=True)),
        sa.Column("cash_limit", sa.Integer(), nullable=False),
        sa.Column("kyc_documents", pg.JSONB()),
        sa.Column("kyc_status", sa.String(), server_default="not_submitted", nullable=False),
        sa.PrimaryKeyConstraint("user_id", name="pk_rider_profiles"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_rider_profiles_user_id_users"),
        sa.CheckConstraint("availability_status IN ('offline', 'online')", name="ck_rider_profiles_availability_status"),
    )
    op.create_index(
        "ix_rider_profiles_current_location", "rider_profiles", ["current_location"], postgresql_using="gist",
        postgresql_where=sa.text("availability_status = 'online'"),
    )
    op.create_table(
        "deliveries",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("order_id", UUID, nullable=False),
        sa.Column("rider_id", UUID),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("pickup_location", point(), nullable=False),
        sa.Column("dropoff_location", point(), nullable=False),
        sa.Column("distance_km", sa.Numeric(5, 2)),
        sa.Column("fee", sa.Integer(), nullable=False),
        sa.Column("rider_earning", sa.Integer(), nullable=False),
        sa.Column("cod_amount", sa.Integer(), server_default="0", nullable=False),
        sa.Column("cash_collected", sa.Integer()),
        sa.Column("pickup_code_hash", sa.String()),
        sa.Column("dropoff_code_hash", sa.String()),
        sa.Column("return_code_hash", sa.String()),
        sa.Column("failure_reason", sa.String()),
        sa.Column("arrived_dropoff_at", sa.DateTime(timezone=True)),
        sa.Column("assigned_at", sa.DateTime(timezone=True)),
        sa.Column("picked_up_at", sa.DateTime(timezone=True)),
        sa.Column("delivered_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_deliveries"),
        sa.UniqueConstraint("order_id", name="uq_deliveries_order_id"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_deliveries_order_id_orders"),
        sa.ForeignKeyConstraint(["rider_id"], ["users.id"], name="fk_deliveries_rider_id_users"),
        sa.CheckConstraint(f"status IN ({STATES})", name="ck_deliveries_status"),
    )
    op.create_index("ix_deliveries_rider_id_status", "deliveries", ["rider_id", "status"])
    op.create_index("ix_deliveries_status", "deliveries", ["status"])
    op.create_table(
        "delivery_status_history",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("delivery_id", UUID),
        sa.Column("from_status", sa.String()),
        sa.Column("to_status", sa.String(), nullable=False),
        sa.Column("actor_user_id", UUID),
        sa.Column("reason", sa.String()),
        sa.Column("location", point()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_delivery_status_history"),
        sa.ForeignKeyConstraint(["delivery_id"], ["deliveries.id"], name="fk_delivery_status_history_delivery_id_deliveries"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], name="fk_delivery_status_history_actor_user_id_users"),
    )
    op.create_index("ix_delivery_status_history_delivery_id", "delivery_status_history", ["delivery_id"])
    op.create_table(
        "delivery_offers",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("delivery_id", UUID),
        sa.Column("rider_id", UUID),
        sa.Column("offered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("response", sa.String()),
        sa.PrimaryKeyConstraint("id", name="pk_delivery_offers"),
        sa.ForeignKeyConstraint(["delivery_id"], ["deliveries.id"], name="fk_delivery_offers_delivery_id_deliveries"),
        sa.ForeignKeyConstraint(["rider_id"], ["users.id"], name="fk_delivery_offers_rider_id_users"),
        sa.CheckConstraint(
            "response IS NULL OR response IN ('accepted', 'declined', 'expired', 'withdrawn')",
            name="ck_delivery_offers_response",
        ),
    )
    op.create_index("ix_delivery_offers_delivery_id", "delivery_offers", ["delivery_id"])
    op.create_index("ix_delivery_offers_rider_id", "delivery_offers", ["rider_id"])
    op.create_index("ix_delivery_offers_open", "delivery_offers", ["expires_at"],
                    postgresql_where=sa.text("response IS NULL"))


def downgrade() -> None:
    op.drop_table("delivery_offers")
    op.drop_table("delivery_status_history")
    op.drop_table("deliveries")
    op.drop_table("rider_profiles")
