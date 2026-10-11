"""Phase 5 T3 (planning): the `group_plans` and `planned_sessions` tables
(docs/DATA_MODEL.md "Phase 5 planning").

Hand-written to match `GroupPlan` and `PlannedSession` in `app/db/models.py`. Both carry `id`,
`created_at`, `updated_at`. `group_plans.coach_user_id` is ON DELETE CASCADE (a coach's own
record); `planned_sessions.athlete_id` is CASCADE (the athlete's data goes with them);
`created_by_user_id`, `group_id` and `accepted_session_id` are SET NULL, so an athlete keeps
their plans when the proposing coach's account, the group or the logged session goes.

Downgrade drops both tables, and with them every planned session, open proposal and the link
between accepted proposals and the sessions they created (the sessions themselves stay), so
take a copy first. Never edit once applied; add a new revision instead.

Revision ID: 0010
Revises: 0009
Create Date: 2026-10-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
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


def upgrade() -> None:
    op.create_table(
        "group_plans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "coach_user_id",
            sa.Uuid(),
            _fk("group_plans", "coach_user_id", "users.id", "CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("planned_date", sa.Date(), nullable=False),
        sa.Column("plan", _json(), nullable=False),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_group_plans_coach_user_id", "group_plans", ["coach_user_id"])

    op.create_table(
        "planned_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "athlete_id",
            sa.Uuid(),
            _fk("planned_sessions", "athlete_id", "athletes.id", "CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(),
            _fk("planned_sessions", "created_by_user_id", "users.id", "SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "group_id",
            sa.Uuid(),
            _fk("planned_sessions", "group_id", "group_plans.id", "SET NULL"),
            nullable=True,
        ),
        sa.Column("planned_date", sa.Date(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("plan", _json(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column(
            "accepted_session_id",
            sa.Uuid(),
            _fk("planned_sessions", "accepted_session_id", "sessions.id", "SET NULL"),
            nullable=True,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
    )
    op.create_index(
        "ix_planned_sessions_athlete_id_planned_date",
        "planned_sessions",
        ["athlete_id", "planned_date"],
    )
    op.create_index(
        "ix_planned_sessions_created_by_user_id", "planned_sessions", ["created_by_user_id"]
    )
    op.create_index("ix_planned_sessions_group_id", "planned_sessions", ["group_id"])


def downgrade() -> None:
    op.drop_index("ix_planned_sessions_group_id", table_name="planned_sessions")
    op.drop_index("ix_planned_sessions_created_by_user_id", table_name="planned_sessions")
    op.drop_index("ix_planned_sessions_athlete_id_planned_date", table_name="planned_sessions")
    op.drop_table("planned_sessions")
    op.drop_index("ix_group_plans_coach_user_id", table_name="group_plans")
    op.drop_table("group_plans")
