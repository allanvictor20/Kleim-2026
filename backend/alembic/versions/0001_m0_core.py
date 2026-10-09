"""m0 core: extensions, append-only trigger, audit_logs, fee_configs with seed values

Revision ID: 0001_m0_core
Revises:
Create Date: 2026-10-08
"""
import json
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision: str = "0001_m0_core"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Snapshot of the Implementation Plan Appendix C defaults at the time of this migration.
SEED_CONFIG = {
    "delivery.base_fee": 2500,
    "delivery.per_km": 1000,
    "delivery.min_fee": 3000,
    "delivery.max_fee": 15000,
    "delivery.rounding": 500,
    "delivery.road_factor_pct": 130,
    "small_order.threshold": 20000,
    "small_order.fee": 1000,
    "return_trip.fee": 0,
    "commission.default_bps": 1200,
    "commission.category_bps": {},
    "rider.delivery_share_bps": 8000,
    "rider.cash_limit": 200000,
    "rider.offer_radius_km": 8,
    "rider.location_fresh_minutes": 10,
    "cod.overdue_days": 2,
    "timers.seller_response_minutes": 10,
    "timers.seller_reminder_minutes": 3,
    "timers.payment_window_minutes": 10,
    "payments.max_prompts": 3,
    "payments.mobile_money_enabled": True,
    "timers.rider_offer_seconds": 45,
    "dispatch.max_riders": 5,
    "dispatch.max_minutes": 10,
    "timers.try_on_minutes": 10,
    "timers.unreachable_minutes": 10,
    "payout.hold_hours": 48,
    "payout.minimum": 10000,
    "ranking.weights": {
        "style": 0.25, "occasion": 0.20, "size": 0.15, "colour": 0.08, "distance": 0.10,
        "popularity": 0.07, "price": 0.05, "reliability": 0.07, "freshness": 0.03,
    },
    "deliver_today.cutoff": "20:00",
    "deliver_today.speed_kmh": 20,
    "deliver_today.peak_speed_kmh": 12,
    "deliver_today.peak_hours": [["07:00", "09:30"], ["17:00", "19:30"]],
    "deliver_today.pickup_buffer_minutes": 15,
    "stock.freshness_hours": 48,
}


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION kleim_forbid_change() RETURNS trigger AS $$
        BEGIN
          RAISE EXCEPTION 'table % is append-only', TG_TABLE_NAME;
        END;
        $$ LANGUAGE plpgsql
        """
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("actor_user_id", pg.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("target_type", sa.String(), nullable=False),
        sa.Column("target_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("before", pg.JSONB()),
        sa.Column("after", pg.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
    )
    op.create_index("ix_audit_logs_actor_user_id", "audit_logs", ["actor_user_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_target", "audit_logs", ["target_type", "target_id"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])
    op.execute(
        "CREATE TRIGGER audit_logs_append_only BEFORE UPDATE OR DELETE ON audit_logs "
        "FOR EACH ROW EXECUTE FUNCTION kleim_forbid_change()"
    )

    op.create_table(
        "fee_configs",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("value", pg.JSONB(), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", pg.UUID(as_uuid=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_fee_configs"),
    )
    op.create_index("ix_fee_configs_key_effective_from", "fee_configs", ["key", "effective_from"])
    values = ",\n".join(
        f"('{key}', '{json.dumps(value)}'::jsonb, '2000-01-01T00:00:00Z')" for key, value in SEED_CONFIG.items()
    )
    op.execute(f"INSERT INTO fee_configs (key, value, effective_from) VALUES\n{values}")


def downgrade() -> None:
    op.drop_table("fee_configs")
    op.execute("DROP TRIGGER IF EXISTS audit_logs_append_only ON audit_logs")
    op.drop_table("audit_logs")
    op.execute("DROP FUNCTION IF EXISTS kleim_forbid_change()")
