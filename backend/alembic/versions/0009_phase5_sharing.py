"""Phase 5 T1 (permission core): the `grants`, `guardian_invites`, `guardian_links` and
`access_log` tables (docs/DATA_MODEL.md "Phase 5").

Hand-written to match `Grant`, `GuardianInvite`, `GuardianLink` and `AccessLogEntry` in
`app/db/models.py`. All four carry `id`, `created_at`, `updated_at`; every athlete reference
(`owner_athlete_id`, `minor_athlete_id`) is ON DELETE CASCADE; user references are CASCADE for
the grantee, the creator and the guardian of a link, SET NULL for the approver, the revoker, the
invite's redeemer and the access log's viewer (so the owner keeps the record); the access log's
`grant_id` is SET NULL. `guardian_invites.code_hash` (HMAC-SHA256 of the code, never the code)
is unique. No table holds digital-age-of-consent values: `app/core/consent.py` is a static
module staged for a later phase and not used by this migration or the API yet.

Downgrade drops the four tables, and with them every grant, guardian link, open invite and the
whole access log ("who viewed what"): sharing stops entirely and the audit history is lost, so
take a copy first. Never edit once applied; add a new revision instead.

Revision ID: 0009
Revises: 0008
Create Date: 2026-10-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _json() -> sa.types.TypeEngine[object]:
    return sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def _fk(table: str, column: str, target: str, ondelete: str) -> sa.ForeignKey:
    target_table = target.split(".")[0]
    return sa.ForeignKey(target, ondelete=ondelete, name=f"fk_{table}_{column}_{target_table}")


def upgrade() -> None:
    op.create_table(
        "grants",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "owner_athlete_id",
            sa.Uuid(),
            _fk("grants", "owner_athlete_id", "athletes.id", "CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "grantee_user_id",
            sa.Uuid(),
            _fk("grants", "grantee_user_id", "users.id", "CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("categories", _json(), nullable=False),
        sa.Column("purpose", sa.String(length=120), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("digest", sa.Boolean(), nullable=False),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(),
            _fk("grants", "created_by_user_id", "users.id", "CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "guardian_approved_by_user_id",
            sa.Uuid(),
            _fk("grants", "guardian_approved_by_user_id", "users.id", "SET NULL"),
            nullable=True,
        ),
        sa.Column("guardian_approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "revoked_by_user_id",
            sa.Uuid(),
            _fk("grants", "revoked_by_user_id", "users.id", "SET NULL"),
            nullable=True,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_grants_owner_athlete_id", "grants", ["owner_athlete_id"])
    op.create_index("ix_grants_grantee_user_id_status", "grants", ["grantee_user_id", "status"])

    op.create_table(
        "guardian_invites",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "minor_athlete_id",
            sa.Uuid(),
            _fk("guardian_invites", "minor_athlete_id", "athletes.id", "CASCADE"),
            nullable=False,
        ),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "redeemed_by_user_id",
            sa.Uuid(),
            _fk("guardian_invites", "redeemed_by_user_id", "users.id", "SET NULL"),
            nullable=True,
        ),
        sa.Column("redeemed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("code_hash", name="uq_guardian_invites_code_hash"),
    )
    op.create_index(
        "ix_guardian_invites_minor_athlete_id", "guardian_invites", ["minor_athlete_id"]
    )

    op.create_table(
        "guardian_links",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "guardian_user_id",
            sa.Uuid(),
            _fk("guardian_links", "guardian_user_id", "users.id", "CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "minor_athlete_id",
            sa.Uuid(),
            _fk("guardian_links", "minor_athlete_id", "athletes.id", "CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("active_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_reason", sa.String(length=32), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_guardian_links_guardian_user_id", "guardian_links", ["guardian_user_id"])
    op.create_index("ix_guardian_links_minor_athlete_id", "guardian_links", ["minor_athlete_id"])

    op.create_table(
        "access_log",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "owner_athlete_id",
            sa.Uuid(),
            _fk("access_log", "owner_athlete_id", "athletes.id", "CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "viewer_user_id",
            sa.Uuid(),
            _fk("access_log", "viewer_user_id", "users.id", "SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "grant_id",
            sa.Uuid(),
            _fk("access_log", "grant_id", "grants.id", "SET NULL"),
            nullable=True,
        ),
        sa.Column("category", sa.String(length=16), nullable=False),
        sa.Column("endpoint", sa.String(length=120), nullable=False),
        *_timestamps(),
    )
    op.create_index(
        "ix_access_log_owner_athlete_id_created_at",
        "access_log",
        ["owner_athlete_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_access_log_owner_athlete_id_created_at", table_name="access_log")
    op.drop_table("access_log")
    op.drop_index("ix_guardian_links_minor_athlete_id", table_name="guardian_links")
    op.drop_index("ix_guardian_links_guardian_user_id", table_name="guardian_links")
    op.drop_table("guardian_links")
    op.drop_index("ix_guardian_invites_minor_athlete_id", table_name="guardian_invites")
    op.drop_table("guardian_invites")
    op.drop_index("ix_grants_grantee_user_id_status", table_name="grants")
    op.drop_index("ix_grants_owner_athlete_id", table_name="grants")
    op.drop_table("grants")
