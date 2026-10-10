"""Phase 3 tables: `vocabulary_entries`, `wellness_checkins`, `soreness_entries` and
`weekly_reports` (docs/DATA_MODEL.md "Phase 3").

Hand-written to match `VocabularyEntry`, `WellnessCheckin`, `SorenessEntry` and `WeeklyReport`
in `app/db/models.py`. Every table is athlete-owned (`athlete_id` ON DELETE CASCADE) with
`created_at` / `updated_at`. Uniques: (athlete, phrase) for the vocabulary, (athlete, date) for
check-ins, (athlete, week_start) for reports; soreness entries carry a composite index for the
per-region 7-day guidance window. The downgrade drops the four tables, and with them every
check-in, soreness/pain entry and confirmed phrase, so take a copy first; `weekly_reports` is
derived data regenerated on the next view. Never edit once applied; add a new revision instead.

Revision ID: 0006
Revises: 0005
Create Date: 2026-10-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _json() -> sa.types.TypeEngine[object]:
    return sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def _athlete_fk(table: str) -> sa.ForeignKey:
    return sa.ForeignKey("athletes.id", ondelete="CASCADE", name=f"fk_{table}_athlete_id_athletes")


def upgrade() -> None:
    op.create_table(
        "vocabulary_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("athlete_id", sa.Uuid(), _athlete_fk("vocabulary_entries"), nullable=False),
        sa.Column("phrase_normalized", sa.String(length=120), nullable=False),
        sa.Column("canonical_id", sa.String(length=80), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "athlete_id",
            "phrase_normalized",
            name="uq_vocabulary_entries_athlete_id_phrase_normalized",
        ),
    )
    op.create_index("ix_vocabulary_entries_athlete_id", "vocabulary_entries", ["athlete_id"])

    op.create_table(
        "wellness_checkins",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("athlete_id", sa.Uuid(), _athlete_fk("wellness_checkins"), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("sleep_quality", sa.SmallInteger(), nullable=False),
        sa.Column("fatigue", sa.SmallInteger(), nullable=False),
        sa.Column("stress", sa.SmallInteger(), nullable=False),
        sa.Column("soreness", sa.SmallInteger(), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("athlete_id", "date", name="uq_wellness_checkins_athlete_id_date"),
    )
    op.create_index("ix_wellness_checkins_athlete_id", "wellness_checkins", ["athlete_id"])

    op.create_table(
        "soreness_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("athlete_id", sa.Uuid(), _athlete_fk("soreness_entries"), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("region_id", sa.String(length=80), nullable=False),
        sa.Column("severity", sa.SmallInteger(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_soreness_entries_athlete_id_region_id_date",
        "soreness_entries",
        ["athlete_id", "region_id", "date"],
    )

    op.create_table(
        "weekly_reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("athlete_id", sa.Uuid(), _athlete_fk("weekly_reports"), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("inputs_hash", sa.String(length=64), nullable=False),
        sa.Column("content", _json(), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("prompt_version", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "athlete_id", "week_start", name="uq_weekly_reports_athlete_id_week_start"
        ),
    )
    op.create_index("ix_weekly_reports_athlete_id", "weekly_reports", ["athlete_id"])


def downgrade() -> None:
    op.drop_index("ix_weekly_reports_athlete_id", table_name="weekly_reports")
    op.drop_table("weekly_reports")
    op.drop_index("ix_soreness_entries_athlete_id_region_id_date", table_name="soreness_entries")
    op.drop_table("soreness_entries")
    op.drop_index("ix_wellness_checkins_athlete_id", table_name="wellness_checkins")
    op.drop_table("wellness_checkins")
    op.drop_index("ix_vocabulary_entries_athlete_id", table_name="vocabulary_entries")
    op.drop_table("vocabulary_entries")
