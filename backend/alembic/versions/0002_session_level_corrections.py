"""Session-level corrections: `corrections.session_id` (not null, FK cascade, indexed) and
`corrections.activity_id` becomes nullable (docs/DATA_MODEL.md "corrections").

Upgrade adds `session_id` nullable, backfills it from the correction's activity, then makes it
NOT NULL. Downgrade deletes the session-level rows (`activity_id IS NULL`), which have no
representation in 0001, before restoring `activity_id NOT NULL` and dropping the column.
Never edit once applied; add a new revision instead.

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("corrections", sa.Column("session_id", sa.Uuid(), nullable=True))
    # Correlated subquery rather than UPDATE ... FROM so the statement is portable.
    op.execute(
        "UPDATE corrections SET session_id = ("
        "SELECT activities.session_id FROM activities WHERE activities.id = corrections.activity_id"
        ")"
    )
    op.alter_column("corrections", "session_id", existing_type=sa.Uuid(), nullable=False)
    op.create_foreign_key(
        "fk_corrections_session_id_sessions",
        "corrections",
        "sessions",
        ["session_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_corrections_session_id", "corrections", ["session_id"])
    op.alter_column("corrections", "activity_id", existing_type=sa.Uuid(), nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM corrections WHERE activity_id IS NULL")
    op.alter_column("corrections", "activity_id", existing_type=sa.Uuid(), nullable=False)
    op.drop_index("ix_corrections_session_id", table_name="corrections")
    op.drop_constraint("fk_corrections_session_id_sessions", "corrections", type_="foreignkey")
    op.drop_column("corrections", "session_id")
