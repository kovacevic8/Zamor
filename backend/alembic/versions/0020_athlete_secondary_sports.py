"""Phase 7 (multi-sport): `athletes.secondary_sports` (docs/DATA_MODEL.md "athletes",
docs/API.md "Sport capabilities").

Hand-written to match `Athlete` in `app/db/models.py`. One NOT NULL JSON array column (JSONB on
Postgres) with server default `'[]'`, so every existing athlete gets `secondary_sports = []`
and keeps `primary_sport` as it is (`tennis` for everyone who signed up before Phase 7; AC7.4).
`primary_sport` itself does not change: it was already NOT NULL; only the API stopped
defaulting it.

Downgrade drops the column (the secondary sports are a preference the athlete can re-enter;
no load estimate or session depends on them). Never edit once applied; add a new revision
instead.

Revision ID: 0020
Revises: 0019
Create Date: 2026-10-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "athletes",
        sa.Column(
            "secondary_sports",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )


def downgrade() -> None:
    op.drop_column("athletes", "secondary_sports")
