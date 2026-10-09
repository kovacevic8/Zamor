"""Phase 2 `load_estimates`: one stored load estimate per session (docs/DATA_MODEL.md "Phase 2",
docs/LOAD_MODEL.md).

Hand-written to match `LoadEstimateRow` in `app/db/models.py`. The table is derived data
(recomputable from `sessions` + `activities` + the knowledge base), so the downgrade simply
drops it. Never edit once applied; add a new revision instead.

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _json() -> sa.types.TypeEngine[object]:
    return sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "load_estimates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey(
                "sessions.id", ondelete="CASCADE", name="fk_load_estimates_session_id_sessions"
            ),
            nullable=False,
        ),
        sa.Column(
            "athlete_id",
            sa.Uuid(),
            sa.ForeignKey(
                "athletes.id", ondelete="CASCADE", name="fk_load_estimates_athlete_id_athletes"
            ),
            nullable=False,
        ),
        sa.Column("kb_version", sa.String(length=32), nullable=False),
        sa.Column("engine_version", sa.String(length=32), nullable=False),
        sa.Column("session_rpe_load", sa.Float(), nullable=True),
        sa.Column("regional", _json(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_load_estimates_session_id", "load_estimates", ["session_id"], unique=True)
    op.create_index("ix_load_estimates_athlete_id", "load_estimates", ["athlete_id"])


def downgrade() -> None:
    op.drop_index("ix_load_estimates_athlete_id", table_name="load_estimates")
    op.drop_index("ix_load_estimates_session_id", table_name="load_estimates")
    op.drop_table("load_estimates")
