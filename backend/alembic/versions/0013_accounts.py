"""accounts: email + password sign-in (ADR-015): terms_accepted_at, case-insensitive unique email

Revision ID: 0013_accounts
Revises: 0012_m11_intelligence
Create Date: 2026-10-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013_accounts"
down_revision: str | None = "0012_m11_intelligence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE users SET email = lower(email) WHERE email IS NOT NULL")
    op.create_index("uq_users_email_lower", "users", [sa.text("lower(email)")], unique=True)


def downgrade() -> None:
    op.drop_index("uq_users_email_lower", table_name="users")
    op.drop_column("users", "terms_accepted_at")
