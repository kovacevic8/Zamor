"""Phase 1 tables: users, athletes, parse_runs, sessions, activities, corrections.

Hand-written to match `app/db/models.py` and docs/DATA_MODEL.md. Never edit once applied;
add a new revision instead.

Revision ID: 0001
Revises:
Create Date: 2026-09-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _json(*, none_as_null: bool = False) -> sa.types.TypeEngine[object]:
    return sa.JSON(none_as_null=none_as_null).with_variant(
        postgresql.JSONB(none_as_null=none_as_null), "postgresql"
    )


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("token_version", sa.Integer(), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "athletes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="fk_athletes_user_id_users"),
            nullable=False,
        ),
        sa.Column("display_name", sa.String(length=80), nullable=False),
        sa.Column("date_of_birth", sa.Date(), nullable=False),
        sa.Column("is_minor", sa.Boolean(), nullable=False),
        sa.Column("primary_sport", sa.String(length=32), nullable=False),
        sa.Column("handedness", sa.String(length=16), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("units", sa.String(length=16), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("user_id", name="uq_athletes_user_id"),
    )

    op.create_table(
        "parse_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "athlete_id",
            sa.Uuid(),
            sa.ForeignKey(
                "athletes.id", ondelete="CASCADE", name="fk_parse_runs_athlete_id_athletes"
            ),
            nullable=False,
        ),
        sa.Column("input_text", sa.Text(), nullable=True),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("prompt_version", sa.String(length=32), nullable=False),
        sa.Column("kb_version", sa.String(length=32), nullable=False),
        sa.Column("raw_output", _json(none_as_null=True), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("errors", _json(none_as_null=True), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("scrubbed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_parse_runs_athlete_id", "parse_runs", ["athlete_id"])

    op.create_table(
        "sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "athlete_id",
            sa.Uuid(),
            sa.ForeignKey(
                "athletes.id", ondelete="CASCADE", name="fk_sessions_athlete_id_athletes"
            ),
            nullable=False,
        ),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("sport", sa.String(length=32), nullable=False),
        sa.Column("duration_min", sa.Float(), nullable=True),
        sa.Column("session_rpe", sa.Float(), nullable=True),
        sa.Column("surface", sa.String(length=32), nullable=True),
        sa.Column("notes", sa.String(length=2000), nullable=True),
        sa.Column("original_text", sa.Text(), nullable=False),
        sa.Column(
            "parse_run_id",
            sa.Uuid(),
            sa.ForeignKey(
                "parse_runs.id", ondelete="SET NULL", name="fk_sessions_parse_run_id_parse_runs"
            ),
            nullable=True,
        ),
        sa.Column("overall_confidence", sa.Float(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_sessions_athlete_id", "sessions", ["athlete_id"])

    op.create_table(
        "activities",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey(
                "sessions.id", ondelete="CASCADE", name="fk_activities_session_id_sessions"
            ),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("name_raw", sa.String(length=300), nullable=False),
        sa.Column("canonical_id", sa.String(length=80), nullable=True),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("duration_min", sa.Float(), nullable=True),
        sa.Column("sets", sa.Integer(), nullable=True),
        sa.Column("reps", sa.Integer(), nullable=True),
        sa.Column("load_kg", sa.Float(), nullable=True),
        sa.Column("count", sa.Integer(), nullable=True),
        sa.Column("count_unit", sa.String(length=40), nullable=True),
        sa.Column("intensity", sa.String(length=16), nullable=True),
        sa.Column("rpe", sa.Float(), nullable=True),
        sa.Column("side", sa.String(length=8), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("assumptions", _json(), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("session_id", "position", name="uq_activities_session_id_position"),
    )
    op.create_index("ix_activities_session_id", "activities", ["session_id"])

    op.create_table(
        "corrections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "athlete_id",
            sa.Uuid(),
            sa.ForeignKey(
                "athletes.id", ondelete="CASCADE", name="fk_corrections_athlete_id_athletes"
            ),
            nullable=False,
        ),
        sa.Column(
            "activity_id",
            sa.Uuid(),
            sa.ForeignKey(
                "activities.id",
                ondelete="CASCADE",
                name="fk_corrections_activity_id_activities",
            ),
            nullable=False,
        ),
        sa.Column("field", sa.String(length=40), nullable=False),
        sa.Column("before", _json(), nullable=False),
        sa.Column("after", _json(), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_corrections_athlete_id", "corrections", ["athlete_id"])
    op.create_index("ix_corrections_activity_id", "corrections", ["activity_id"])


def downgrade() -> None:
    op.drop_index("ix_corrections_activity_id", table_name="corrections")
    op.drop_index("ix_corrections_athlete_id", table_name="corrections")
    op.drop_table("corrections")
    op.drop_index("ix_activities_session_id", table_name="activities")
    op.drop_table("activities")
    op.drop_index("ix_sessions_athlete_id", table_name="sessions")
    op.drop_table("sessions")
    op.drop_index("ix_parse_runs_athlete_id", table_name="parse_runs")
    op.drop_table("parse_runs")
    op.drop_table("athletes")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
