"""Integrations J2: provider connections, OAuth states and the provider-deleted flag on imported
workouts (docs/DATA_MODEL.md "Integrations", docs/INTEGRATIONS.md).

Hand-written to match `ProviderConnection`, `OAuthState` and `WearableWorkout.source_deleted_at`
in `app/db/models.py`. Both new tables carry `id`, `created_at`, `updated_at` and an owner
`athlete_id` (ON DELETE CASCADE: they go with the athlete). Tokens are stored only as
ciphertext (`access_token_enc`, `refresh_token_enc`). `provider_connections` is unique per
(athlete_id, provider), and (provider, external_user_id) is unique among `active` rows (a partial
unique index), so one provider account cannot feed two Zamor accounts at once.
`oauth_states.state_hash` is unique (the SHA-256 of the state; the state itself is never stored).

Downgrade drops both tables (every connection and its encrypted tokens: revoke at the providers
first if the tokens still matter) and the `source_deleted_at` column. Never edit once applied;
add a new revision instead.

Revision ID: 0016
Revises: 0015
Create Date: 2026-10-12
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ACTIVE_ACCOUNT_INDEX = "uq_provider_connections_provider_external_user_id_active"


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def _athlete(table: str) -> sa.Column[object]:
    return sa.Column(
        "athlete_id",
        sa.Uuid(),
        sa.ForeignKey("athletes.id", ondelete="CASCADE", name=f"fk_{table}_athlete_id_athletes"),
        nullable=False,
    )


def upgrade() -> None:
    op.add_column(
        "wearable_workouts",
        sa.Column("source_deleted_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "provider_connections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _athlete("provider_connections"),
        sa.Column("provider", sa.String(length=16), nullable=False),
        sa.Column("external_user_id", sa.String(length=64), nullable=False),
        sa.Column("access_token_enc", sa.Text(), nullable=True),
        sa.Column("refresh_token_enc", sa.Text(), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scopes", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("connected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=32), nullable=True),
        sa.Column("auth_failures", sa.Integer(), nullable=False, server_default=sa.text("0")),
        *_timestamps(),
        sa.UniqueConstraint(
            "athlete_id", "provider", name="uq_provider_connections_athlete_id_provider"
        ),
    )
    op.create_index("ix_provider_connections_athlete_id", "provider_connections", ["athlete_id"])
    op.create_index(
        ACTIVE_ACCOUNT_INDEX,
        "provider_connections",
        ["provider", "external_user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
        sqlite_where=sa.text("status = 'active'"),
    )

    op.create_table(
        "oauth_states",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        _athlete("oauth_states"),
        sa.Column("provider", sa.String(length=16), nullable=False),
        sa.Column("code_verifier_enc", sa.Text(), nullable=True),
        sa.Column("redirect_after", sa.String(length=80), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("state_hash", name="uq_oauth_states_state_hash"),
    )
    op.create_index("ix_oauth_states_athlete_id", "oauth_states", ["athlete_id"])
    op.create_index("ix_oauth_states_expires_at", "oauth_states", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_oauth_states_expires_at", table_name="oauth_states")
    op.drop_index("ix_oauth_states_athlete_id", table_name="oauth_states")
    op.drop_table("oauth_states")
    op.drop_index(ACTIVE_ACCOUNT_INDEX, table_name="provider_connections")
    op.drop_index("ix_provider_connections_athlete_id", table_name="provider_connections")
    op.drop_table("provider_connections")
    op.drop_column("wearable_workouts", "source_deleted_at")
