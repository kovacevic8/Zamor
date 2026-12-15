"""Migration 0028 (health log) on SQLite (docs/DATA_MODEL.md "Health log").

The whole migration chain only runs on Postgres (`test_migrations.py`, `make test-db`); the
development preview is SQLite. This runs 0028's own `upgrade()` and `downgrade()` against a
SQLite database that holds the three tables it touches in their pre-0028 shape, with rows in
them: old rows must survive unchanged, the new columns must be nullable, an entry that names
only an area must be storable, and the downgrade must put the old shape back.
"""

import importlib.util
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.db.base import Base

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"
NEW_TABLES = {"illness_notes", "health_problems", "measurements"}
NEW_SORENESS_COLUMNS = {"area", "side", "participation", "flags"}
STAMP = "2026-12-01 10:00:00"
IDS = {
    "athlete": uuid.UUID(int=1).hex,
    "soreness": uuid.UUID(int=2).hex,
    "wellness": uuid.UUID(int=3).hex,
}

PRE_0028 = [
    "CREATE TABLE athletes (id CHAR(32) NOT NULL PRIMARY KEY)",
    """CREATE TABLE wellness_checkins (
        id CHAR(32) NOT NULL PRIMARY KEY,
        athlete_id CHAR(32) NOT NULL REFERENCES athletes (id) ON DELETE CASCADE,
        date DATE NOT NULL, sleep_quality SMALLINT NOT NULL, fatigue SMALLINT NOT NULL,
        stress SMALLINT NOT NULL, soreness SMALLINT NOT NULL, note VARCHAR(500),
        created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
        CONSTRAINT uq_wellness_checkins_athlete_id_date UNIQUE (athlete_id, date))""",
    """CREATE TABLE soreness_entries (
        id CHAR(32) NOT NULL PRIMARY KEY,
        athlete_id CHAR(32) NOT NULL REFERENCES athletes (id) ON DELETE CASCADE,
        date DATE NOT NULL, region_id VARCHAR(80) NOT NULL, severity SMALLINT NOT NULL,
        kind VARCHAR(16) NOT NULL, note VARCHAR(500),
        created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL)""",
    "CREATE INDEX ix_soreness_entries_athlete_id_region_id_date "
    "ON soreness_entries (athlete_id, region_id, date)",
]


def _migration() -> Any:
    spec = importlib.util.spec_from_file_location("migration_0028", VERSIONS / "0028_health_log.py")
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
    instance = create_engine(f"sqlite:///{tmp_path / 'pre0028.db'}")
    athlete, old_soreness, old_wellness = IDS["athlete"], IDS["soreness"], IDS["wellness"]
    with instance.begin() as conn:
        for statement in PRE_0028:
            conn.execute(text(statement))
        conn.execute(text("INSERT INTO athletes (id) VALUES (:id)"), {"id": athlete})
        conn.execute(
            text(
                "INSERT INTO soreness_entries (id, athlete_id, date, region_id, severity, kind, "
                "note, created_at, updated_at) VALUES (:id, :a, '2026-11-30', 'knee', 6, 'pain', "
                "'old note', :t, :t)"
            ),
            {"id": old_soreness, "a": athlete, "t": STAMP},
        )
        conn.execute(
            text(
                "INSERT INTO wellness_checkins (id, athlete_id, date, sleep_quality, fatigue, "
                "stress, soreness, note, created_at, updated_at) VALUES (:id, :a, '2026-11-30', "
                "5, 3, 2, 4, NULL, :t, :t)"
            ),
            {"id": old_wellness, "a": athlete, "t": STAMP},
        )
    try:
        yield instance
    finally:
        instance.dispose()


def test_revision_ids() -> None:
    migration = _migration()
    assert (migration.revision, migration.down_revision) == ("0028", "0027")


def test_upgrade_keeps_old_rows_and_adds_nullable_columns_and_the_three_tables(
    engine: Engine,
) -> None:
    ids = IDS
    _run(engine, "upgrade")

    soreness = _columns(engine, "soreness_entries")
    assert set(soreness) >= NEW_SORENESS_COLUMNS
    assert all(soreness[name]["nullable"] is True for name in NEW_SORENESS_COLUMNS)
    assert soreness["region_id"]["nullable"] is True
    assert soreness["severity"]["nullable"] is False and soreness["kind"]["nullable"] is False
    assert _columns(engine, "wellness_checkins")["sleep_hours"]["nullable"] is True
    assert set(inspect(engine).get_table_names()) >= NEW_TABLES
    indexes = {str(index["name"]) for index in inspect(engine).get_indexes("soreness_entries")}
    assert "ix_soreness_entries_athlete_id_region_id_date" in indexes

    with engine.begin() as conn:
        row = conn.execute(
            text(
                "SELECT region_id, severity, kind, note, area, side, participation, flags "
                "FROM soreness_entries WHERE id = :id"
            ),
            {"id": ids["soreness"]},
        ).one()
        assert tuple(row) == ("knee", 6, "pain", "old note", None, None, None, None)
        checkin = conn.execute(
            text("SELECT sleep_quality, sleep_hours FROM wellness_checkins WHERE id = :id"),
            {"id": ids["wellness"]},
        ).one()
        assert tuple(checkin) == (5, None)
        # An entry that names only an area can now be stored.
        conn.execute(
            text(
                "INSERT INTO soreness_entries (id, athlete_id, date, region_id, severity, kind, "
                "area, side, participation, flags, created_at, updated_at) VALUES (:id, :a, "
                "'2026-12-01', NULL, 3, 'pain', 'head', 'left', 'reduced', '[\"night_pain\"]', "
                ":t, :t)"
            ),
            {"id": uuid.uuid4().hex, "a": ids["athlete"], "t": STAMP},
        )


