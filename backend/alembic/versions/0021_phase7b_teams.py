"""Phase 7b: organizations, teams, seasons, memberships and team-scoped grants
(docs/DATA_MODEL.md "Phase 7b: organizations, teams and the shared record", docs/API.md
"Organizations and teams (Phase 7b)").

Hand-written to match `Organization`, `Team`, `Season`, `Membership` and `Grant` in
`app/db/models.py`.

- `organizations`: name, created_by_user_id? (SET NULL, indexed).
- `teams`: organization_id (RESTRICT, indexed), name, archived_at?.
- `seasons`: team_id (CASCADE, indexed), name, starts_on, ends_on.
- `memberships`: organization_id (RESTRICT), team_id? (RESTRICT), user_id? (CASCADE), role,
  status, ended_reason?, invite_email_hash? (indexed), invite_email_hint?,
  invited_by_user_id? (SET NULL), invite_expires_at?, accepted_at?, valid_from?, valid_to?,
  ended_by_user_id? (SET NULL); indexes (team_id, status), (user_id, status),
  (organization_id, role) and two partial unique indexes over rows whose stored status is not
  `ended`: (team_id, user_id) and (team_id, invite_email_hash).
- `grants.team_id?` (FK teams RESTRICT) and `grants.ended_by_membership_id?` (FK memberships
  SET NULL), index (team_id, status).

Downgrade: every grant with a `team_id` that is not already terminal is first set to stored
`revoked` (`revoked_at` = now), because dropping the column must never widen a team-scoped grant
into a personal one. Then both grant columns and the four tables go (every organization, team,
season, membership and invitation). Grants with role `clinician` or the new categories need no
change: pre-7b code reads an unknown role as `revoked` and drops unknown categories. Never edit
once applied; add a new revision instead.

Revision ID: 0021
Revises: 0020
Create Date: 2026-10-28
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OPEN = sa.text("status <> 'ended'")


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_timestamps(),
    )
    op.create_index("ix_organizations_created_by_user_id", "organizations", ["created_by_user_id"])

    op.create_table(
        "teams",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_teams_organization_id", "teams", ["organization_id"])

    op.create_table(
        "seasons",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "team_id", sa.Uuid(), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_seasons_team_id", "seasons", ["team_id"])

    op.create_table(
        "memberships",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "team_id", sa.Uuid(), sa.ForeignKey("teams.id", ondelete="RESTRICT"), nullable=True
        ),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True
        ),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("ended_reason", sa.String(length=16), nullable=True),
        sa.Column("invite_email_hash", sa.String(length=64), nullable=True),
        sa.Column("invite_email_hint", sa.String(length=320), nullable=True),
        sa.Column(
            "invited_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("invite_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "ended_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_timestamps(),
    )
    op.create_index("ix_memberships_team_id_status", "memberships", ["team_id", "status"])
    op.create_index("ix_memberships_user_id_status", "memberships", ["user_id", "status"])
    op.create_index(
        "ix_memberships_organization_id_role", "memberships", ["organization_id", "role"]
    )
    op.create_index("ix_memberships_invite_email_hash", "memberships", ["invite_email_hash"])
    op.create_index(
        "ux_memberships_team_user_open",
        "memberships",
        ["team_id", "user_id"],
        unique=True,
        postgresql_where=OPEN,
        sqlite_where=OPEN,
    )
    op.create_index(
        "ux_memberships_team_invite_open",
        "memberships",
        ["team_id", "invite_email_hash"],
        unique=True,
        postgresql_where=OPEN,
        sqlite_where=OPEN,
    )

    op.add_column(
        "grants",
        sa.Column(
            "team_id", sa.Uuid(), sa.ForeignKey("teams.id", ondelete="RESTRICT"), nullable=True
        ),
    )
    op.add_column(
        "grants",
        sa.Column(
            "ended_by_membership_id",
            sa.Uuid(),
            sa.ForeignKey("memberships.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_grants_team_id_status", "grants", ["team_id", "status"])


def downgrade() -> None:
    # First: never let a team-scoped grant become a personal one when the column goes.
    op.execute(
        "UPDATE grants SET status = 'revoked', revoked_at = CURRENT_TIMESTAMP, "
        "updated_at = CURRENT_TIMESTAMP "
        "WHERE team_id IS NOT NULL AND status NOT IN ('revoked', 'declined')"
    )
    op.drop_index("ix_grants_team_id_status", table_name="grants")
    with op.batch_alter_table("grants") as batch:
        batch.drop_column("ended_by_membership_id")
        batch.drop_column("team_id")
    op.drop_index("ux_memberships_team_invite_open", table_name="memberships")
    op.drop_index("ux_memberships_team_user_open", table_name="memberships")
    op.drop_index("ix_memberships_invite_email_hash", table_name="memberships")
    op.drop_index("ix_memberships_organization_id_role", table_name="memberships")
    op.drop_index("ix_memberships_user_id_status", table_name="memberships")
    op.drop_index("ix_memberships_team_id_status", table_name="memberships")
    op.drop_table("memberships")
    op.drop_index("ix_seasons_team_id", table_name="seasons")
    op.drop_table("seasons")
    op.drop_index("ix_teams_organization_id", table_name="teams")
    op.drop_table("teams")
    op.drop_index("ix_organizations_created_by_user_id", table_name="organizations")
    op.drop_table("organizations")
