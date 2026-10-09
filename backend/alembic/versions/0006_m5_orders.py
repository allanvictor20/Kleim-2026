"""m5 orders: orders, order_items, order_status_history

Revision ID: 0006_m5_orders
Revises: 0005_m4_cart_pricing
Create Date: 2026-10-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision: str = "0006_m5_orders"
down_revision: str | None = "0005_m4_cart_pricing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = pg.UUID(as_uuid=True)
GEN = sa.text("gen_random_uuid()")
NOW = sa.func.now()
STATES = (
    "'PENDING_SELLER', 'ACCEPTED', 'AWAITING_PAYMENT', 'CONFIRMED', 'PREPARING', 'READY_FOR_PICKUP', "
    "'IN_TRANSIT', 'DELIVERED', 'PARTIALLY_DELIVERED', 'RETURNED', 'DELIVERY_FAILED', 'REJECTED', 'EXPIRED', "
    "'CANCELLED_BY_CUSTOMER', 'PAYMENT_FAILED', 'CANCELLED'"
)


def upgrade() -> None:
    op.create_table(
        "orders",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("customer_id", UUID, nullable=False),
        sa.Column("store_id", UUID, nullable=False),
        sa.Column("address_snapshot", pg.JSONB(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("subtotal", sa.Integer(), nullable=False),
        sa.Column("delivery_fee", sa.Integer(), nullable=False),
        sa.Column("small_order_fee", sa.Integer(), server_default="0", nullable=False),
        sa.Column("discount_total", sa.Integer(), server_default="0", nullable=False),
        sa.Column("discount_funded_by", sa.String()),
        sa.Column("commission_amount", sa.Integer()),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.Column("payment_method", sa.String(), nullable=False),
        sa.Column("payment_status", sa.String(), nullable=False),
        sa.Column("try_at_door", sa.Boolean(), nullable=False),
        sa.Column("seller_deadline_at", sa.DateTime(timezone=True)),
        sa.Column("seller_reminded", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("idempotency_key", sa.String()),
        sa.Column("promised_by", sa.DateTime(timezone=True)),
        sa.Column("distance_m", sa.Integer()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_orders"),
        sa.UniqueConstraint("code", name="uq_orders_code"),
        sa.UniqueConstraint("idempotency_key", name="uq_orders_idempotency_key"),
        sa.ForeignKeyConstraint(["customer_id"], ["users.id"], name="fk_orders_customer_id_users"),
        sa.ForeignKeyConstraint(["store_id"], ["stores.id"], name="fk_orders_store_id_stores"),
        sa.CheckConstraint(f"status IN ({STATES})", name="ck_orders_status"),
        sa.CheckConstraint("subtotal >= 0 AND delivery_fee >= 0 AND total >= 0", name="ck_orders_amounts"),
        sa.CheckConstraint("payment_method IN ('cod', 'mtn', 'airtel')", name="ck_orders_payment_method"),
    )
    op.create_index("ix_orders_status", "orders", ["status"])
    op.create_index("ix_orders_customer_id_created_at", "orders", ["customer_id", sa.text("created_at DESC")])
    op.create_index("ix_orders_store_id_status", "orders", ["store_id", "status"])
    op.create_index(
        "ix_orders_seller_deadline_at", "orders", ["seller_deadline_at"],
        postgresql_where=sa.text("status = 'PENDING_SELLER'"),
    )
    op.create_table(
        "order_items",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("order_id", UUID, nullable=False),
        sa.Column("variant_id", UUID),
        sa.Column("product_id", UUID),
        sa.Column("category_id", UUID),
        sa.Column("product_name_snapshot", sa.String(), nullable=False),
        sa.Column("size_snapshot", sa.String(), nullable=False),
        sa.Column("colour_snapshot", sa.String(), nullable=False),
        sa.Column("image_url_snapshot", sa.String()),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Integer(), nullable=False),
        sa.Column("outcome", sa.String()),
        sa.Column("returned_quantity", sa.Integer(), server_default="0", nullable=False),
        sa.Column("return_reason", sa.String()),
        sa.PrimaryKeyConstraint("id", name="pk_order_items"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_order_items_order_id_orders", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["variant_id"], ["product_variants.id"], name="fk_order_items_variant_id_product_variants"),
        sa.CheckConstraint("quantity > 0", name="ck_order_items_quantity"),
        sa.CheckConstraint("outcome IS NULL OR outcome IN ('kept', 'returned')", name="ck_order_items_outcome"),
        sa.CheckConstraint("returned_quantity BETWEEN 0 AND quantity", name="ck_order_items_returned_quantity"),
    )
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"])
    op.create_table(
        "order_status_history",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("order_id", UUID, nullable=False),
        sa.Column("from_status", sa.String()),
        sa.Column("to_status", sa.String(), nullable=False),
        sa.Column("actor_user_id", UUID),
        sa.Column("reason", sa.String()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_order_status_history"),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name="fk_order_status_history_order_id_orders", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], name="fk_order_status_history_actor_user_id_users"),
    )
    op.create_index("ix_order_status_history_order_id", "order_status_history", ["order_id"])
    op.create_foreign_key(
        "fk_coupon_redemptions_order_id_orders", "coupon_redemptions", "orders", ["order_id"], ["id"]
    )


def downgrade() -> None:
    op.drop_constraint("fk_coupon_redemptions_order_id_orders", "coupon_redemptions", type_="foreignkey")
    op.drop_table("order_status_history")
    op.drop_table("order_items")
    op.drop_table("orders")
