"""Package E (medical and biomechanics review 2026-12-04): `activities.reported_distance_m`
(docs/DATA_MODEL.md "activities", docs/LOAD_MODEL.md section 15).

Hand-written to match `Activity` in `app/db/models.py`.

- `activities.reported_distance_m`: nullable Float, metres. The distance the athlete entered for one
  activity (a run, for example). NULL for every existing row. It is entered by hand through
  `PATCH /sessions/{id}/activities/{position}` or `activity_distances` on `POST /sessions`; it
  is not a parser field. It is summed into the "running distance" site counts and is not part
  of any load estimate, so no stored estimate becomes stale by this migration.

Works on Postgres and SQLite (`ALTER TABLE activities ADD COLUMN reported_distance_m FLOAT`).
Downgrade drops the column (batch mode, so SQLite works too); stored distances are lost. Never
edit once applied; add a new revision instead.

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("activities", sa.Column("reported_distance_m", sa.Float(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("activities") as batch:
        batch.drop_column("reported_distance_m")
