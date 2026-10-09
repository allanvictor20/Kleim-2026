"""m1 identity: users, user_roles, otp_codes, addresses, customer_profiles

Revision ID: 0002_m1_identity
Revises: 0001_m0_core
Create Date: 2026-10-08
"""
from collections.abc import Sequence

import sqlalchemy as sa
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision: str = "0002_m1_identity"
down_revision: str | None = "0001_m0_core"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = pg.UUID(as_uuid=True)
GEN = sa.text("gen_random_uuid()")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("phone", sa.String(), nullable=False),
        sa.Column("email", sa.String(), nullable=True),
        sa.Column("password_hash", sa.String(), nullable=True),
        sa.Column("status", sa.String(), server_default="active", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("phone", name="uq_users_phone"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint("status IN ('active', 'suspended', 'deleted')", name="ck_users_status"),
    )
    op.create_table(
        "user_roles",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("status", sa.String(), server_default="pending", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "role", name="pk_user_roles"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_roles_user_id_users", ondelete="CASCADE"),
        sa.CheckConstraint(
            "role IN ('customer', 'seller', 'rider', 'support', 'finance', 'admin')", name="ck_user_roles_role"
        ),
        sa.CheckConstraint("status IN ('pending', 'approved', 'suspended')", name="ck_user_roles_status"),
    )
    op.create_table(
        "otp_codes",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("phone", sa.String(), nullable=False),
        sa.Column("code_hash", sa.String(), nullable=False),
        sa.Column("purpose", sa.String(), server_default="login", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_otp_codes"),
    )
    op.create_index("ix_otp_codes_phone", "otp_codes", ["phone"])
    op.create_table(
        "addresses",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("label", sa.String(), nullable=False),
        sa.Column("location", Geography(geometry_type="POINT", srid=4326, spatial_index=False), nullable=False),
        sa.Column("area", sa.String(), nullable=False),
        sa.Column("landmark", sa.String()),
        sa.Column("notes", sa.String()),
        sa.Column("contact_phone", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_addresses"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_addresses_user_id_users", ondelete="CASCADE"),
    )
    op.create_index("ix_addresses_user_id", "addresses", ["user_id"])
    op.create_index("ix_addresses_location", "addresses", ["location"], postgresql_using="gist")
    op.create_table(
        "customer_profiles",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("display_name", sa.String()),
        sa.Column("default_address_id", UUID, nullable=True),
        sa.Column("usual_size", sa.String()),
        sa.Column("preferred_styles", pg.ARRAY(sa.String()), server_default="{}", nullable=False),
        sa.Column("preferred_colours", pg.ARRAY(sa.String()), server_default="{}", nullable=False),
        sa.Column("size_profile", pg.JSONB()),
        sa.PrimaryKeyConstraint("user_id", name="pk_customer_profiles"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_customer_profiles_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["default_address_id"],
            ["addresses.id"],
            name="fk_customer_profiles_default_address_id_addresses",
            ondelete="SET NULL",
        ),
    )
    # M0 tables reference users once it exists.
    op.create_foreign_key("fk_audit_logs_actor_user_id_users", "audit_logs", "users", ["actor_user_id"], ["id"])
    op.create_foreign_key("fk_fee_configs_updated_by_users", "fee_configs", "users", ["updated_by"], ["id"])


def downgrade() -> None:
    op.drop_constraint("fk_fee_configs_updated_by_users", "fee_configs", type_="foreignkey")
    op.drop_constraint("fk_audit_logs_actor_user_id_users", "audit_logs", type_="foreignkey")
    op.drop_table("customer_profiles")
    op.drop_table("addresses")
    op.drop_table("otp_codes")
    op.drop_table("user_roles")
    op.drop_table("users")
