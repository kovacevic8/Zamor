"""Phase 7b T5: `users.primary_use` (docs/DATA_MODEL.md "users", docs/API.md
"POST /auth/signup").

Hand-written to match `User.primary_use` in `app/db/models.py`. One NOT NULL String(16) column
with server default `'athlete'`, so every existing account becomes `athlete` (the home it
already had). The value only picks the home screen; it grants no access to anyone's data.

Downgrade drops the column (a home-screen preference the person can choose again; no load
estimate, grant or session depends on it). Never edit once applied; add a new revision instead.

Revision ID: 0024
Revises: 0023
Create Date: 2026-11-24
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "primary_use",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'athlete'"),
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "primary_use")
