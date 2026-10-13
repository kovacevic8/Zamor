"""Launch final L4: `import_jobs`, the background Apple Health import's status row
(docs/DATA_MODEL.md "import_jobs", docs/API.md "Imports (Phase 6)").

Hand-written to match `ImportJob` in `app/db/models.py`. One row per accepted upload: owner
`athlete_id` (ON DELETE CASCADE), `source_app`, `status` (`processing`, `done`, `failed`), the
outcome `counts` (JSON, done only), a stable `error_code` (failed only), the resulting
`batch_id` (ON DELETE SET NULL: deleting a source's import records keeps nothing dangling),
`finished_at`, `created_at`, `updated_at`. No file name and no file content. The (status,
created_at) index serves the daily job's "stuck for over an hour" scan.

Downgrade drops the table (job rows are transient status records; the imported data itself is in
`import_batches`, `wearable_workouts` and `recovery_metrics`). Never edit once applied; add a new
revision instead.

Revision ID: 0019
Revises: 0018
Create Date: 2026-10-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "import_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "athlete_id",
            sa.Uuid(),
            sa.ForeignKey("athletes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_app", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column(
            "counts",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=True,
        ),
        sa.Column("error_code", sa.String(length=32), nullable=True),
        sa.Column(
            "batch_id",
            sa.Uuid(),
            sa.ForeignKey("import_batches.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_import_jobs_athlete_id", "import_jobs", ["athlete_id"])
    op.create_index("ix_import_jobs_status_created_at", "import_jobs", ["status", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_import_jobs_status_created_at", table_name="import_jobs")
    op.drop_index("ix_import_jobs_athlete_id", table_name="import_jobs")
    op.drop_table("import_jobs")