def test_upgraded_tables_have_the_columns_the_models_declare(engine: Engine) -> None:
    _run(engine, "upgrade")
    for table in ("soreness_entries", "wellness_checkins", *sorted(NEW_TABLES)):
        declared = Base.metadata.tables[table]
        migrated = _columns(engine, table)
        assert set(migrated) == {column.name for column in declared.columns}, table
        for column in declared.columns:
            assert migrated[column.name]["nullable"] is bool(column.nullable), (table, column.name)
    for table, index in (
        ("illness_notes", "ix_illness_notes_athlete_id_date"),
        ("health_problems", "ix_health_problems_athlete_id_onset_date"),
        ("measurements", "ix_measurements_athlete_id_date"),
    ):
        assert index in {str(i["name"]) for i in inspect(engine).get_indexes(table)}
        (fk,) = inspect(engine).get_foreign_keys(table)
        assert fk["referred_table"] == "athletes" and fk["options"]["ondelete"] == "CASCADE"


def test_new_tables_require_an_athlete_and_their_not_null_columns(engine: Engine) -> None:
    ids = IDS
    _run(engine, "upgrade")
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO illness_notes (id, athlete_id, date, symptoms, trained, created_at, "
                "updated_at) VALUES (:id, :a, '2026-12-01', '[\"fever\"]', 'no', :t, :t)"
            ),
            {"id": uuid.uuid4().hex, "a": ids["athlete"], "t": STAMP},
        )
        conn.execute(
            text(
                "INSERT INTO health_problems (id, athlete_id, onset_date, area, days_missed, "
                "created_at, updated_at) VALUES (:id, :a, '2026-12-01', 'knee', 0, :t, :t)"
            ),
            {"id": uuid.uuid4().hex, "a": ids["athlete"], "t": STAMP},
        )
        conn.execute(
            text(
                "INSERT INTO measurements (id, athlete_id, date, kind, left_value, unit, "
                "created_at, updated_at) VALUES (:id, :a, '2026-12-01', 'other', 1.5, 'kg', :t, :t)"
            ),
            {"id": uuid.uuid4().hex, "a": ids["athlete"], "t": STAMP},
        )
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO illness_notes (id, athlete_id, date, symptoms, created_at, "
                "updated_at) VALUES (:id, :a, '2026-12-01', '[]', :t, :t)"
            ),
            {"id": uuid.uuid4().hex, "a": ids["athlete"], "t": STAMP},
        )


def test_downgrade_restores_the_old_shape_and_keeps_every_soreness_row(engine: Engine) -> None:
    ids = IDS
    _run(engine, "upgrade")
    area_only = uuid.uuid4().hex
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO soreness_entries (id, athlete_id, date, region_id, severity, kind, "
                "area, created_at, updated_at) VALUES (:id, :a, '2026-12-01', NULL, 3, 'pain', "
                "'head', :t, :t)"
            ),
            {"id": area_only, "a": ids["athlete"], "t": STAMP},
        )
        conn.execute(
            text("UPDATE wellness_checkins SET sleep_hours = 7.5 WHERE id = :id"),
            {"id": ids["wellness"]},
        )
    _run(engine, "downgrade")

    assert NEW_TABLES.isdisjoint(inspect(engine).get_table_names())
    soreness = _columns(engine, "soreness_entries")
    assert NEW_SORENESS_COLUMNS.isdisjoint(soreness)
    assert soreness["region_id"]["nullable"] is False
    assert "sleep_hours" not in _columns(engine, "wellness_checkins")
    with engine.begin() as conn:
        found = conn.execute(text("SELECT id, region_id FROM soreness_entries")).all()
        rows = {row[0]: row[1] for row in found}
        # The old row is untouched; the area-only row is kept with the area id as its region.
        assert rows == {ids["soreness"]: "knee", area_only: "head"}
        assert conn.execute(text("SELECT count(*) FROM wellness_checkins")).scalar_one() == 1

    # Up again: clean, and the rows are still there.
    _run(engine, "upgrade")
    with engine.begin() as conn:
        assert conn.execute(text("SELECT count(*) FROM soreness_entries")).scalar_one() == 2
    assert set(inspect(engine).get_table_names()) >= NEW_TABLES
