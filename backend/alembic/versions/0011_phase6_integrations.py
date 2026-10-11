"""Phase 6 T4: wearable imports, recovery metrics, the Ask Zamor opt-in and audit
(docs/DATA_MODEL.md "Phase 6").

Hand-written to match `ImportBatch`, `WearableWorkout`, `RecoveryMetricRow`, `CoachQAAudit` and
the two new `Athlete` columns in `app/db/models.py`. Every table carries `id`, `created_at`,
`updated_at` and an owner `athlete_id` (ON DELETE CASCADE: the data goes with the athlete).
`wearable_workouts.linked_session_id` / `created_session_id` are UNIQUE (one workout per
session; NULLs do not collide on Postgres or SQLite) and SET NULL when the session is deleted;
`import_batch_id` columns are SET NULL. `athletes.ai_coach_opt_in` is NOT NULL with a `false`
server default, so existing athletes start opted out.

Downgrade drops the four tables (every imported workout, recovery value, import record and
audit row) and the two athlete columns (the opt-in choice), so take a copy first. A session
whose duration was replaced by a linked workout keeps that duration. Never edit once applied;
add a new revision instead.

Revision ID: 0011
Revises: 0010
Create Date: 2026-10-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _json() -> sa.types.TypeEngine[object]:
    return sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def _fk(table: str, column: str, target: str, ondelete: str) -> sa.ForeignKey:
    target_table = target.split(".")[0]
    return sa.ForeignKey(target, ondelete=ondelete, name=f"fk_{table}_{column}_{target_table}")


def _athlete(table: str) -> sa.Column[object]:
    return sa.Column(
        "athlete_id", sa.Uuid(), _fk(table, "athlete_id", "athletes.id", "CASCADE"), nullable=False
    )


def upgrade() -> None:
    op.add_column(
        "athletes",
        sa.Column("ai_coach_opt_in", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "athletes", sa.Column("ai_coach_opt_in_at", sa.DateTime(timezone=True), nullable=True)
    )

    op.create_table(
        "import_batches",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _athlete("import_batches"),
        sa.Column("source_app", sa.String(length=16), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("counts", _json(), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_import_batches_athlete_id", "import_batches", ["athlete_id"])

    op.create_table(
        "wearable_workouts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _athlete("wearable_workouts"),
        sa.Column("source_app", sa.String(length=16), nullable=False),
        sa.Column("source_key", sa.String(length=64), nullable=False),
        sa.Column("workout_type", sa.String(length=64), nullable=False),
        sa.Column("family", sa.String(length=16), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("duration_min", sa.Float(), nullable=False),
        sa.Column("avg_hr", sa.Float(), nullable=True),
        sa.Column("max_hr", sa.Float(), nullable=True),
        sa.Column("distance_m", sa.Float(), nullable=True),
        sa.Column("energy_kcal", sa.Float(), nullable=True),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column(
            "linked_session_id",
            sa.Uuid(),
            _fk("wearable_workouts", "linked_session_id", "sessions.id", "SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_session_id",
            sa.Uuid(),
            _fk("wearable_workouts", "created_session_id", "sessions.id", "SET NULL"),
            nullable=True,
        ),
        sa.Column("duration_replaced", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("previous_duration_min", sa.Float(), nullable=True),
        sa.Column("previous_session_source", sa.String(length=16), nullable=True),
        sa.Column(
            "import_batch_id",
            sa.Uuid(),
            _fk("wearable_workouts", "import_batch_id", "import_batches.id", "SET NULL"),
            nullable=True,
        ),
        *_timestamps(),
        sa.UniqueConstraint(
            "athlete_id",
            "source_app",
            "source_key",
            name="uq_wearable_workouts_athlete_id_source_app_source_key",
        ),
        sa.UniqueConstraint("linked_session_id", name="uq_wearable_workouts_linked_session_id"),
        sa.UniqueConstraint("created_session_id", name="uq_wearable_workouts_created_session_id"),
    )
    op.create_index(
        "ix_wearable_workouts_athlete_id_local_date",
        "wearable_workouts",
        ["athlete_id", "local_date"],
    )
    op.create_index(
        "ix_wearable_workouts_import_batch_id", "wearable_workouts", ["import_batch_id"]
    )

    op.create_table(
        "recovery_metrics",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _athlete("recovery_metrics"),
        sa.Column("metric", sa.String(length=16), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("source_app", sa.String(length=16), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column(
            "import_batch_id",
            sa.Uuid(),
            _fk("recovery_metrics", "import_batch_id", "import_batches.id", "SET NULL"),
            nullable=True,
        ),
        *_timestamps(),
        sa.UniqueConstraint(
            "athlete_id",
            "metric",
            "date",
            "source_app",
            name="uq_recovery_metrics_athlete_id_metric_date_source_app",
        ),
    )
    op.create_index("ix_recovery_metrics_athlete_id", "recovery_metrics", ["athlete_id"])
    op.create_index("ix_recovery_metrics_import_batch_id", "recovery_metrics", ["import_batch_id"])

    op.create_table(
        "coach_qa_audit",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _athlete("coach_qa_audit"),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("redirect_kind", sa.String(length=24), nullable=True),
        sa.Column("prompt_version", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=True),
        sa.Column("n_facts", sa.Integer(), nullable=False),
        sa.Column("n_citations", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        *_timestamps(),
    )
    op.create_index(
        "ix_coach_qa_audit_athlete_id_created_at", "coach_qa_audit", ["athlete_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_coach_qa_audit_athlete_id_created_at", table_name="coach_qa_audit")
    op.drop_table("coach_qa_audit")
    op.drop_index("ix_recovery_metrics_import_batch_id", table_name="recovery_metrics")
    op.drop_index("ix_recovery_metrics_athlete_id", table_name="recovery_metrics")
    op.drop_table("recovery_metrics")
    op.drop_index("ix_wearable_workouts_import_batch_id", table_name="wearable_workouts")
    op.drop_index("ix_wearable_workouts_athlete_id_local_date", table_name="wearable_workouts")
    op.drop_table("wearable_workouts")
    op.drop_index("ix_import_batches_athlete_id", table_name="import_batches")
    op.drop_table("import_batches")
    op.drop_column("athletes", "ai_coach_opt_in_at")
    op.drop_column("athletes", "ai_coach_opt_in")
