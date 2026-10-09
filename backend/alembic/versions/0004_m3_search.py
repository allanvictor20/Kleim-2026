"""m3 search: favorites, interaction_events, search vector trigger and indexes

Revision ID: 0004_m3_search
Revises: 0003_m2_catalog
Create Date: 2026-10-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision: str = "0004_m3_search"
down_revision: str | None = "0003_m2_catalog"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = pg.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "favorites",
        sa.Column("customer_id", UUID, nullable=False),
        sa.Column("target_type", sa.String(), nullable=False),
        sa.Column("target_id", UUID, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("customer_id", "target_type", "target_id", name="pk_favorites"),
        sa.ForeignKeyConstraint(["customer_id"], ["users.id"], name="fk_favorites_customer_id_users", ondelete="CASCADE"),
        sa.CheckConstraint("target_type IN ('product', 'store')", name="ck_favorites_target_type"),
    )
    op.create_table(
        "interaction_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("user_id", UUID, nullable=True),
        sa.Column("session_id", sa.String()),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("target_type", sa.String()),
        sa.Column("target_id", UUID),
        sa.Column("metadata", pg.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_interaction_events"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_interaction_events_user_id_users"),
    )
    op.create_index("ix_interaction_events_created_at", "interaction_events", ["created_at"], postgresql_using="brin")
    op.create_index("ix_interaction_events_target", "interaction_events", ["target_type", "target_id"])

    op.execute(
        """
        CREATE OR REPLACE FUNCTION products_search_vector_update() RETURNS trigger AS $$
        BEGIN
          NEW.search_vector :=
            setweight(to_tsvector('simple', coalesce(NEW.name, '')), 'A') ||
            setweight(to_tsvector('simple', array_to_string(
              coalesce(NEW.occasion_tags, '{}') || coalesce(NEW.style_tags, '{}'), ' ')), 'B') ||
            setweight(to_tsvector('simple', coalesce(
              (SELECT name FROM stores WHERE id = NEW.store_id), '')), 'B') ||
            setweight(to_tsvector('simple', coalesce(NEW.description, '')), 'C');
          RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        "CREATE TRIGGER products_search_vector BEFORE INSERT OR UPDATE OF name, description, occasion_tags, "
        "style_tags, store_id ON products FOR EACH ROW EXECUTE FUNCTION products_search_vector_update()"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION stores_name_refresh_products() RETURNS trigger AS $$
        BEGIN
          UPDATE products SET name = name WHERE store_id = NEW.id;
          RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        "CREATE TRIGGER stores_name_refresh_products AFTER UPDATE OF name ON stores "
        "FOR EACH ROW WHEN (OLD.name IS DISTINCT FROM NEW.name) EXECUTE FUNCTION stores_name_refresh_products()"
    )
    op.execute("UPDATE products SET name = name")
    op.create_index("ix_products_search_vector", "products", ["search_vector"], postgresql_using="gin")
    op.create_index(
        "ix_products_name_trgm", "products", ["name"], postgresql_using="gin", postgresql_ops={"name": "gin_trgm_ops"}
    )
    op.create_index(
        "ix_stores_name_trgm", "stores", ["name"], postgresql_using="gin", postgresql_ops={"name": "gin_trgm_ops"}
    )


def downgrade() -> None:
    op.drop_index("ix_stores_name_trgm", table_name="stores")
    op.drop_index("ix_products_name_trgm", table_name="products")
    op.drop_index("ix_products_search_vector", table_name="products")
    op.execute("DROP TRIGGER IF EXISTS stores_name_refresh_products ON stores")
    op.execute("DROP FUNCTION IF EXISTS stores_name_refresh_products()")
    op.execute("DROP TRIGGER IF EXISTS products_search_vector ON products")
    op.execute("DROP FUNCTION IF EXISTS products_search_vector_update()")
    op.drop_table("interaction_events")
    op.drop_table("favorites")
