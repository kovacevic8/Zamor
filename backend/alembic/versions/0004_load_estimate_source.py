"""`load_estimates.source`: every stored estimate carries a source next to its confidence
(CLAUDE.md rule 3; docs/DATA_MODEL.md "Phase 2", docs/LOAD_MODEL.md section 6.3).

Upgrade adds the NOT NULL column with a server default of `'reported'` so existing rows get a
value, then drops the server default so the application always writes the value explicitly
(the ORM model declares none). The `'reported'` backfill is a placeholder, not a derived value:
a row written before this revision may have come from activities with non-reported sources
(`wearable`, `video`, `ai_estimated`), which the engine folds into the estimate's source. Such
rows carry `engine_version` 0.2.0 or older, so against engine 0.2.1+ reads report them as stale
and `POST /load/recompute` replaces the placeholder with the computed source. Downgrade drops
the column; the rows stay. Never edit once applied; add a new revision instead.

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "load_estimates",
        sa.Column("source", sa.String(length=16), nullable=False, server_default="reported"),
    )
    op.alter_column(
        "load_estimates", "source", existing_type=sa.String(length=16), server_default=None
    )


def downgrade() -> None:
    op.drop_column("load_estimates", "source")
