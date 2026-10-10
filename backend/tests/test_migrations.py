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
from sqlalchemy import String, create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from app.db.base import Base
from app.db.models import Activity, Athlete, TrainingSession, User
from tests.conftest import BACKEND_DIR, POSTGRES_URL_FROM_ENV

pytestmark = pytest.mark.postgres

PHASE1_TABLES = {"users", "athletes", "sessions", "activities", "parse_runs", "corrections"}
PHASE2_TABLES = {"load_estimates"}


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


def _columns(url: str, table: str) -> dict[str, Any]:
    engine = create_engine(url)
    try:
        return {column["name"]: column for column in inspect(engine).get_columns(table)}
    finally:
        engine.dispose()


def _index_names(url: str, table: str) -> set[str]:
    engine = create_engine(url)
    try:
        return {str(index["name"]) for index in inspect(engine).get_indexes(table)}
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


# --- 0002: session-level corrections (docs/DATA_MODEL.md "corrections") -------------------------


def test_migration_0002_backfills_session_id_and_is_reversible(postgres_url: str) -> None:
    """0001 -> 0002 adds `corrections.session_id`, fills it from the correction's activity and
    makes it NOT NULL while `activity_id` becomes nullable; 0002 -> 0001 removes the column
    again (deleting only the session-level rows 0001 cannot represent)."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")  # clean slate even after a previously failed run
    ids = {name: uuid.uuid4() for name in ("user", "athlete", "session", "activity", "correction")}
    stamp = datetime(2026, 10, 9, 12, 0, tzinfo=UTC)
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0001")
        before = _columns(postgres_url, "corrections")
        assert "session_id" not in before
        assert before["activity_id"]["nullable"] is False

        with engine.begin() as conn:  # Phase 1 rows, written the way 0001 shaped them
            conn.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, is_active, token_version, "
                    "created_at, updated_at) "
                    "VALUES (:id, 'mig2@example.com', '$argon2id$stub', true, 0, :t, :t)"
                ),
                {"id": ids["user"], "t": stamp},
            )
            conn.execute(
                text(
                    "INSERT INTO athletes (id, user_id, display_name, date_of_birth, is_minor, "
                    "primary_sport, handedness, timezone, units, created_at, updated_at) "
                    "VALUES (:id, :user_id, 'Mig', '2000-01-01', false, 'tennis', NULL, 'UTC', "
                    "'metric', :t, :t)"
                ),
                {"id": ids["athlete"], "user_id": ids["user"], "t": stamp},
            )
            conn.execute(
                text(
                    "INSERT INTO sessions (id, athlete_id, session_date, sport, duration_min, "
                    "session_rpe, surface, notes, original_text, parse_run_id, "
                    "overall_confidence, source, created_at, updated_at) "
                    "VALUES (:id, :athlete_id, '2026-10-01', 'tennis', 90, NULL, NULL, NULL, "
                    "'90 min on clay', NULL, 0.8, 'reported', :t, :t)"
                ),
                {"id": ids["session"], "athlete_id": ids["athlete"], "t": stamp},
            )
            conn.execute(
                text(
                    "INSERT INTO activities (id, session_id, position, name_raw, canonical_id, "
                    "kind, duration_min, sets, reps, load_kg, count, count_unit, intensity, rpe, "
                    "side, confidence, source, assumptions, created_at, updated_at) "
                    "VALUES (:id, :session_id, 0, 'drills', 'tennis_side_to_side_drill', "
                    "'sport_drill', 60, NULL, NULL, NULL, NULL, NULL, 'high', NULL, NULL, 0.7, "
                    "'reported', CAST('[]' AS jsonb), :t, :t)"
                ),
                {"id": ids["activity"], "session_id": ids["session"], "t": stamp},
            )
            conn.execute(
                text(
                    "INSERT INTO corrections (id, athlete_id, activity_id, field, before, after, "
                    "created_at, updated_at) "
                    "VALUES (:id, :athlete_id, :activity_id, 'rpe', CAST('null' AS jsonb), "
                    "CAST('7.5' AS jsonb), :t, :t)"
                ),
                {
                    "id": ids["correction"],
                    "athlete_id": ids["athlete"],
                    "activity_id": ids["activity"],
                    "t": stamp,
                },
            )

        command.upgrade(cfg, "head")
        after = _columns(postgres_url, "corrections")
        assert after["session_id"]["nullable"] is False
        assert after["activity_id"]["nullable"] is True
        assert "ix_corrections_session_id" in _index_names(postgres_url, "corrections")
        foreign_keys = inspect(engine).get_foreign_keys("corrections")
        (session_fk,) = [fk for fk in foreign_keys if fk["constrained_columns"] == ["session_id"]]
        assert session_fk["referred_table"] == "sessions"
        assert session_fk["referred_columns"] == ["id"]
        assert str(session_fk["options"].get("ondelete", "")).upper() == "CASCADE"
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT session_id, activity_id FROM corrections WHERE id = :id"),
                {"id": ids["correction"]},
            ).one()
            assert (row.session_id, row.activity_id) == (ids["session"], ids["activity"])
        assert _schema_drift(postgres_url) == []  # 0002 matches the ORM models

        def insert_session_level_row(correction_id: uuid.UUID) -> None:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO corrections (id, athlete_id, session_id, activity_id, field, "
                        "before, after, created_at, updated_at) "
                        "VALUES (:id, :athlete_id, :session_id, NULL, 'session_rpe', "
                        "CAST('null' AS jsonb), CAST('7' AS jsonb), :t, :t)"
                    ),
                    {
                        "id": correction_id,
                        "athlete_id": ids["athlete"],
                        "session_id": ids["session"],
                        "t": stamp,
                    },
                )

        def correction_ids() -> list[uuid.UUID]:
            query = text("SELECT id FROM corrections ORDER BY field")
            with engine.connect() as conn:
                return list(conn.execute(query).scalars())

        # A session-level row (activity_id NULL) is valid at head ...
        session_level = uuid.uuid4()
        insert_session_level_row(session_level)
        assert correction_ids() == [ids["correction"], session_level]

        # ... and is the only row the downgrade removes; the column, index and FK go.
        command.downgrade(cfg, "0001")
        down = _columns(postgres_url, "corrections")
        assert "session_id" not in down
        assert down["activity_id"]["nullable"] is False
        assert "ix_corrections_session_id" not in _index_names(postgres_url, "corrections")
        assert all(
            fk["constrained_columns"] != ["session_id"]
            for fk in inspect(engine).get_foreign_keys("corrections")
        )
        assert correction_ids() == [ids["correction"]]

        # Upgrading again backfills the surviving row and matches the models once more.
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        with engine.connect() as conn:
            session_id = conn.execute(
                text("SELECT session_id FROM corrections WHERE id = :id"), {"id": ids["correction"]}
            ).scalar_one()
            assert session_id == ids["session"]

        # ON DELETE CASCADE from sessions to corrections covers session-level rows too.
        insert_session_level_row(uuid.uuid4())
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM sessions WHERE id = :id"), {"id": ids["session"]})
        assert correction_ids() == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0003: load_estimates (docs/DATA_MODEL.md "Phase 2") -----------------------------------------

LOAD_ESTIMATE_COLUMNS = {
    "id",
    "session_id",
    "athlete_id",
    "kb_version",
    "engine_version",
    "session_rpe_load",
    "regional",
    "confidence",
    "source",
    "computed_at",
    "created_at",
    "updated_at",
}


def _insert_load_estimate(
    engine: Any,
    *,
    estimate_id: uuid.UUID,
    session_id: uuid.UUID,
    athlete_id: uuid.UUID,
    stamp: datetime,
    source: str | None = "reported",
) -> None:
    """Insert a row at head; `source=None` omits the column (the 0003 shape, or a NOT NULL
    violation at 0004+)."""
    source_column = "" if source is None else ", source"
    source_value = "" if source is None else ", :source"
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO load_estimates (id, session_id, athlete_id, kb_version, "
                "engine_version, session_rpe_load, regional, confidence, computed_at, "
                f"created_at, updated_at{source_column}) "
                "VALUES (:id, :session_id, :athlete_id, '0.1.0', '0.2.0', 630, "
                f"CAST(:regional AS jsonb), 0.6, :t, :t, :t{source_value})"
            ),
            {
                "id": estimate_id,
                "session_id": session_id,
                "athlete_id": athlete_id,
                "source": source,
                "regional": (
                    '{"kb_version": "0.1.0", "exposures": [], "region_totals": {}, '
                    '"unmapped": [], "activity_factors": [], "unit": "AU", '
                    '"label": "Estimated relative exposure"}'
                ),
                "t": stamp,
            },
        )


def test_migration_0003_creates_load_estimates_and_is_reversible(postgres_url: str) -> None:
    """0002 -> 0003 creates `load_estimates` exactly as `LoadEstimateRow` declares it (unique
    `session_id`, indexed `athlete_id`, both FKs ON DELETE CASCADE, JSONB `regional`);
    0003 -> 0002 drops it again (derived data, recomputable on the next read)."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")  # clean slate even after a previously failed run
    ids = {name: uuid.uuid4() for name in ("user", "athlete", "session", "activity", "estimate")}
    stamp = datetime(2026, 10, 9, 12, 0, tzinfo=UTC)
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0002")
        assert "load_estimates" not in _tables(postgres_url)

        command.upgrade(cfg, "head")
        assert _tables(postgres_url) >= PHASE1_TABLES | PHASE2_TABLES
        columns = _columns(postgres_url, "load_estimates")
        assert set(columns) == LOAD_ESTIMATE_COLUMNS  # head: 0003 + 0004's `source`
        assert columns["session_id"]["nullable"] is False
        assert columns["athlete_id"]["nullable"] is False
        assert columns["regional"]["nullable"] is False
        assert columns["computed_at"]["nullable"] is False
        assert columns["session_rpe_load"]["nullable"] is True
        assert columns["confidence"]["nullable"] is True
        indexes = {str(i["name"]): i for i in inspect(engine).get_indexes("load_estimates")}
        assert indexes["ix_load_estimates_session_id"]["unique"] is True
        assert indexes["ix_load_estimates_session_id"]["column_names"] == ["session_id"]
        assert indexes["ix_load_estimates_athlete_id"]["column_names"] == ["athlete_id"]
        foreign_keys = {
            tuple(fk["constrained_columns"]): fk
            for fk in inspect(engine).get_foreign_keys("load_estimates")
        }
        assert foreign_keys[("session_id",)]["referred_table"] == "sessions"
        assert (
            str(foreign_keys[("session_id",)]["options"].get("ondelete", "")).upper() == "CASCADE"
        )
        assert foreign_keys[("athlete_id",)]["referred_table"] == "athletes"
        assert (
            str(foreign_keys[("athlete_id",)]["options"].get("ondelete", "")).upper() == "CASCADE"
        )
        with engine.connect() as conn:
            jsonb = conn.execute(
                text(
                    "select data_type from information_schema.columns "
                    "where table_name = 'load_estimates' and column_name = 'regional'"
                )
            ).scalar_one()
            assert jsonb == "jsonb"
        assert _schema_drift(postgres_url) == []  # 0003 matches the ORM models

        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, is_active, token_version, "
                    "created_at, updated_at) "
                    "VALUES (:id, 'mig3@example.com', '$argon2id$stub', true, 0, :t, :t)"
                ),
                {"id": ids["user"], "t": stamp},
            )
            conn.execute(
                text(
                    "INSERT INTO athletes (id, user_id, display_name, date_of_birth, is_minor, "
                    "primary_sport, handedness, timezone, units, created_at, updated_at) "
                    "VALUES (:id, :user_id, 'Mig', '2000-01-01', false, 'tennis', NULL, 'UTC', "
                    "'metric', :t, :t)"
                ),
                {"id": ids["athlete"], "user_id": ids["user"], "t": stamp},
            )
            conn.execute(
                text(
                    "INSERT INTO sessions (id, athlete_id, session_date, sport, duration_min, "
                    "session_rpe, surface, notes, original_text, parse_run_id, "
                    "overall_confidence, source, created_at, updated_at) "
                    "VALUES (:id, :athlete_id, '2026-10-05', 'tennis', 90, 7, NULL, NULL, "
                    "'90 min on clay', NULL, 0.8, 'reported', :t, :t)"
                ),
                {"id": ids["session"], "athlete_id": ids["athlete"], "t": stamp},
            )
            conn.execute(
                text(
                    "INSERT INTO activities (id, session_id, position, name_raw, canonical_id, "
                    "kind, duration_min, sets, reps, load_kg, count, count_unit, intensity, rpe, "
                    "side, confidence, source, assumptions, created_at, updated_at) "
                    "VALUES (:id, :session_id, 0, 'drills', 'tennis_side_to_side_drill', "
                    "'sport_drill', 60, NULL, NULL, NULL, NULL, NULL, 'high', NULL, NULL, 0.7, "
                    "'reported', CAST('[]' AS jsonb), :t, :t)"
                ),
                {"id": ids["activity"], "session_id": ids["session"], "t": stamp},
            )
        _insert_load_estimate(
            engine,
            estimate_id=ids["estimate"],
            session_id=ids["session"],
            athlete_id=ids["athlete"],
            stamp=stamp,
        )

        def estimate_ids() -> list[uuid.UUID]:
            with engine.connect() as conn:
                return list(conn.execute(text("SELECT id FROM load_estimates")).scalars())

        assert estimate_ids() == [ids["estimate"]]

        # One row per session: a second estimate for the same session is rejected.
        with pytest.raises(IntegrityError):
            _insert_load_estimate(
                engine,
                estimate_id=uuid.uuid4(),
                session_id=ids["session"],
                athlete_id=ids["athlete"],
                stamp=stamp,
            )
        assert estimate_ids() == [ids["estimate"]]

        # The downgrade drops the table (and its indexes); upgrading again matches the models.
        command.downgrade(cfg, "0002")
        assert "load_estimates" not in _tables(postgres_url)
        assert _tables(postgres_url) >= PHASE1_TABLES
        command.upgrade(cfg, "head")
        assert "load_estimates" in _tables(postgres_url)
        assert _schema_drift(postgres_url) == []
        assert estimate_ids() == []  # derived data: gone with the table, recomputed on read

        # ON DELETE CASCADE from sessions to load_estimates is enforced by Postgres.
        _insert_load_estimate(
            engine,
            estimate_id=ids["estimate"],
            session_id=ids["session"],
            athlete_id=ids["athlete"],
            stamp=stamp,
        )
        assert estimate_ids() == [ids["estimate"]]
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM sessions WHERE id = :id"), {"id": ids["session"]})
        assert estimate_ids() == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0004: load_estimates.source (CLAUDE.md rule 3: every estimate carries a source) -----------


