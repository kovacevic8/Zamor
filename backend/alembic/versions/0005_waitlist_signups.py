"""Pre-launch `waitlist_signups`: the landing page's early-access list (docs/DATA_MODEL.md
"Pre-launch: waitlist", docs/API.md "Waitlist").

Hand-written to match `WaitlistSignup` in `app/db/models.py`: an email (unique index on the
trimmed, lowercased value), a 13-or-older self-declaration and an optional source tag. No
foreign keys; the table is never joined to athlete data. The downgrade drops the table, and
with it every signup, so take a copy first if the invites have not gone out. Never edit once
applied; add a new revision instead.

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "waitlist_signups",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("age_confirmed", sa.Boolean(), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_waitlist_signups_email", "waitlist_signups", ["email"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_waitlist_signups_email", table_name="waitlist_signups")
    op.drop_table("waitlist_signups")
