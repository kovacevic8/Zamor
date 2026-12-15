"""Accuracy batch 2 part C: `rest_days` (docs/DATA_MODEL.md "Rest days", docs/API.md "Rest
days", docs/LOAD_MODEL.md section 6.16).

Hand-written to match `RestDay` in `app/db/models.py`. One row per athlete and day the athlete
marked as a rest day: `athlete_id` (CASCADE from `athletes`, so account deletion removes the
rows), `date`, unique on the pair, index on `athlete_id`. No load value is stored or changed:
the row only tells a known rest day from a day that was not logged.

Downgrade drops the table: the marks are lost and every such day reads "not logged" again; no
session, estimate or total depends on them. Never edit once applied; add a new revision
instead.

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rest_days",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("athlete_id", "date", name="uq_rest_days_athlete_id_date"),
    )
    op.create_index("ix_rest_days_athlete_id", "rest_days", ["athlete_id"])


def downgrade() -> None:
    op.drop_index("ix_rest_days_athlete_id", table_name="rest_days")
    op.drop_table("rest_days")
