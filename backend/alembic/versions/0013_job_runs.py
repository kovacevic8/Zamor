"""Launch readiness R3: `job_runs`, the daily job's run marker (docs/DATA_MODEL.md "job_runs",
`app.jobs.daily`, `app.jobs.scheduler`).

Hand-written to match `JobRun` in `app/db/models.py`. Operational rows with no owner and no
text: a job name, start and finish times, a status and per-step counts. The (name, started_at)
index serves "the last run of this job".

Downgrade drops the table: the scheduler then treats the job as never run and runs it once at
start. Never edit once applied; add a new revision instead.

Revision ID: 0013
Revises: 0012
Create Date: 2026-10-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "job_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column(
            "counts",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=True,
        ),
    )
    op.create_index("ix_job_runs_name_started_at", "job_runs", ["name", "started_at"])


def downgrade() -> None:
    op.drop_index("ix_job_runs_name_started_at", table_name="job_runs")
    op.drop_table("job_runs")
