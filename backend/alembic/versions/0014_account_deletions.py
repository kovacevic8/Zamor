"""Launch readiness: `account_deletions`, the deletion ledger (docs/DATA_MODEL.md
"account_deletions", docs/DEPLOYMENT.md "Restore", `app.jobs.reapply_deletions`).

Hand-written to match `AccountDeletion` in `app/db/models.py`. One row per erased account: the
deleted user's random id and the time, nothing else (no email, no name, no foreign key: the
user row is gone). After a restore, the ledger lets `reapply_deletions` erase again the accounts
deleted after the dump was taken. Pruned by the daily job after 35 days.

Downgrade drops the table (and with it the record of recent deletions; export it first if a
restore may still follow: docs/DEPLOYMENT.md "Restore"). Never edit once applied; add a new
revision instead.

Revision ID: 0014
Revises: 0013
Create Date: 2026-10-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "account_deletions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_account_deletions_user_id", "account_deletions", ["user_id"])
    op.create_index("ix_account_deletions_deleted_at", "account_deletions", ["deleted_at"])


def downgrade() -> None:
    op.drop_index("ix_account_deletions_deleted_at", table_name="account_deletions")
    op.drop_index("ix_account_deletions_user_id", table_name="account_deletions")
    op.drop_table("account_deletions")
