"""m2 stores and catalogue: stores, categories, products, product_images, product_variants

Revision ID: 0003_m2_catalog
Revises: 0002_m1_identity
Create Date: 2026-10-08
"""
from collections.abc import Sequence

import sqlalchemy as sa
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision: str = "0003_m2_catalog"
down_revision: str | None = "0002_m1_identity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = pg.UUID(as_uuid=True)
GEN = sa.text("gen_random_uuid()")
NOW = sa.func.now()

# (slug, name, parent slug) — production seed (Database Design §6.3)
CATEGORIES = [
    ("women", "Women", None),
    ("men", "Men", None),
    ("accessories", "Accessories", None),
    ("women-dresses", "Dresses", "women"),
    ("women-tops", "Tops and blouses", "women"),
    ("women-skirts", "Skirts", "women"),
    ("women-trousers", "Trousers and jeans", "women"),
    ("women-traditional", "Gomesi and traditional", "women"),
    ("women-shoes", "Women’s shoes", "women"),
    ("men-shirts", "Shirts", "men"),
    ("men-trousers", "Trousers and jeans", "men"),
    ("men-suits", "Suits and blazers", "men"),
    ("men-traditional", "Kanzu and traditional", "men"),
    ("men-shoes", "Men’s shoes", "men"),
    ("bags", "Bags", "accessories"),
    ("jewellery", "Jewellery", "accessories"),
]


def upgrade() -> None:
    op.create_table(
        "stores",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("owner_user_id", UUID, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String()),
        sa.Column("location", Geography(geometry_type="POINT", srid=4326, spatial_index=False), nullable=False),
        sa.Column("address_text", sa.String()),
        sa.Column("status", sa.String(), server_default="pending", nullable=False),
        sa.Column("opening_hours", pg.JSONB(), nullable=False),
        sa.Column("prep_minutes", sa.Integer(), server_default="15", nullable=False),
        sa.Column("service_radius_km", sa.Integer(), nullable=False),
        sa.Column("reliability_score", sa.Integer(), server_default="100"),
        sa.Column("payout_method", sa.String()),
        sa.Column("payout_account", sa.String()),
        sa.Column("kyc_documents", pg.JSONB()),
        sa.Column("kyc_status", sa.String(), server_default="not_submitted", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_stores"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], name="fk_stores_owner_user_id_users"),
        sa.CheckConstraint("status IN ('pending', 'active', 'suspended')", name="ck_stores_status"),
        sa.CheckConstraint("reliability_score BETWEEN 0 AND 100", name="ck_stores_reliability_score"),
    )
    op.create_index("ix_stores_owner_user_id", "stores", ["owner_user_id"])
    op.create_index("ix_stores_status", "stores", ["status"])
    op.create_index("ix_stores_location", "stores", ["location"], postgresql_using="gist")

    op.create_table(
        "categories",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("parent_id", UUID, nullable=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_categories"),
        sa.UniqueConstraint("slug", name="uq_categories_slug"),
        sa.ForeignKeyConstraint(["parent_id"], ["categories.id"], name="fk_categories_parent_id_categories"),
    )

    op.create_table(
        "products",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("store_id", UUID, nullable=False),
        sa.Column("category_id", UUID, nullable=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String()),
        sa.Column("base_price", sa.Integer(), nullable=False),
        sa.Column("style_tags", pg.ARRAY(sa.String()), server_default="{}", nullable=False),
        sa.Column("occasion_tags", pg.ARRAY(sa.String()), server_default="{}", nullable=False),
        sa.Column("attributes", pg.JSONB()),
        sa.Column("status", sa.String(), server_default="draft", nullable=False),
        sa.Column("stock_confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("search_vector", pg.TSVECTOR()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_products"),
        sa.ForeignKeyConstraint(["store_id"], ["stores.id"], name="fk_products_store_id_stores"),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], name="fk_products_category_id_categories"),
        sa.CheckConstraint("base_price > 0", name="ck_products_base_price"),
        sa.CheckConstraint("status IN ('draft', 'active', 'hidden', 'removed')", name="ck_products_status"),
    )
    op.create_index("ix_products_store_id_status", "products", ["store_id", "status"])
    op.create_index("ix_products_occasion_tags", "products", ["occasion_tags"], postgresql_using="gin")
    op.create_index("ix_products_style_tags", "products", ["style_tags"], postgresql_using="gin")

    op.create_table(
        "product_images",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("product_id", UUID, nullable=False),
        sa.Column("url", sa.String(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("alt_text", sa.String()),
        sa.PrimaryKeyConstraint("id", name="pk_product_images"),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name="fk_product_images_product_id_products", ondelete="CASCADE"
        ),
    )
    op.create_index("ix_product_images_product_id", "product_images", ["product_id"])

    op.create_table(
        "product_variants",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("product_id", UUID, nullable=False),
        sa.Column("sku", sa.String()),
        sa.Column("size", sa.String(), nullable=False),
        sa.Column("colour", sa.String(), nullable=False),
        sa.Column("price_override", sa.Integer()),
        sa.Column("stock_quantity", sa.Integer(), nullable=False),
        sa.Column("reserved_quantity", sa.Integer(), server_default="0", nullable=False),
        sa.Column("active", sa.Boolean(), server_default="true", nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_product_variants"),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name="fk_product_variants_product_id_products", ondelete="CASCADE"
        ),
        sa.UniqueConstraint("product_id", "size", "colour", name="uq_product_variants_product_id_size_colour"),
        sa.CheckConstraint("stock_quantity >= 0", name="ck_product_variants_stock_quantity"),
        sa.CheckConstraint(
            "reserved_quantity BETWEEN 0 AND stock_quantity", name="ck_product_variants_reserved_quantity"
        ),
        sa.CheckConstraint(
            "price_override IS NULL OR price_override > 0", name="ck_product_variants_price_override"
        ),
    )
    op.create_index("ix_product_variants_product_id", "product_variants", ["product_id"])

    for slug, name, parent in CATEGORIES:
        parent_sql = f"(SELECT id FROM categories WHERE slug = '{parent}')" if parent else "NULL"
        safe_name = name.replace("'", "''")
        op.execute(f"INSERT INTO categories (slug, name, parent_id) VALUES ('{slug}', '{safe_name}', {parent_sql})")


def downgrade() -> None:
    op.drop_table("product_variants")
    op.drop_table("product_images")
    op.drop_table("products")
    op.drop_table("categories")
    op.drop_table("stores")
