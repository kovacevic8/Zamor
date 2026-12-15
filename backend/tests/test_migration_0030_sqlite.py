"""Migration 0030 (session, match and profile fields) on SQLite (docs/DATA_MODEL.md "Session
and profile fields (migration 0030)").

The whole migration chain only runs on Postgres (`test_migrations.py`, `make test-db`); the
development preview is SQLite. This runs 0030's own `upgrade()` and `downgrade()` against a
SQLite database that holds the three tables it touches in their pre-0030 shape, with rows in
them: old rows must survive unchanged with NULL in every new column, the new columns must be
nullable and writable, and the downgrade must put the old shape back and keep the rows.
"""

import datetime as dt
import importlib.util
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import Engine, create_engine, inspect, select, text
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import Athlete, Match, TrainingSession

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"
NEW_COLUMNS: dict[str, set[str]] = {
    "sessions": {
        "start_time",
        "rpe_rated_at",
        "effort_legs",
        "effort_upper_body",
        "effort_breathing",
    },
    "matches": {"format", "games_played", "doubles"},
    "athletes": {"backhand", "max_heart_rate"},
}
STAMP = "2026-12-01 10:00:00.000000"
IDS = {
    name: uuid.UUID(int=index).hex
    for index, name in enumerate(("user", "athlete", "session", "match"), 1)
}

PRE_0030 = [
    "CREATE TABLE users (id CHAR(32) NOT NULL PRIMARY KEY)",
    """CREATE TABLE athletes (
        id CHAR(32) NOT NULL PRIMARY KEY,
        user_id CHAR(32) NOT NULL UNIQUE REFERENCES users (id) ON DELETE CASCADE,
        display_name VARCHAR(80) NOT NULL, date_of_birth DATE NOT NULL,
        is_minor BOOLEAN NOT NULL, primary_sport VARCHAR(32) NOT NULL,
        secondary_sports JSON DEFAULT '[]' NOT NULL, handedness VARCHAR(16),
        timezone VARCHAR(64) NOT NULL, units VARCHAR(16) NOT NULL,
        ai_coach_opt_in BOOLEAN DEFAULT 0 NOT NULL, ai_coach_opt_in_at DATETIME,
        created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL)""",
    "CREATE TABLE parse_runs (id CHAR(32) NOT NULL PRIMARY KEY)",
    "CREATE TABLE tournaments (id CHAR(32) NOT NULL PRIMARY KEY)",
    """CREATE TABLE sessions (
        id CHAR(32) NOT NULL PRIMARY KEY,
        athlete_id CHAR(32) NOT NULL REFERENCES athletes (id) ON DELETE CASCADE,
        session_date DATE NOT NULL, sport VARCHAR(32) NOT NULL, duration_min FLOAT,
        session_rpe FLOAT, surface VARCHAR(32), notes VARCHAR(2000),
        original_text TEXT NOT NULL,
        parse_run_id CHAR(32) REFERENCES parse_runs (id) ON DELETE SET NULL,
        overall_confidence FLOAT NOT NULL, source VARCHAR(16) NOT NULL,
        temperature_band VARCHAR(16), humidity_band VARCHAR(16), indoor BOOLEAN,
        created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL)""",
    "CREATE INDEX ix_sessions_athlete_id ON sessions (athlete_id)",
    "CREATE UNIQUE INDEX uq_sessions_parse_run_id ON sessions (parse_run_id) "
    "WHERE parse_run_id IS NOT NULL",
    """CREATE TABLE matches (
        id CHAR(32) NOT NULL PRIMARY KEY,
        athlete_id CHAR(32) NOT NULL REFERENCES athletes (id) ON DELETE CASCADE,
        session_id CHAR(32) NOT NULL REFERENCES sessions (id) ON DELETE CASCADE,
        tournament_id CHAR(32) REFERENCES tournaments (id) ON DELETE SET NULL,
        position INTEGER NOT NULL, opponent_level VARCHAR(40), score VARCHAR(60),
        result VARCHAR(16) NOT NULL, retired_by VARCHAR(16), surface VARCHAR(32),
        self_rating SMALLINT,
        created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
        CONSTRAINT uq_matches_session_id_position UNIQUE (session_id, position))""",
    "CREATE INDEX ix_matches_session_id ON matches (session_id)",
]


