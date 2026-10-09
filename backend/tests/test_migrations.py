"""Alembic migrations against a real Postgres (ADR 0002). Run with `make test-db`.

These tests are excluded from `make test` (`-m 'not postgres'`) and FAIL, rather than skip,
when DATABASE_URL does not point at Postgres, so a misconfigured `make test-db` is loud.
"""

import uuid
from datetime import UTC, date, datetime
from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

from alembic import command
from app.db.base import Base
from app.db.models import Activity, Athlete, TrainingSession, User
from tests.conftest import BACKEND_DIR, POSTGRES_URL_FROM_ENV

pytestmark = pytest.mark.postgres

PHASE1_TABLES = {"users", "athletes", "sessions", "activities", "parse_runs", "corrections"}


@pytest.fixture()
def postgres_url() -> str:
    url = POSTGRES_URL_FROM_ENV
    if not url or not url.startswith("postgresql"):
        pytest.fail("make test-db needs DATABASE_URL pointing at Postgres")
    return url


def alembic_config(url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def _tables(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def _schema_drift(url: str) -> list[Any]:
    """What autogenerate would emit for the migrated database against `Base.metadata`.
    Empty means the hand-written migrations and the ORM models agree (columns, types,
    nullability, indexes, constraints)."""
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            context = MigrationContext.configure(conn, opts={"compare_type": True})
            return list(compare_metadata(context, Base.metadata))
    finally:
        engine.dispose()


def test_migrations_upgrade_downgrade_and_round_trip(postgres_url: str) -> None:
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")  # clean slate even after a previously failed run
    try:
        command.upgrade(cfg, "head")
        assert _tables(postgres_url) >= PHASE1_TABLES
        assert _schema_drift(postgres_url) == []  # migrations match the ORM models

        command.downgrade(cfg, "base")
        assert _tables(postgres_url) - {"alembic_version"} == set()

        command.upgrade(cfg, "head")
        assert _tables(postgres_url) >= PHASE1_TABLES
        assert _schema_drift(postgres_url) == []

        engine = create_engine(postgres_url)
        try:
            now = datetime.now(UTC)
            with Session(engine) as db:
                user = User(email="mig@example.com", password_hash="$argon2id$stub", is_active=True)
                athlete = Athlete(
                    user=user,
                    display_name="Mig",
                    date_of_birth=date(2000, 1, 1),
                    is_minor=False,
                    primary_sport="tennis",
                    handedness=None,
                    timezone="UTC",
                    units="metric",
                )
                session = TrainingSession(
                    session_date=date(2026, 9, 28),
                    sport="tennis",
                    original_text="90 min on clay",
                    overall_confidence=0.8,
                    source="reported",
                )
                db.add(user)
                db.add(athlete)
                db.flush()
                session.athlete_id = athlete.id
                session.activities.append(
                    Activity(
                        position=0,
                        name_raw="side to side drills",
                        canonical_id="tennis_side_to_side_drill",
                        kind="sport_drill",
                        duration_min=60,
                        confidence=0.7,
                        source="reported",
                        assumptions=["Assumed the drills filled most of the session."],
                    )
                )
                db.add(session)
                db.commit()
                session_id = session.id
                athlete_id = athlete.id

            with Session(engine) as db:
                stored = db.get(TrainingSession, session_id)
                assert stored is not None
                assert stored.athlete_id == athlete_id
                assert stored.created_at.tzinfo is not None and stored.created_at >= now
                assert [a.assumptions for a in stored.activities] == [
                    ["Assumed the drills filled most of the session."]
                ]
                assert isinstance(stored.activities[0].id, uuid.UUID)

            with engine.connect() as conn:
                jsonb = conn.execute(
                    text(
                        "select data_type from information_schema.columns "
                        "where table_name = 'activities' and column_name = 'assumptions'"
                    )
                ).scalar_one()
                assert jsonb == "jsonb"
                # ON DELETE CASCADE from sessions to activities is enforced by Postgres.
                conn.execute(text("delete from sessions where id = :id"), {"id": session_id})
                conn.commit()
                remaining = conn.execute(select(Activity.id)).all()
                assert remaining == []
        finally:
            engine.dispose()
    finally:
        command.downgrade(cfg, "base")
