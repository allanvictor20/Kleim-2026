"""m8 tracking and notifications: rider_locations, notifications, push_tokens, notification_settings

Revision ID: 0009_m8_tracking_notifications
Revises: 0008_m7_delivery
Create Date: 2026-10-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision: str = "0009_m8_tracking_notifications"
down_revision: str | None = "0008_m7_delivery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = pg.UUID(as_uuid=True)
GEN = sa.text("gen_random_uuid()")
NOW = sa.func.now()


def upgrade() -> None:
    op.create_table(
        "rider_locations",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("rider_id", UUID, nullable=False),
        sa.Column("location", Geography(geometry_type="POINT", srid=4326, spatial_index=False), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_rider_locations"),
        sa.ForeignKeyConstraint(["rider_id"], ["users.id"], name="fk_rider_locations_rider_id_users"),
    )
    op.create_index("ix_rider_locations_recorded_at", "rider_locations", ["recorded_at"], postgresql_using="brin")
    op.create_index("ix_rider_locations_rider_id_recorded_at", "rider_locations", ["rider_id", "recorded_at"])
    op.create_table(
        "notifications",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("channel", sa.String(), nullable=False),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("title", sa.String()),
        sa.Column("body", sa.String(), nullable=False),
        sa.Column("data", pg.JSONB()),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_notifications"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_notifications_user_id_users"),
        sa.CheckConstraint("channel IN ('in_app', 'sms', 'push')", name="ck_notifications_channel"),
        sa.CheckConstraint("status IN ('queued', 'sent', 'failed', 'skipped')", name="ck_notifications_status"),
    )
    op.create_index("ix_notifications_unread", "notifications", ["user_id", sa.text("created_at DESC")],
                    postgresql_where=sa.text("read_at IS NULL"))
    op.create_index("ix_notifications_user_id_created_at", "notifications", ["user_id", sa.text("created_at DESC")])
    op.create_table(
        "push_tokens",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("user_id", UUID),
        sa.Column("token", sa.String(), nullable=False),
        sa.Column("platform", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_push_tokens"),
        sa.UniqueConstraint("token", name="uq_push_tokens_token"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_push_tokens_user_id_users"),
    )
    op.create_index("ix_push_tokens_user_id", "push_tokens", ["user_id"])
    op.create_table(
        "notification_settings",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("mute_push", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", name="pk_notification_settings"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_notification_settings_user_id_users"),
    )


def downgrade() -> None:
    op.drop_table("notification_settings")
    op.drop_table("push_tokens")
    op.drop_table("notifications")
    op.drop_table("rider_locations")