def _migration() -> Any:
    spec = importlib.util.spec_from_file_location(
        "migration_0030", VERSIONS / "0030_session_profile_fields.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(engine: Engine, direction: str) -> None:
    migration = _migration()
    with engine.begin() as conn, Operations.context(MigrationContext.configure(conn)):
        getattr(migration, direction)()


def _columns(engine: Engine, table: str) -> dict[str, Any]:
    return {column["name"]: column for column in inspect(engine).get_columns(table)}


@pytest.fixture()
def engine(tmp_path: Path) -> Iterator[Engine]:
    instance = create_engine(f"sqlite:///{tmp_path / 'pre0030.db'}")
    with instance.begin() as conn:
        for statement in PRE_0030:
            conn.execute(text(statement))
        conn.execute(text("INSERT INTO users (id) VALUES (:id)"), {"id": IDS["user"]})
        conn.execute(
            text(
                "INSERT INTO athletes (id, user_id, display_name, date_of_birth, is_minor, "
                "primary_sport, handedness, timezone, units, created_at, updated_at) VALUES "
                "(:id, :u, 'Ana', '2000-01-01', 0, 'tennis', 'right', 'UTC', 'metric', :t, :t)"
            ),
            {"id": IDS["athlete"], "u": IDS["user"], "t": STAMP},
        )
        conn.execute(
            text(
                "INSERT INTO sessions (id, athlete_id, session_date, sport, duration_min, "
                "session_rpe, original_text, overall_confidence, source, indoor, created_at, "
                "updated_at) VALUES (:id, :a, '2026-11-30', 'tennis', 90, 6, 'old text', 0.8, "
                "'reported', 1, :t, :t)"
            ),
            {"id": IDS["session"], "a": IDS["athlete"], "t": STAMP},
        )
        conn.execute(
            text(
                "INSERT INTO matches (id, athlete_id, session_id, position, score, result, "
                "self_rating, created_at, updated_at) VALUES (:id, :a, :s, 0, '6-4 6-4', "
                "'won', 7, :t, :t)"
            ),
            {"id": IDS["match"], "a": IDS["athlete"], "s": IDS["session"], "t": STAMP},
        )
    try:
        yield instance
    finally:
        instance.dispose()


def test_revision_ids() -> None:
    migration = _migration()
    assert (migration.revision, migration.down_revision) == ("0030", "0029")


def test_the_pre_0030_shape_has_none_of_the_new_columns(engine: Engine) -> None:
    for table, new in NEW_COLUMNS.items():
        assert new.isdisjoint(_columns(engine, table)), table


def test_upgrade_adds_ten_nullable_columns_and_keeps_old_rows(engine: Engine) -> None:
    before = {table: set(_columns(engine, table)) for table in NEW_COLUMNS}
    _run(engine, "upgrade")
    for table, new in NEW_COLUMNS.items():
        columns = _columns(engine, table)
        assert set(columns) == before[table] | new, table
        assert all(columns[name]["nullable"] is True for name in new), table
        assert all(columns[name]["default"] is None for name in new), table

    with engine.begin() as conn:
        session = conn.execute(
            text(
                "SELECT duration_min, session_rpe, original_text, indoor, start_time, "
                "rpe_rated_at, effort_legs, effort_upper_body, effort_breathing FROM sessions"
            )
        ).one()
        # The old rating keeps no rating time: it is not known, and nothing is made up.
        assert tuple(session) == (90, 6, "old text", 1, None, None, None, None, None)
        match = conn.execute(
            text("SELECT score, result, self_rating, format, games_played, doubles FROM matches")
        ).one()
        assert tuple(match) == ("6-4 6-4", "won", 7, None, None, None)
        athlete = conn.execute(
            text("SELECT display_name, handedness, backhand, max_heart_rate FROM athletes")
        ).one()
        assert tuple(athlete) == ("Ana", "right", None, None)


def test_upgraded_tables_match_the_models_and_round_trip_through_the_orm(engine: Engine) -> None:
    _run(engine, "upgrade")
    for table, new in NEW_COLUMNS.items():
        declared = Base.metadata.tables[table]
        migrated = _columns(engine, table)
        assert set(migrated) == {column.name for column in declared.columns}, table
        for name in new:
            assert migrated[name]["nullable"] is bool(declared.columns[name].nullable)
            assert (
                migrated[name]["type"]._type_affinity
                is declared.columns[name].type.dialect_impl(engine.dialect)._type_affinity
            ), (table, name)

    rated = dt.datetime(2026, 12, 2, 18, 45, tzinfo=dt.UTC)
    with Session(engine) as db:
        session = db.scalars(select(TrainingSession)).one()
        session.start_time = dt.time(17, 30)
        session.rpe_rated_at = rated
        session.effort_legs, session.effort_upper_body, session.effort_breathing = 7.0, 4.5, 0.0
        match = db.scalars(select(Match)).one()
        match.format, match.games_played, match.doubles = "best_of_3", 20, True
        athlete = db.scalars(select(Athlete)).one()
        athlete.backhand, athlete.max_heart_rate = "two_handed", 195
        db.commit()
    with Session(engine) as db:
        session = db.scalars(select(TrainingSession)).one()
        assert (session.start_time, session.rpe_rated_at) == (dt.time(17, 30), rated)
        assert (session.effort_legs, session.effort_upper_body, session.effort_breathing) == (
            7.0,
            4.5,
            0.0,
        )
        match = db.scalars(select(Match)).one()
        assert (match.format, match.games_played, match.doubles) == ("best_of_3", 20, True)
        athlete = db.scalars(select(Athlete)).one()
        assert (athlete.backhand, athlete.max_heart_rate) == ("two_handed", 195)


def test_downgrade_restores_the_old_shape_and_keeps_the_rows(engine: Engine) -> None:
    before = {table: set(_columns(engine, table)) for table in NEW_COLUMNS}
    _run(engine, "upgrade")
    with engine.begin() as conn:
        conn.execute(text("UPDATE sessions SET start_time = '17:30:00.000000', effort_legs = 7"))
        conn.execute(text("UPDATE matches SET games_played = 20, doubles = 1"))
        conn.execute(text("UPDATE athletes SET max_heart_rate = 195"))
    _run(engine, "downgrade")

    for table in NEW_COLUMNS:
        assert set(_columns(engine, table)) == before[table], table
    indexes = {str(index["name"]) for index in inspect(engine).get_indexes("sessions")}
    assert {"ix_sessions_athlete_id", "uq_sessions_parse_run_id"} <= indexes
    with engine.begin() as conn:
        assert conn.execute(text("SELECT session_rpe, original_text FROM sessions")).one() == (
            6,
            "old text",
        )
        assert conn.execute(text("SELECT score, self_rating FROM matches")).one() == ("6-4 6-4", 7)
        assert conn.execute(text("SELECT handedness FROM athletes")).scalar_one() == "right"

    # Up again: clean, the rows are still there and the new columns are empty.
    _run(engine, "upgrade")
    with engine.begin() as conn:
        assert conn.execute(text("SELECT start_time, effort_legs FROM sessions")).one() == (
            None,
            None,
        )
        assert conn.execute(text("SELECT count(*) FROM matches")).scalar_one() == 1