def _insert_phase2_fixture(engine: Any, ids: dict[str, uuid.UUID], stamp: datetime) -> None:
    """A user, an athlete and two sessions (ids `session` and `session2`) with one activity."""
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, password_hash, is_active, token_version, "
                "created_at, updated_at) "
                "VALUES (:id, 'mig4@example.com', '$argon2id$stub', true, 0, :t, :t)"
            ),
            {"id": ids["user"], "t": stamp},
        )
        conn.execute(
            text(
                "INSERT INTO athletes (id, user_id, display_name, date_of_birth, is_minor, "
                "primary_sport, handedness, timezone, units, created_at, updated_at) "
                "VALUES (:id, :user_id, 'Mig', '2000-01-01', false, 'tennis', NULL, 'UTC', "
                "'metric', :t, :t)"
            ),
            {"id": ids["athlete"], "user_id": ids["user"], "t": stamp},
        )
        for key, day in (("session", "2026-10-05"), ("session2", "2026-10-06")):
            conn.execute(
                text(
                    "INSERT INTO sessions (id, athlete_id, session_date, sport, duration_min, "
                    "session_rpe, surface, notes, original_text, parse_run_id, "
                    "overall_confidence, source, created_at, updated_at) "
                    f"VALUES (:id, :athlete_id, '{day}', 'tennis', 90, 7, NULL, NULL, "
                    "'90 min on clay', NULL, 0.8, 'reported', :t, :t)"
                ),
                {"id": ids[key], "athlete_id": ids["athlete"], "t": stamp},
            )
        conn.execute(
            text(
                "INSERT INTO activities (id, session_id, position, name_raw, canonical_id, "
                "kind, duration_min, sets, reps, load_kg, count, count_unit, intensity, rpe, "
                "side, confidence, source, assumptions, created_at, updated_at) "
                "VALUES (:id, :session_id, 0, 'drills', 'tennis_side_to_side_drill', "
                "'sport_drill', 60, NULL, NULL, NULL, NULL, NULL, 'high', NULL, NULL, 0.7, "
                "'reported', CAST('[]' AS jsonb), :t, :t)"
            ),
            {"id": ids["activity"], "session_id": ids["session"], "t": stamp},
        )


