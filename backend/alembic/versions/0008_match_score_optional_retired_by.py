"""Phase 5 T0: `matches.score` becomes nullable (a result reported without a score) and
`matches` gains a nullable `retired_by` (`self` | `opponent`, from the athlete's explicit words)
(docs/DATA_MODEL.md "Phase 4", docs/PROGRESS.md "Decisions" 2026-10-11 items 1 and 2).

Hand-written to match `Match` in `app/db/models.py`. The upgrade needs no backfill: every
existing row has a score and no `retired_by`.

Downgrade: 0007 cannot hold a match without a score, and inventing one is not allowed, so the
downgrade **deletes every match whose score is null** (the athlete's own record: take a copy
first), then restores `score NOT NULL` and drops `retired_by` (who retired is lost). Matches with
a score are kept unchanged. Never edit once applied; add a new revision instead.

Revision ID: 0008
Revises: 0007
Create Date: 2026-10-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("matches", "score", existing_type=sa.String(length=60), nullable=True)
    op.add_column("matches", sa.Column("retired_by", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.execute("DELETE FROM matches WHERE score IS NULL")
    op.drop_column("matches", "retired_by")
    op.alter_column("matches", "score", existing_type=sa.String(length=60), nullable=False)
