"""Package S (medical and biomechanics review 2026-12-04): session, match and profile fields
(docs/DATA_MODEL.md "Session and profile fields (migration 0030)").

Hand-written to match `TrainingSession`, `Match` and `Athlete` in `app/db/models.py`. Ten
nullable columns, NULL for every existing row; nothing is backfilled and no stored load estimate
becomes stale (none of these columns is an input to a load number).

- `sessions.start_time` (TIME): local time of day the session started, entered by hand.
- `sessions.rpe_rated_at` (timestamptz): when `session_rpe` was last given or changed; set by the
  server only. Ratings stored before this migration keep NULL (the time is not known).
- `sessions.effort_legs`, `sessions.effort_upper_body`, `sessions.effort_breathing` (double
  precision, 0-10): the athlete's own optional ratings; never used in any load number.
- `matches.format` (VARCHAR(16)), `matches.games_played` (INTEGER), `matches.doubles` (BOOLEAN).
- `athletes.backhand` (VARCHAR(16)), `athletes.max_heart_rate` (SMALLINT, 100-230).

Ranges and enum values are validated by the DTO layer, as for every other column. Works on
Postgres and SQLite (plain `ALTER TABLE ... ADD COLUMN`). Downgrade drops the columns (batch
mode, so SQLite works too); stored values are lost. Never edit once applied; add a new revision
instead.

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SESSION_COLUMNS = (
    "start_time",
    "rpe_rated_at",
    "effort_legs",
    "effort_upper_body",
    "effort_breathing",
)
MATCH_COLUMNS = ("format", "games_played", "doubles")
ATHLETE_COLUMNS = ("backhand", "max_heart_rate")


def upgrade() -> None:
    op.add_column("sessions", sa.Column("start_time", sa.Time(), nullable=True))
    op.add_column("sessions", sa.Column("rpe_rated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("sessions", sa.Column("effort_legs", sa.Float(), nullable=True))
    op.add_column("sessions", sa.Column("effort_upper_body", sa.Float(), nullable=True))
    op.add_column("sessions", sa.Column("effort_breathing", sa.Float(), nullable=True))
    op.add_column("matches", sa.Column("format", sa.String(length=16), nullable=True))
    op.add_column("matches", sa.Column("games_played", sa.Integer(), nullable=True))
    op.add_column("matches", sa.Column("doubles", sa.Boolean(), nullable=True))
    op.add_column("athletes", sa.Column("backhand", sa.String(length=16), nullable=True))
    op.add_column("athletes", sa.Column("max_heart_rate", sa.SmallInteger(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("athletes") as batch:
        for column in reversed(ATHLETE_COLUMNS):
            batch.drop_column(column)
    with op.batch_alter_table("matches") as batch:
        for column in reversed(MATCH_COLUMNS):
            batch.drop_column(column)
    with op.batch_alter_table("sessions") as batch:
        for column in reversed(SESSION_COLUMNS):
            batch.drop_column(column)
