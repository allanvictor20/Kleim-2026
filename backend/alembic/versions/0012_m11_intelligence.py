"""m11 fashion intelligence: ranking position on interaction_events; reliability and freshness backfill

Revision ID: 0012_m11_intelligence
Revises: 0011_m10_support
Create Date: 2026-10-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_m11_intelligence"
down_revision: str | None = "0011_m10_support"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Ranking position shown to the user (SDD §16.4: needed for later learning-to-rank).
    op.add_column("interaction_events", sa.Column("position", sa.Integer()))
    op.execute(
        "UPDATE interaction_events SET position = CAST(metadata->>'position' AS integer) "
        "WHERE metadata ? 'position' AND jsonb_typeof(metadata->'position') = 'number'"
    )
    # Popularity job reads recent events by type.
    op.create_index(
        "ix_interaction_events_event_type_created_at", "interaction_events", ["event_type", "created_at"]
    )
    # Database Design §6.2 step 12: populate reliability_score and stock_confirmed_at.
    op.execute("UPDATE stores SET reliability_score = 100 WHERE reliability_score IS NULL")
    op.execute("UPDATE products SET stock_confirmed_at = created_at WHERE stock_confirmed_at IS NULL")


def downgrade() -> None:
    op.drop_index("ix_interaction_events_event_type_created_at", table_name="interaction_events")
    op.drop_column("interaction_events", "position")
