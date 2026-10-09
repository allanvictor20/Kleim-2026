"""m4 cart and pricing: carts, cart_items, delivery_zones, coupons, coupon_redemptions

Revision ID: 0005_m4_cart_pricing
Revises: 0004_m3_search
Create Date: 2026-10-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision: str = "0005_m4_cart_pricing"
down_revision: str | None = "0004_m3_search"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = pg.UUID(as_uuid=True)
GEN = sa.text("gen_random_uuid()")


def upgrade() -> None:
    op.create_table(
        "carts",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("customer_id", UUID, nullable=False),
        sa.Column("store_id", UUID, nullable=False),
        sa.Column("status", sa.String(), server_default="active", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_carts"),
        sa.ForeignKeyConstraint(["customer_id"], ["users.id"], name="fk_carts_customer_id_users"),
        sa.ForeignKeyConstraint(["store_id"], ["stores.id"], name="fk_carts_store_id_stores"),
        sa.CheckConstraint("status IN ('active', 'ordered', 'abandoned')", name="ck_carts_status"),
    )
    op.create_index(
        "uq_carts_customer_id_active", "carts", ["customer_id"], unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "cart_items",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("cart_id", UUID, nullable=False),
        sa.Column("variant_id", UUID, nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_snapshot", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_cart_items"),
        sa.ForeignKeyConstraint(["cart_id"], ["carts.id"], name="fk_cart_items_cart_id_carts", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["variant_id"], ["product_variants.id"], name="fk_cart_items_variant_id_product_variants"),
        sa.CheckConstraint("quantity > 0", name="ck_cart_items_quantity"),
    )
    op.create_index("ix_cart_items_cart_id", "cart_items", ["cart_id"])
    op.create_table(
        "delivery_zones",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("area", Geography(geometry_type="POLYGON", srid=4326, spatial_index=False), nullable=False),
        sa.Column("surcharge", sa.Integer(), server_default="0", nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_delivery_zones"),
    )
    op.create_index("ix_delivery_zones_area", "delivery_zones", ["area"], postgresql_using="gist")
    op.create_table(
        "coupons",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.Column("min_subtotal", sa.Integer()),
        sa.Column("funded_by", sa.String(), nullable=False),
        sa.Column("max_uses", sa.Integer()),
        sa.Column("per_user_limit", sa.Integer()),
        sa.Column("starts_at", sa.DateTime(timezone=True)),
        sa.Column("ends_at", sa.DateTime(timezone=True)),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_coupons"),
        sa.UniqueConstraint("code", name="uq_coupons_code"),
        sa.CheckConstraint("type IN ('percent', 'fixed')", name="ck_coupons_type"),
        sa.CheckConstraint("funded_by IN ('platform', 'seller')", name="ck_coupons_funded_by"),
        sa.CheckConstraint("value > 0", name="ck_coupons_value"),
    )
    op.create_table(
        "coupon_redemptions",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("coupon_id", UUID, nullable=False),
        sa.Column("order_id", UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_coupon_redemptions"),
        sa.ForeignKeyConstraint(["coupon_id"], ["coupons.id"], name="fk_coupon_redemptions_coupon_id_coupons"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_coupon_redemptions_user_id_users"),
    )
    op.create_index("ix_coupon_redemptions_coupon_id", "coupon_redemptions", ["coupon_id"])
    op.create_index("ix_coupon_redemptions_user_id", "coupon_redemptions", ["user_id"])


def downgrade() -> None:
    op.drop_table("coupon_redemptions")
    op.drop_table("coupons")
    op.drop_table("delivery_zones")
    op.drop_table("cart_items")
    op.drop_table("carts")
