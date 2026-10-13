"""Launch final L3: grant acceptance and neutral grant creation (docs/DATA_MODEL.md "Phase 5",
docs/API.md "Sharing (Phase 5)").

Hand-written to match `Grant` in `app/db/models.py`.

- `grants.grantee_user_id` becomes nullable: an invitation to an email with no (verified)
  account waits with `grantee_user_id` NULL and is attached when such an account exists.
- `grants.grantee_email_hash` (String 64, indexed): keyed HMAC-SHA256 of the typed email, never
  the email itself. NULL for every grant made before this revision (the key is not available to
  migrations, and those grants are already addressed to an account).
- `grants.grantee_email_hint` (String 320): the typed email masked, for the owner's own list.
- `grants.accepted_at`, `grants.declined_at`.
- New stored statuses `pending_acceptance` and `declined` (the column is an unconstrained
  String 24; no DDL needed).

Backfill: every existing grant was live without acceptance before this revision, so each one is
treated as accepted: `accepted_at = created_at`. Statuses are unchanged.

Downgrade: grants that cannot exist in the old schema are removed or closed first. Invitations
never attached to an account (`grantee_user_id` NULL) are deleted (they never allowed a read, so
no access-log row points at them); attached grants still `pending_acceptance` or `declined` become
`revoked` (`revoked_at` = now, `revoked_by_user_id` NULL), so nothing that was not accepted can go
live under the old code. Then the four columns are dropped and `grantee_user_id` is NOT NULL
again. Never edit once applied; add a new revision instead.

Revision ID: 0018
Revises: 0017
Create Date: 2026-10-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("grants", "grantee_user_id", existing_type=sa.Uuid(), nullable=True)
    op.add_column("grants", sa.Column("grantee_email_hash", sa.String(length=64), nullable=True))
    op.add_column("grants", sa.Column("grantee_email_hint", sa.String(length=320), nullable=True))
    op.add_column("grants", sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("grants", sa.Column("declined_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_grants_grantee_email_hash", "grants", ["grantee_email_hash"])
    op.execute("UPDATE grants SET accepted_at = created_at WHERE accepted_at IS NULL")


def downgrade() -> None:
    op.execute("DELETE FROM grants WHERE grantee_user_id IS NULL")
    op.execute(
        "UPDATE grants SET status = 'revoked', revoked_at = CURRENT_TIMESTAMP, "
        "updated_at = CURRENT_TIMESTAMP WHERE status IN ('pending_acceptance', 'declined')"
    )
    op.drop_index("ix_grants_grantee_email_hash", table_name="grants")
    op.drop_column("grants", "declined_at")
    op.drop_column("grants", "accepted_at")
    op.drop_column("grants", "grantee_email_hint")
    op.drop_column("grants", "grantee_email_hash")
    op.alter_column("grants", "grantee_user_id", existing_type=sa.Uuid(), nullable=False)
