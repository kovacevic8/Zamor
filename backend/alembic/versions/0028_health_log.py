"""Health log (medical and biomechanics review 2026-12-04, package H): pain-log fields on
`soreness_entries`, `wellness_checkins.sleep_hours`, and the tables `illness_notes`,
`health_problems` and `measurements` (docs/DATA_MODEL.md "Health log").

Hand-written to match `SorenessEntry`, `WellnessCheckin`, `IllnessNote`, `HealthProblem` and
`Measurement` in `app/db/models.py`.

- `soreness_entries`: new nullable `area`, `side`, `participation`, `flags` (JSON list); and
  `region_id` becomes nullable, because an entry may now name a body area that has no load
  region (the head, for one). Every existing row keeps its `region_id` and has NULL in the new
  columns, so it reads exactly as before. The column changes go through `batch_alter_table`:
  plain ALTERs on Postgres, a copy-and-move on SQLite (which cannot drop NOT NULL in place).
- `wellness_checkins.sleep_hours`: nullable float; NULL on every existing row.
- `illness_notes`, `health_problems`, `measurements`: athlete-owned, `athlete_id` cascades
  from `athletes` (account deletion removes the rows), one composite index each on
  (`athlete_id`, date column).

Downgrade drops the three tables and the new columns (their data is lost) and restores NOT
NULL on `soreness_entries.region_id`. An entry that named only an area has no region to
restore, so its `region_id` is set to the area id first: the row and its severity, kind, date
and note survive, and older code shows the area id where it would show a region name. Never
edit once applied; add a new revision instead.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _json() -> sa.types.TypeEngine[object]:
    return sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def _owned_table(name: str, *columns: sa.Column[object]) -> None:
    op.create_table(
        name,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        *columns,
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )


def upgrade() -> None:
    with op.batch_alter_table("soreness_entries") as batch:
        batch.alter_column("region_id", existing_type=sa.String(length=80), nullable=True)
        batch.add_column(sa.Column("area", sa.String(length=40), nullable=True))
        batch.add_column(sa.Column("side", sa.String(length=8), nullable=True))
        batch.add_column(sa.Column("participation", sa.String(length=24), nullable=True))
        batch.add_column(sa.Column("flags", _json(), nullable=True))
    op.add_column("wellness_checkins", sa.Column("sleep_hours", sa.Float(), nullable=True))

    _owned_table(
        "illness_notes",
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("symptoms", _json(), nullable=False),
        sa.Column("trained", sa.String(length=8), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
    )
    op.create_index("ix_illness_notes_athlete_id_date", "illness_notes", ["athlete_id", "date"])

    _owned_table(
        "health_problems",
        sa.Column("onset_date", sa.Date(), nullable=False),
        sa.Column("area", sa.String(length=40), nullable=False),
        sa.Column("side", sa.String(length=8), nullable=True),
        sa.Column("sudden_onset", sa.Boolean(), nullable=True),
        sa.Column("days_missed", sa.Integer(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
    )
    op.create_index(
        "ix_health_problems_athlete_id_onset_date", "health_problems", ["athlete_id", "onset_date"]
    )

    _owned_table(
        "measurements",
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("measured_by", sa.String(length=80), nullable=True),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("left_value", sa.Float(), nullable=True),
        sa.Column("right_value", sa.Float(), nullable=True),
        sa.Column("unit", sa.String(length=16), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
    )
    op.create_index("ix_measurements_athlete_id_date", "measurements", ["athlete_id", "date"])


def downgrade() -> None:
    op.drop_index("ix_measurements_athlete_id_date", table_name="measurements")
    op.drop_table("measurements")
    op.drop_index("ix_health_problems_athlete_id_onset_date", table_name="health_problems")
    op.drop_table("health_problems")
    op.drop_index("ix_illness_notes_athlete_id_date", table_name="illness_notes")
    op.drop_table("illness_notes")

    op.drop_column("wellness_checkins", "sleep_hours")

    # An area-only entry has no region: keep the row, with the area id in `region_id`.
    op.execute("UPDATE soreness_entries SET region_id = area WHERE region_id IS NULL")
    with op.batch_alter_table("soreness_entries") as batch:
        batch.drop_column("flags")
        batch.drop_column("participation")
        batch.drop_column("side")
        batch.drop_column("area")
        batch.alter_column("region_id", existing_type=sa.String(length=80), nullable=False)
