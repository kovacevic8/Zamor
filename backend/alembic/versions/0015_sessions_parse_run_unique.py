"""Hardening H1: one parse run backs at most one session (docs/DATA_MODEL.md "sessions",
docs/API.md "POST /sessions").

Hand-written to match `TrainingSession.__table_args__` in `app/db/models.py`: a unique partial
index `uq_sessions_parse_run_id` on `sessions.parse_run_id` where it is not null, so a repeated
or concurrent save of the same draft cannot create a second session (the API answers `409
parse_run_already_used`).

Before the index is created, any existing duplicates (allowed before this revision) are
resolved: per parse run, the earliest session (`created_at`, then `id`) keeps the reference and
the later ones get `parse_run_id = NULL`. No session, activity or text is deleted; the detached
sessions keep their own `original_text`. Deleting a detached session then no longer scrubs the
run, which the kept session still uses (it is scrubbed when that session goes).

Downgrade drops the index. The references cleared by the upgrade are not restored (which later
session pointed at which run is not kept). Never edit once applied; add a new revision instead.

Revision ID: 0015
Revises: 0014
Create Date: 2026-10-12
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEX = "uq_sessions_parse_run_id"


def upgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE sessions SET parse_run_id = NULL WHERE id IN ("
            " SELECT id FROM ("
            "  SELECT id, row_number() OVER ("
            "   PARTITION BY parse_run_id ORDER BY created_at, id"
            "  ) AS rn FROM sessions WHERE parse_run_id IS NOT NULL"
            " ) ranked WHERE rn > 1"
            ")"
        )
    )
    op.create_index(
        INDEX,
        "sessions",
        ["parse_run_id"],
        unique=True,
        postgresql_where=sa.text("parse_run_id IS NOT NULL"),
        sqlite_where=sa.text("parse_run_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(INDEX, table_name="sessions")
