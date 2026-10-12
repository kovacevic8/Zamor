"""Launch readiness R1: the shared, database-backed rate-limit store
(docs/DATA_MODEL.md "rate_limit_events", `app.core.rate_limit`).

Hand-written to match `RateLimitEvent` in `app/db/models.py`. One row per counted request;
`bucket` is a keyed hash (never a raw email, IP address or id); no owner column and no
`updated_at` (append-only counters, pruned after the longest window). The (bucket, created_at)
index serves the per-bucket window counts; the created_at index serves pruning.

Downgrade drops the table: every limiter starts again from zero. Never edit once applied; add
a new revision instead.

Revision ID: 0012
Revises: 0011
Create Date: 2026-10-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rate_limit_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("bucket", sa.String(length=64), nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_rate_limit_events_bucket_created_at",
        "rate_limit_events",
        ["bucket", "created_at"],
    )
    op.create_index("ix_rate_limit_events_created_at", "rate_limit_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_rate_limit_events_created_at", table_name="rate_limit_events")
    op.drop_index("ix_rate_limit_events_bucket_created_at", table_name="rate_limit_events")
    op.drop_table("rate_limit_events")
