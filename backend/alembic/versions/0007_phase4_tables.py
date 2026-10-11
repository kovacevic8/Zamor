"""Phase 4 (tennis depth): session weather context and the `tournaments`, `matches`,
`equipment` and `equipment_events` tables (docs/DATA_MODEL.md "Phase 4").

Hand-written to match `TrainingSession`, `Tournament`, `Match`, `Equipment` and
`EquipmentEvent` in `app/db/models.py`. `sessions` gains three nullable context columns
(`temperature_band`, `humidity_band`, `indoor`; no backfill). Every new table is athlete-owned
(`athlete_id` ON DELETE CASCADE) with `created_at` / `updated_at`; `matches.session_id` and
`equipment_events.equipment_id` cascade, `matches.tournament_id` is SET NULL. The downgrade drops
the four tables and the three columns, and with them every match, tournament, equipment item and
event and each session's weather context (the athlete's own record: take a copy first). Never
edit once applied; add a new revision instead.

Revision ID: 0007
Revises: 0006
Create Date: 2026-10-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _json() -> sa.types.TypeEngine[object]:
    return sa.JSON(none_as_null=True).with_variant(
        postgresql.JSONB(none_as_null=True), "postgresql"
    )


def _athlete_fk(table: str) -> sa.ForeignKey:
    return sa.ForeignKey("athletes.id", ondelete="CASCADE", name=f"fk_{table}_athlete_id_athletes")


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.add_column("sessions", sa.Column("temperature_band", sa.String(length=16), nullable=True))
    op.add_column("sessions", sa.Column("humidity_band", sa.String(length=16), nullable=True))
    op.add_column("sessions", sa.Column("indoor", sa.Boolean(), nullable=True))

    op.create_table(
        "tournaments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("athlete_id", sa.Uuid(), _athlete_fk("tournaments"), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("surface", sa.String(length=32), nullable=True),
        sa.Column("location", sa.String(length=120), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_tournaments_athlete_id", "tournaments", ["athlete_id"])

    op.create_table(
        "matches",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("athlete_id", sa.Uuid(), _athlete_fk("matches"), nullable=False),
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey("sessions.id", ondelete="CASCADE", name="fk_matches_session_id_sessions"),
            nullable=False,
        ),
        sa.Column(
            "tournament_id",
            sa.Uuid(),
            sa.ForeignKey(
                "tournaments.id",
                ondelete="SET NULL",
                name="fk_matches_tournament_id_tournaments",
            ),
            nullable=True,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("opponent_level", sa.String(length=40), nullable=True),
        sa.Column("score", sa.String(length=60), nullable=False),
        sa.Column("result", sa.String(length=16), nullable=False),
        sa.Column("surface", sa.String(length=32), nullable=True),
        sa.Column("self_rating", sa.SmallInteger(), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("session_id", "position", name="uq_matches_session_id_position"),
    )
    op.create_index("ix_matches_athlete_id", "matches", ["athlete_id"])
    op.create_index("ix_matches_session_id", "matches", ["session_id"])
    op.create_index("ix_matches_tournament_id", "matches", ["tournament_id"])

    op.create_table(
        "equipment",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("athlete_id", sa.Uuid(), _athlete_fk("equipment"), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("details", _json(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_equipment_athlete_id", "equipment", ["athlete_id"])

    op.create_table(
        "equipment_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("athlete_id", sa.Uuid(), _athlete_fk("equipment_events"), nullable=False),
        sa.Column(
            "equipment_id",
            sa.Uuid(),
            sa.ForeignKey(
                "equipment.id",
                ondelete="CASCADE",
                name="fk_equipment_events_equipment_id_equipment",
            ),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("note", sa.String(length=300), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_equipment_events_athlete_id", "equipment_events", ["athlete_id"])
    op.create_index(
        "ix_equipment_events_equipment_id_date", "equipment_events", ["equipment_id", "date"]
    )


def downgrade() -> None:
    op.drop_index("ix_equipment_events_equipment_id_date", table_name="equipment_events")
    op.drop_index("ix_equipment_events_athlete_id", table_name="equipment_events")
    op.drop_table("equipment_events")
    op.drop_index("ix_equipment_athlete_id", table_name="equipment")
    op.drop_table("equipment")
    op.drop_index("ix_matches_tournament_id", table_name="matches")
    op.drop_index("ix_matches_session_id", table_name="matches")
    op.drop_index("ix_matches_athlete_id", table_name="matches")
    op.drop_table("matches")
    op.drop_index("ix_tournaments_athlete_id", table_name="tournaments")
    op.drop_table("tournaments")
    op.drop_column("sessions", "indoor")
    op.drop_column("sessions", "humidity_band")
    op.drop_column("sessions", "temperature_band")
