"""Phase 7b review: `audit_events.seq` and `memberships.user_id` ON DELETE SET NULL
(docs/DATA_MODEL.md "Phase 7b").

Hand-written to match `AuditEvent.seq` and `Membership.user_id` in `app/db/models.py`.

- `audit_events.seq` BIGINT NOT NULL: insertion order. Rows written in one request share
  `created_at`, and `id` is random, so reads of the trail order by (`created_at`, `seq`). Backed
  by the sequence `audit_events_seq` (owned by the column, also the column's server default, so
  a raw insert gets a value); existing rows are numbered in (`created_at`, `id`) order, which is
  the order they were read in before. The application asks the sequence for each value
  (`app.db.models.next_audit_seq`); on SQLite (tests only, schema from the ORM) it counts.
- `memberships.user_id` foreign key: CASCADE -> SET NULL. Account deletion deletes the
  person's open memberships and invitations itself and anonymises their ended ones (NULL
  `user_id`), so an athlete's transition report and the `team` label of the grants that end
  revoked survive the deletion of the member's account.

Downgrade drops the column and the sequence (ordering falls back to `created_at`, `id`) and
restores CASCADE; memberships already anonymised keep `user_id` NULL (valid under CASCADE too).
Never edit once applied; add a new revision instead.

Revision ID: 0025
Revises: 0024
Create Date: 2026-11-24
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEQUENCE = "audit_events_seq"


def _membership_user_fk() -> str | None:
    """The name of the `memberships.user_id -> users.id` foreign key (0021 left it unnamed)."""
    inspector = sa.inspect(op.get_bind())
    for fk in inspector.get_foreign_keys("memberships"):
        if fk["constrained_columns"] == ["user_id"] and fk["referred_table"] == "users":
            return str(fk["name"]) if fk["name"] else None
    return None


def _replace_membership_user_fk(ondelete: str) -> None:
    name = _membership_user_fk()
    with op.batch_alter_table("memberships") as batch:
        if name is not None:
            batch.drop_constraint(name, type_="foreignkey")
        batch.create_foreign_key(
            "memberships_user_id_fkey", "users", ["user_id"], ["id"], ondelete=ondelete
        )


def upgrade() -> None:
    bind = op.get_bind()
    postgres = bind.dialect.name == "postgresql"
    if postgres:
        op.execute(sa.text(f"CREATE SEQUENCE {SEQUENCE}"))
    op.add_column("audit_events", sa.Column("seq", sa.BigInteger(), nullable=True))
    op.execute(
        sa.text(
            "UPDATE audit_events SET seq = numbered.n FROM ("
            "SELECT id, row_number() OVER (ORDER BY created_at, id) AS n FROM audit_events"
            ") AS numbered WHERE audit_events.id = numbered.id"
        )
    )
    if postgres:
        op.execute(
            sa.text(
                f"SELECT setval('{SEQUENCE}', COALESCE((SELECT MAX(seq) FROM audit_events), 0) "
                "+ 1, false)"
            )
        )
        op.execute(sa.text(f"ALTER SEQUENCE {SEQUENCE} OWNED BY audit_events.seq"))
        op.execute(
            sa.text(f"ALTER TABLE audit_events ALTER COLUMN seq SET DEFAULT nextval('{SEQUENCE}')")
        )
    with op.batch_alter_table("audit_events") as batch:
        batch.alter_column("seq", existing_type=sa.BigInteger(), nullable=False)
    _replace_membership_user_fk("SET NULL")


def downgrade() -> None:
    _replace_membership_user_fk("CASCADE")
    with op.batch_alter_table("audit_events") as batch:
        batch.drop_column("seq")
    if op.get_bind().dialect.name == "postgresql":
        op.execute(sa.text(f"DROP SEQUENCE IF EXISTS {SEQUENCE}"))