def test_migration_0004_adds_not_null_source_with_backfill_and_is_reversible(
    postgres_url: str,
) -> None:
    """0003 -> 0004 adds `load_estimates.source` NOT NULL, backfills existing rows with
    `reported` and leaves no server default behind; 0004 -> 0003 drops the column and keeps
    the rows."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")  # clean slate even after a previously failed run
    ids = {
        name: uuid.uuid4()
        for name in ("user", "athlete", "session", "session2", "activity", "estimate", "estimate2")
    }
    stamp = datetime(2026, 10, 9, 12, 0, tzinfo=UTC)
    engine = create_engine(postgres_url)

    def sources() -> dict[uuid.UUID, str]:
        with engine.connect() as conn:
            rows = conn.execute(text("SELECT id, source FROM load_estimates")).all()
            return {row.id: row.source for row in rows}

    def estimate_ids() -> set[uuid.UUID]:
        with engine.connect() as conn:
            return set(conn.execute(text("SELECT id FROM load_estimates")).scalars())

    try:
        command.upgrade(cfg, "0003")
        assert "source" not in _columns(postgres_url, "load_estimates")
        _insert_phase2_fixture(engine, ids, stamp)
        # A Phase 2 row written before 0004: no source column at all.
        _insert_load_estimate(
            engine,
            estimate_id=ids["estimate"],
            session_id=ids["session"],
            athlete_id=ids["athlete"],
            stamp=stamp,
            source=None,
        )

        command.upgrade(cfg, "head")
        columns = _columns(postgres_url, "load_estimates")
        assert columns["source"]["nullable"] is False
        assert columns["source"]["default"] is None  # the backfill default was dropped again
        assert isinstance(columns["source"]["type"], String)
        assert columns["source"]["type"].length == 16
        assert sources() == {ids["estimate"]: "reported"}  # backfilled
        assert _schema_drift(postgres_url) == []  # 0004 matches the ORM models

        # NOT NULL is enforced: a new row must say where its inputs came from ...
        with pytest.raises(IntegrityError):
            _insert_load_estimate(
                engine,
                estimate_id=ids["estimate2"],
                session_id=ids["session2"],
                athlete_id=ids["athlete"],
                stamp=stamp,
                source=None,
            )
        assert estimate_ids() == {ids["estimate"]}
        # ... and any `Source` value is accepted.
        _insert_load_estimate(
            engine,
            estimate_id=ids["estimate2"],
            session_id=ids["session2"],
            athlete_id=ids["athlete"],
            stamp=stamp,
            source="ai_estimated",
        )
        assert sources() == {ids["estimate"]: "reported", ids["estimate2"]: "ai_estimated"}

        # Downgrade drops the column and keeps both rows; upgrading backfills them again.
        command.downgrade(cfg, "0003")
        assert "source" not in _columns(postgres_url, "load_estimates")
        assert estimate_ids() == {ids["estimate"], ids["estimate2"]}
        command.upgrade(cfg, "head")
        assert sources() == {ids["estimate"]: "reported", ids["estimate2"]: "reported"}
        assert _columns(postgres_url, "load_estimates")["source"]["default"] is None
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0005: waitlist_signups (docs/DATA_MODEL.md "Pre-launch: waitlist") -------------------------

WAITLIST_COLUMNS = {"id", "email", "age_confirmed", "source", "created_at", "updated_at"}


def _insert_waitlist_signup(
    engine: Any, *, signup_id: uuid.UUID, email: str, stamp: datetime, source: str | None = None
) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO waitlist_signups (id, email, age_confirmed, source, created_at, "
                "updated_at) VALUES (:id, :email, true, :source, :t, :t)"
            ),
            {"id": signup_id, "email": email, "source": source, "t": stamp},
        )


def test_migration_0005_creates_waitlist_signups_and_is_reversible(postgres_url: str) -> None:
    """0004 -> 0005 creates `waitlist_signups` exactly as `WaitlistSignup` declares it (unique
    `email`, no foreign keys: never joined to athlete data); 0005 -> 0004 drops it again."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")  # clean slate even after a previously failed run
    ids = {name: uuid.uuid4() for name in ("first", "second")}
    stamp = datetime(2026, 10, 9, 12, 0, tzinfo=UTC)
    engine = create_engine(postgres_url)

    def signup_ids() -> list[uuid.UUID]:
        with engine.connect() as conn:
            return list(conn.execute(text("SELECT id FROM waitlist_signups")).scalars())

    try:
        command.upgrade(cfg, "0004")
        assert "waitlist_signups" not in _tables(postgres_url)

        command.upgrade(cfg, "head")
        assert _tables(postgres_url) >= PHASE1_TABLES | PHASE2_TABLES | {"waitlist_signups"}
        columns = _columns(postgres_url, "waitlist_signups")
        assert set(columns) == WAITLIST_COLUMNS
        assert columns["email"]["nullable"] is False
        assert columns["age_confirmed"]["nullable"] is False
        assert columns["source"]["nullable"] is True
        assert isinstance(columns["email"]["type"], String)
        assert columns["email"]["type"].length == 320
        assert isinstance(columns["source"]["type"], String)
        assert columns["source"]["type"].length == 64
        indexes = {str(i["name"]): i for i in inspect(engine).get_indexes("waitlist_signups")}
        assert indexes["ix_waitlist_signups_email"]["unique"] is True
        assert indexes["ix_waitlist_signups_email"]["column_names"] == ["email"]
        assert inspect(engine).get_foreign_keys("waitlist_signups") == []
        assert _schema_drift(postgres_url) == []  # 0005 matches the ORM models

        _insert_waitlist_signup(
            engine, signup_id=ids["first"], email="mig5@example.com", stamp=stamp, source="test"
        )
        assert signup_ids() == [ids["first"]]
        # One row per (normalised) email: the unique index rejects a second one.
        with pytest.raises(IntegrityError):
            _insert_waitlist_signup(
                engine, signup_id=ids["second"], email="mig5@example.com", stamp=stamp
            )
        assert signup_ids() == [ids["first"]]

        # The downgrade drops the table (and its index); the athlete tables are untouched.
        command.downgrade(cfg, "0004")
        assert "waitlist_signups" not in _tables(postgres_url)
        assert _tables(postgres_url) >= PHASE1_TABLES | PHASE2_TABLES
        command.upgrade(cfg, "head")
        assert "waitlist_signups" in _tables(postgres_url)
        assert _schema_drift(postgres_url) == []
        assert signup_ids() == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")
