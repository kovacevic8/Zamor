"""Phase 7b T2b: room for the new roles `nutritionist`, `sport_psychologist`, `athletic_trainer`
(docs/DATA_MODEL.md "Phase 7b: organizations, teams and the shared record").

`grants.role` and `memberships.role` widen from String 16 to String 32: `sport_psychologist`
has 18 characters. No new table or column; the new categories (`nutrition`, `mental_health`)
live in the existing JSON `grants.categories` list.

Downgrade (0021 code knows none of the new roles or categories): first every grant that is not
already terminal and has a new role or names `nutrition` / `mental_health` is set to stored
`revoked` (`revoked_at` kept if set, else now), so a downgrade only ever narrows sharing; then a
`sport_psychologist` grant role becomes `sport_psych` (still unknown to 0021 code, so inactive
everywhere and listed as `revoked`); then every membership or team invitation in a new role is
deleted (0021 code cannot read such a row; `grants.ended_by_membership_id` is SET NULL); then
both columns narrow back to String 16. Never edit once applied; add a new revision instead.

Revision ID: 0022
Revises: 0021
Create Date: 2026-10-28
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_ROLES = "('nutritionist', 'sport_psychologist', 'athletic_trainer')"


def upgrade() -> None:
    for table in ("grants", "memberships"):
        op.alter_column(
            table,
            "role",
            existing_type=sa.String(length=16),
            type_=sa.String(length=32),
            existing_nullable=False,
        )


def downgrade() -> None:
    op.execute(
        "UPDATE grants SET status = 'revoked', "
        "revoked_at = COALESCE(revoked_at, CURRENT_TIMESTAMP), updated_at = CURRENT_TIMESTAMP "
        "WHERE status NOT IN ('revoked', 'declined') AND ("
        f"role IN {NEW_ROLES} "
        "OR CAST(categories AS jsonb) @> CAST('[\"nutrition\"]' AS jsonb) "
        "OR CAST(categories AS jsonb) @> CAST('[\"mental_health\"]' AS jsonb))"
    )
    op.execute("UPDATE grants SET role = 'sport_psych' WHERE role = 'sport_psychologist'")
    op.execute(f"DELETE FROM memberships WHERE role IN {NEW_ROLES}")
    for table in ("grants", "memberships"):
        op.alter_column(
            table,
            "role",
            existing_type=sa.String(length=32),
            type_=sa.String(length=16),
            existing_nullable=False,
        )
