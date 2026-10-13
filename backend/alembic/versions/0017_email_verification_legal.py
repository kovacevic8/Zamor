"""Launch final L1: email verification, emailed link tokens and legal acceptance
(docs/DATA_MODEL.md "users", "auth_tokens").

Hand-written to match `User` and `AuthToken` in `app/db/models.py`.

- `users.email_verified_at` (nullable): existing accounts stay NULL, so every account created
  before this revision is unverified until its owner confirms the address (launch-final
  default 2).
- `users.terms_accepted_at`, `users.terms_version`, `users.privacy_version` (nullable): set at
  signup from now on; NULL for existing accounts.
- `auth_tokens`: single-use emailed link tokens, stored only as a SHA-256 hash (unique), owned by
  `user_id` (ON DELETE CASCADE: they go with the account).

Downgrade drops `auth_tokens` (outstanding links stop working) and the four `users` columns
(verification and acceptance records are lost). Never edit once applied; add a new revision.

Revision ID: 0017
Revises: 0016
Create Date: 2026-10-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "users", sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("users", sa.Column("terms_version", sa.String(length=16), nullable=True))
    op.add_column("users", sa.Column("privacy_version", sa.String(length=16), nullable=True))

    op.create_table(
        "auth_tokens",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="fk_auth_tokens_user_id_users"),
            nullable=False,
        ),
        sa.Column("purpose", sa.String(length=16), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("new_email", sa.String(length=320), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("token_hash", name="uq_auth_tokens_token_hash"),
    )
    op.create_index("ix_auth_tokens_user_id_purpose", "auth_tokens", ["user_id", "purpose"])
    op.create_index("ix_auth_tokens_expires_at", "auth_tokens", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_auth_tokens_expires_at", table_name="auth_tokens")
    op.drop_index("ix_auth_tokens_user_id_purpose", table_name="auth_tokens")
    op.drop_table("auth_tokens")
    op.drop_column("users", "privacy_version")
    op.drop_column("users", "terms_version")
    op.drop_column("users", "terms_accepted_at")
    op.drop_column("users", "email_verified_at")
