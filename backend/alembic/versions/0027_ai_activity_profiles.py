"""AI load estimator: `ai_activity_profiles` and the estimator identity on `load_estimates`
(ADR 0003, docs/DATA_MODEL.md "AI activity profiles", docs/LOAD_MODEL.md section 14).

Hand-written to match `AiActivityProfileRow` and `LoadEstimateRow` in `app/db/models.py`.

- `ai_activity_profiles`: one row per athlete and profile key (the hash of the normalised
  activity descriptor with the versions and the model). `athlete_id` cascades from `athletes`,
  so account deletion removes the rows; unique on (`athlete_id`, `profile_key`); index on
  `athlete_id`. Holds the combined profile, every raw sample, usage, check events and versions.
  No stored estimate lives here.
- `load_estimates.estimator_version`, `load_estimates.estimator_model`: nullable; NULL for
  every existing row (none has AI parts), so nothing becomes stale by this migration.

Downgrade drops the two columns and the table. Stored estimates with AI parts keep their
`regional` JSON; `POST /load/recompute?force=true` after a downgrade rebuilds them from the
table alone. Stored profiles are lost and would be estimated again. Never edit once applied;
add a new revision instead.

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _json() -> sa.types.TypeEngine[object]:
    return sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "ai_activity_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("profile_key", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("failure_code", sa.String(length=32), nullable=True),
        sa.Column("request", _json(), nullable=False),
        sa.Column("profile", _json(), nullable=True),
        sa.Column("samples", _json(), nullable=False),
        sa.Column("checks", _json(), nullable=False),
        sa.Column("usage", _json(), nullable=False),
        sa.Column("agreement", _json(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column("effort", sa.String(length=16), nullable=False),
        sa.Column("rulebook_version", sa.String(length=32), nullable=False),
        sa.Column("prompt_version", sa.String(length=32), nullable=False),
        sa.Column("schema_version", sa.String(length=32), nullable=False),
        sa.Column("kb_version", sa.String(length=32), nullable=False),
        sa.Column("calls", sa.Integer(), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "athlete_id", "profile_key", name="uq_ai_activity_profiles_athlete_id_profile_key"
        ),
    )
    op.create_index("ix_ai_activity_profiles_athlete_id", "ai_activity_profiles", ["athlete_id"])
    op.add_column(
        "load_estimates", sa.Column("estimator_version", sa.String(length=64), nullable=True)
    )
    op.add_column(
        "load_estimates", sa.Column("estimator_model", sa.String(length=64), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("load_estimates", "estimator_model")
    op.drop_column("load_estimates", "estimator_version")
    op.drop_index("ix_ai_activity_profiles_athlete_id", table_name="ai_activity_profiles")
    op.drop_table("ai_activity_profiles")
