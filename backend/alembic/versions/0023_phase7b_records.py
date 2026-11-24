"""Phase 7b T3: the shared record, restriction-summary recipients and the audit trail
(docs/DATA_MODEL.md "Phase 7b: organizations, teams and the shared record", docs/API.md
"Records (Phase 7b)").

Hand-written to match `Record`, `RestrictionSummaryRecipient`, `AuditEvent` and
`AccessLogEntry` in `app/db/models.py`.

- `records`: lineage_id (indexed), version (unique per lineage), athlete_id (CASCADE), team_id?
  (RESTRICT, indexed), record_type, status, event_at, author_user_id? (SET NULL, indexed),
  approved_by_user_id? (SET NULL), approved_at?, superseded_at?, archived_at?, source,
  confidence, payload (JSONB); index (athlete_id, record_type, status).
- `restriction_summary_recipients`: record_id (CASCADE), athlete_id (CASCADE, indexed),
  recipient_user_id (CASCADE, indexed); unique (record_id, recipient_user_id).
- `audit_events`: actor_user_id? (SET NULL), subject_athlete_id? (CASCADE), team_id? (SET
  NULL), action, outcome, reason?, object_type, object_id? (no FK), endpoint?; indexes
  (subject_athlete_id, created_at), (actor_user_id, created_at).
- `access_log.category` widens from String 16 to String 32: `restriction_summary` has 19
  characters (a latent Postgres error found in T2b: the first allowed summary read would have
  failed on insert).

Downgrade drops the three tables (every record version, every summary recipient and the whole
audit history: take a copy first), then deletes the `access_log` rows whose category does not fit
String 16 (only `restriction_summary` reads, which refer to the summaries just dropped) and
narrows the column back. Never edit once applied; add a new revision instead.

Revision ID: 0023
Revises: 0022
Create Date: 2026-10-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "records",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("lineage_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "athlete_id",
            sa.Uuid(),
            sa.ForeignKey("athletes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "team_id", sa.Uuid(), sa.ForeignKey("teams.id", ondelete="RESTRICT"), nullable=True
        ),
        sa.Column("record_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("event_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "author_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "approved_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column(
            "payload",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
        ),
        *_timestamps(),
        sa.UniqueConstraint("lineage_id", "version", name="uq_records_lineage_id_version"),
    )
    op.create_index("ix_records_lineage_id", "records", ["lineage_id"])
    op.create_index("ix_records_team_id", "records", ["team_id"])
    op.create_index("ix_records_author_user_id", "records", ["author_user_id"])
    op.create_index(
        "ix_records_athlete_id_record_type_status",
        "records",
        ["athlete_id", "record_type", "status"],
    )

    op.create_table(
        "restriction_summary_recipients",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "record_id",
            sa.Uuid(),
            sa.ForeignKey("records.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "athlete_id",
            sa.Uuid(),
            sa.ForeignKey("athletes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "recipient_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        *_timestamps(),
        sa.UniqueConstraint(
            "record_id", "recipient_user_id", name="uq_restriction_summary_recipients_record_user"
        ),
    )
    op.create_index(
        "ix_restriction_summary_recipients_athlete_id",
        "restriction_summary_recipients",
        ["athlete_id"],
    )
    op.create_index(
        "ix_restriction_summary_recipients_recipient_user_id",
        "restriction_summary_recipients",
        ["recipient_user_id"],
    )

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "actor_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "subject_athlete_id",
            sa.Uuid(),
            sa.ForeignKey("athletes.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "team_id", sa.Uuid(), sa.ForeignKey("teams.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("outcome", sa.String(length=16), nullable=False),
        sa.Column("reason", sa.String(length=40), nullable=True),
        sa.Column("object_type", sa.String(length=24), nullable=False),
        sa.Column("object_id", sa.Uuid(), nullable=True),
        sa.Column("endpoint", sa.String(length=120), nullable=True),
        *_timestamps(),
    )
    op.create_index(
        "ix_audit_events_subject_athlete_id_created_at",
        "audit_events",
        ["subject_athlete_id", "created_at"],
    )
    op.create_index(
        "ix_audit_events_actor_user_id_created_at",
        "audit_events",
        ["actor_user_id", "created_at"],
    )

    op.alter_column(
        "access_log",
        "category",
        existing_type=sa.String(length=16),
        type_=sa.String(length=32),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.drop_index("ix_audit_events_actor_user_id_created_at", table_name="audit_events")
    op.drop_index("ix_audit_events_subject_athlete_id_created_at", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index(
        "ix_restriction_summary_recipients_recipient_user_id",
        table_name="restriction_summary_recipients",
    )
    op.drop_index(
        "ix_restriction_summary_recipients_athlete_id",
        table_name="restriction_summary_recipients",
    )
    op.drop_table("restriction_summary_recipients")
    op.drop_index("ix_records_athlete_id_record_type_status", table_name="records")
    op.drop_index("ix_records_author_user_id", table_name="records")
    op.drop_index("ix_records_team_id", table_name="records")
    op.drop_index("ix_records_lineage_id", table_name="records")
    op.drop_table("records")
    # Reads of the summaries just dropped: their category does not fit the narrower column.
    op.execute("DELETE FROM access_log WHERE length(category) > 16")
    op.alter_column(
        "access_log",
        "category",
        existing_type=sa.String(length=32),
        type_=sa.String(length=16),
        existing_nullable=False,
    )
