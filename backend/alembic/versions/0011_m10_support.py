"""m10 administration and support: support_tickets, reviews

Revision ID: 0011_m10_support
Revises: 0010_m9_ledger_payouts
Create Date: 2026-10-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision: str = "0011_m10_support"
down_revision: str | None = "0010_m9_ledger_payouts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = pg.UUID(as_uuid=True)
GEN = sa.text("gen_random_uuid()")
NOW = sa.func.now()

TICKET_TYPES = "'wrong_item', 'damaged', 'not_received', 'late', 'rider_issue', 'payment', 'other'"


def upgrade() -> None:
    op.create_table(
        "support_tickets",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("order_id", UUID),
        sa.Column("opened_by", UUID, nullable=False),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("description", sa.String()),
        sa.Column("status", sa.String(), nullable=False, server_default="open"),
        sa.Column("assigned_to", UUID),
        sa.Column("resolution", sa.String()),
        sa.Column("refund_id", UUID),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_support_tickets"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_support_tickets_order_id_orders"),
        sa.ForeignKeyConstraint(["opened_by"], ["users.id"], name="fk_support_tickets_opened_by_users"),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.id"], name="fk_support_tickets_assigned_to_users"),
        sa.ForeignKeyConstraint(["refund_id"], ["refunds.id"], name="fk_support_tickets_refund_id_refunds"),
        sa.CheckConstraint(f"type IN ({TICKET_TYPES})", name="ck_support_tickets_type"),
        sa.CheckConstraint(
            "status IN ('open', 'in_progress', 'resolved', 'closed')", name="ck_support_tickets_status"
        ),
    )
    op.create_index("ix_support_tickets_order_id", "support_tickets", ["order_id"])
    op.create_index("ix_support_tickets_opened_by", "support_tickets", ["opened_by"])
    op.create_index("ix_support_tickets_status", "support_tickets", ["status"])

    op.create_table(
        "reviews",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("customer_id", UUID, nullable=False),
        sa.Column("order_id", UUID, nullable=False),
        sa.Column("product_id", UUID),
        sa.Column("store_id", UUID, nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("comment", sa.String()),
        sa.Column("status", sa.String(), nullable=False, server_default="visible"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_reviews"),
        sa.ForeignKeyConstraint(["customer_id"], ["users.id"], name="fk_reviews_customer_id_users"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_reviews_order_id_orders"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_reviews_product_id_products"),
        sa.ForeignKeyConstraint(["store_id"], ["stores.id"], name="fk_reviews_store_id_stores"),
        sa.UniqueConstraint("order_id", "product_id", name="uq_reviews_order_id_product_id"),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_reviews_rating"),
        sa.CheckConstraint("status IN ('visible', 'hidden')", name="ck_reviews_status"),
    )
    op.create_index("ix_reviews_customer_id", "reviews", ["customer_id"])
    op.create_index("ix_reviews_store_id", "reviews", ["store_id"])


def downgrade() -> None:
    op.drop_table("reviews")
    op.drop_table("support_tickets")
