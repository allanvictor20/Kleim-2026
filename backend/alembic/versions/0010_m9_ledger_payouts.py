"""m9 ledger and payouts: ledger_accounts, ledger_entries (append-only), payouts, cash_remittances

Revision ID: 0010_m9_ledger_payouts
Revises: 0009_m8_tracking_notifications
Create Date: 2026-10-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision: str = "0010_m9_ledger_payouts"
down_revision: str | None = "0009_m8_tracking_notifications"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = pg.UUID(as_uuid=True)
GEN = sa.text("gen_random_uuid()")
NOW = sa.func.now()


def upgrade() -> None:
    op.create_table(
        "ledger_accounts",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("owner_type", sa.String(), nullable=False),
        sa.Column("owner_id", UUID),
        sa.Column("account_type", sa.String(), nullable=False),
        sa.Column("currency", sa.String(), server_default="UGX", nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_ledger_accounts"),
        sa.UniqueConstraint("owner_type", "owner_id", "account_type", name="uq_ledger_accounts_owner"),
        sa.CheckConstraint("owner_type IN ('platform', 'seller', 'rider')", name="ck_ledger_accounts_owner_type"),
    )
    op.create_table(
        "ledger_entries",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("transaction_id", UUID, nullable=False),
        sa.Column("account_id", UUID, nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("order_id", UUID),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("description", sa.String()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_ledger_entries"),
        sa.ForeignKeyConstraint(["account_id"], ["ledger_accounts.id"], name="fk_ledger_entries_account_id_ledger_accounts"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_ledger_entries_order_id_orders"),
    )
    op.create_index("ix_ledger_entries_account_id_created_at", "ledger_entries", ["account_id", "created_at"])
    op.create_index("ix_ledger_entries_transaction_id", "ledger_entries", ["transaction_id"])
    op.create_index("ix_ledger_entries_order_id", "ledger_entries", ["order_id"])
    op.execute(
        "CREATE TRIGGER ledger_entries_append_only BEFORE UPDATE OR DELETE ON ledger_entries "
        "FOR EACH ROW EXECUTE FUNCTION kleim_forbid_change()"
    )
    op.create_table(
        "payouts",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("beneficiary_type", sa.String(), nullable=False),
        sa.Column("beneficiary_id", UUID, nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("method", sa.String(), nullable=False),
        sa.Column("account", sa.String()),
        sa.Column("reference", sa.String()),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("batch_id", UUID),
        sa.Column("paid_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_payouts"),
        sa.CheckConstraint("beneficiary_type IN ('seller', 'rider')", name="ck_payouts_beneficiary_type"),
        sa.CheckConstraint("status IN ('pending', 'paid', 'cancelled')", name="ck_payouts_status"),
        sa.CheckConstraint("amount > 0", name="ck_payouts_amount"),
    )
    op.create_index("ix_payouts_beneficiary_id", "payouts", ["beneficiary_id"])
    op.create_index("ix_payouts_batch_id", "payouts", ["batch_id"])
    op.create_table(
        "cash_remittances",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("rider_id", UUID),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("method", sa.String(), nullable=False),
        sa.Column("reference", sa.String()),
        sa.Column("recorded_by", UUID),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_cash_remittances"),
        sa.ForeignKeyConstraint(["rider_id"], ["users.id"], name="fk_cash_remittances_rider_id_users"),
        sa.ForeignKeyConstraint(["recorded_by"], ["users.id"], name="fk_cash_remittances_recorded_by_users"),
        sa.CheckConstraint("amount > 0", name="ck_cash_remittances_amount"),
    )
    op.create_index("ix_cash_remittances_rider_id", "cash_remittances", ["rider_id"])


def downgrade() -> None:
    op.drop_table("cash_remittances")
    op.drop_table("payouts")
    op.execute("DROP TRIGGER IF EXISTS ledger_entries_append_only ON ledger_entries")
    op.drop_table("ledger_entries")
    op.drop_table("ledger_accounts")
