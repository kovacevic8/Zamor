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
    # 0027 (AI load estimator): which estimator version and model an estimate's AI parts used.
    "estimator_model",
    "estimator_version",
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
        # head: 0003 + 0004's `source` + 0027's estimator columns
        assert set(columns) == LOAD_ESTIMATE_COLUMNS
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


# --- 0006: Phase 3 tables (docs/DATA_MODEL.md "Phase 3") ------------------------------------------

PHASE3_TABLES = {"vocabulary_entries", "wellness_checkins", "soreness_entries", "weekly_reports"}
PHASE3_COLUMNS: dict[str, set[str]] = {
    "vocabulary_entries": {
        "id", "athlete_id", "phrase_normalized", "canonical_id", "confirmed_at",
        "created_at", "updated_at",
    },
    # The Phase 3 tables as they are at head: `sleep_hours` and the four pain-log columns
    # came with migration 0028 (health log), all nullable.
    "wellness_checkins": {
        "id", "athlete_id", "date", "sleep_quality", "fatigue", "stress", "soreness", "note",
        "sleep_hours", "created_at", "updated_at",
    },
    "soreness_entries": {
        "id", "athlete_id", "date", "region_id", "severity", "kind", "note",
        "area", "side", "participation", "flags", "created_at", "updated_at",
    },
    "weekly_reports": {
        "id", "athlete_id", "week_start", "inputs_hash", "content", "model", "prompt_version",
        "status", "created_at", "updated_at",
    },
}  # fmt: skip


def _insert_athlete(engine: Any, ids: dict[str, uuid.UUID], stamp: datetime, email: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, password_hash, is_active, token_version, "
                "created_at, updated_at) "
                "VALUES (:id, :email, '$argon2id$stub', true, 0, :t, :t)"
            ),
            {"id": ids["user"], "email": email, "t": stamp},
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


def _insert_phase3_rows(engine: Any, ids: dict[str, uuid.UUID], stamp: datetime) -> None:
    """One row in each Phase 3 table for the athlete `ids["athlete"]`."""
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO vocabulary_entries (id, athlete_id, phrase_normalized, canonical_id, "
                "confirmed_at, created_at, updated_at) "
                "VALUES (:id, :athlete_id, 'x drill', 'back_squat', :t, :t, :t)"
            ),
            {"id": ids["vocabulary"], "athlete_id": ids["athlete"], "t": stamp},
        )
        conn.execute(
            text(
                "INSERT INTO wellness_checkins (id, athlete_id, date, sleep_quality, fatigue, "
                "stress, soreness, note, created_at, updated_at) "
                "VALUES (:id, :athlete_id, '2026-10-10', 5, 3, 2, 4, NULL, :t, :t)"
            ),
            {"id": ids["wellness"], "athlete_id": ids["athlete"], "t": stamp},
        )
        conn.execute(
            text(
                "INSERT INTO soreness_entries (id, athlete_id, date, region_id, severity, kind, "
                "note, created_at, updated_at) "
                "VALUES (:id, :athlete_id, '2026-10-10', 'knee', 7, 'pain', NULL, :t, :t)"
            ),
            {"id": ids["soreness"], "athlete_id": ids["athlete"], "t": stamp},
        )
        conn.execute(
            text(
                "INSERT INTO weekly_reports (id, athlete_id, week_start, inputs_hash, content, "
                "model, prompt_version, status, created_at, updated_at) "
                "VALUES (:id, :athlete_id, '2026-10-05', 'abc', CAST('{\"paragraphs\": []}' "
                "AS jsonb), 'stub', '1.0.0', 'ok', :t, :t)"
            ),
            {"id": ids["report"], "athlete_id": ids["athlete"], "t": stamp},
        )


def _phase3_counts(engine: Any) -> dict[str, int]:
    with engine.connect() as conn:
        return {
            table: int(conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one())
            for table in sorted(PHASE3_TABLES)
        }


def test_migration_0006_creates_the_phase3_tables_and_is_reversible(postgres_url: str) -> None:
    """0005 -> 0006 creates the four Phase 3 tables exactly as the ORM declares them (columns,
    uniques, the soreness composite index, every `athlete_id` ON DELETE CASCADE, JSONB
    `content`); 0006 -> 0005 drops them again and leaves the earlier tables untouched."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")  # clean slate even after a previously failed run
    ids = {
        name: uuid.uuid4()
        for name in ("user", "athlete", "vocabulary", "wellness", "soreness", "report")
    }
    stamp = datetime(2026, 10, 10, 12, 0, tzinfo=UTC)
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0005")
        assert _tables(postgres_url).isdisjoint(PHASE3_TABLES)

        command.upgrade(cfg, "head")
        assert _tables(postgres_url) >= PHASE1_TABLES | PHASE2_TABLES | PHASE3_TABLES
        inspector = inspect(engine)
        for table, expected in PHASE3_COLUMNS.items():
            columns = _columns(postgres_url, table)
            assert set(columns) == expected, table
            assert columns["athlete_id"]["nullable"] is False
            assert columns["created_at"]["nullable"] is False
            assert columns["updated_at"]["nullable"] is False
            (athlete_fk,) = [
                fk
                for fk in inspector.get_foreign_keys(table)
                if fk["constrained_columns"] == ["athlete_id"]
            ]
            assert athlete_fk["referred_table"] == "athletes"
            assert str(athlete_fk["options"].get("ondelete", "")).upper() == "CASCADE"
        assert _columns(postgres_url, "wellness_checkins")["note"]["nullable"] is True
        assert _columns(postgres_url, "soreness_entries")["note"]["nullable"] is True
        assert isinstance(
            _columns(postgres_url, "vocabulary_entries")["phrase_normalized"]["type"], String
        )
        assert (
            _columns(postgres_url, "vocabulary_entries")["phrase_normalized"]["type"].length == 120
        )

        uniques = {
            table: {tuple(u["column_names"]) for u in inspector.get_unique_constraints(table)}
            for table in PHASE3_TABLES
        }
        assert uniques["vocabulary_entries"] == {("athlete_id", "phrase_normalized")}
        assert uniques["wellness_checkins"] == {("athlete_id", "date")}
        assert uniques["weekly_reports"] == {("athlete_id", "week_start")}
        assert uniques["soreness_entries"] == set()
        indexes = {str(i["name"]): i for i in inspector.get_indexes("soreness_entries")}
        assert indexes["ix_soreness_entries_athlete_id_region_id_date"]["column_names"] == [
            "athlete_id", "region_id", "date",
        ]  # fmt: skip
        for table in ("vocabulary_entries", "wellness_checkins", "weekly_reports"):
            assert f"ix_{table}_athlete_id" in _index_names(postgres_url, table)
        with engine.connect() as conn:
            jsonb = conn.execute(
                text(
                    "select data_type from information_schema.columns "
                    "where table_name = 'weekly_reports' and column_name = 'content'"
                )
            ).scalar_one()
            assert jsonb == "jsonb"
        assert _schema_drift(postgres_url) == []  # 0006 matches the ORM models

        _insert_athlete(engine, ids, stamp, "mig6@example.com")
        _insert_phase3_rows(engine, ids, stamp)
        assert _phase3_counts(engine) == dict.fromkeys(sorted(PHASE3_TABLES), 1)

        # The uniques hold: one phrase, one check-in per day, one report per week.
        duplicate = dict(
            ids,
            vocabulary=uuid.uuid4(),
            wellness=uuid.uuid4(),
            soreness=uuid.uuid4(),
            report=uuid.uuid4(),
        )
        with pytest.raises(IntegrityError):
            _insert_phase3_rows(engine, duplicate, stamp)
        assert _phase3_counts(engine) == dict.fromkeys(sorted(PHASE3_TABLES), 1)

        # Downgrade drops the four tables (and nothing else); upgrading again matches the models.
        command.downgrade(cfg, "0005")
        assert _tables(postgres_url).isdisjoint(PHASE3_TABLES)
        assert _tables(postgres_url) >= PHASE1_TABLES | PHASE2_TABLES | {"waitlist_signups"}
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM athletes")).scalar_one() == 1
        command.upgrade(cfg, "head")
        assert _tables(postgres_url) >= PHASE3_TABLES
        assert _schema_drift(postgres_url) == []
        assert _phase3_counts(engine) == dict.fromkeys(sorted(PHASE3_TABLES), 0)

        # ON DELETE CASCADE from athletes reaches every Phase 3 table.
        _insert_phase3_rows(engine, ids, stamp)
        assert _phase3_counts(engine) == dict.fromkeys(sorted(PHASE3_TABLES), 1)
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM athletes WHERE id = :id"), {"id": ids["athlete"]})
        assert _phase3_counts(engine) == dict.fromkeys(sorted(PHASE3_TABLES), 0)
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0007: Phase 4 tables and session weather (docs/DATA_MODEL.md "Phase 4") ----------------------

PHASE4_TABLES = {"tournaments", "matches", "equipment", "equipment_events"}
PHASE4_COLUMNS: dict[str, set[str]] = {
    "tournaments": {
        "id", "athlete_id", "name", "start_date", "end_date", "surface", "location",
        "created_at", "updated_at",
    },
    "matches": {
        "id", "athlete_id", "session_id", "tournament_id", "position", "opponent_level", "score",
        "result", "surface", "self_rating", "created_at", "updated_at",
    },
    "equipment": {
        "id", "athlete_id", "kind", "name", "details", "active", "created_at", "updated_at",
    },
    "equipment_events": {
        "id", "athlete_id", "equipment_id", "kind", "date", "note", "created_at", "updated_at",
    },
}  # fmt: skip
WEATHER_COLUMNS = {"temperature_band", "humidity_band", "indoor"}


def _insert_phase4_rows(engine: Any, ids: dict[str, uuid.UUID], stamp: datetime) -> None:
    """A session with weather, a tournament, a linked match, an item and an event."""
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO sessions (id, athlete_id, session_date, sport, original_text, "
                "overall_confidence, source, temperature_band, humidity_band, indoor, "
                "created_at, updated_at) VALUES (:id, :athlete_id, '2026-10-10', 'tennis', "
                "'match day', 0.8, 'reported', 'hot', 'high', false, :t, :t)"
            ),
            {"id": ids["session"], "athlete_id": ids["athlete"], "t": stamp},
        )
        conn.execute(
            text(
                "INSERT INTO tournaments (id, athlete_id, name, start_date, end_date, surface, "
                "location, created_at, updated_at) VALUES (:id, :athlete_id, 'Open', "
                "'2026-10-10', '2026-10-12', 'clay', NULL, :t, :t)"
            ),
            {"id": ids["tournament"], "athlete_id": ids["athlete"], "t": stamp},
        )
        conn.execute(
            text(
                "INSERT INTO matches (id, athlete_id, session_id, tournament_id, position, "
                "opponent_level, score, result, surface, self_rating, created_at, updated_at) "
                "VALUES (:id, :athlete_id, :session_id, :tournament_id, 0, '4.5', '6-4 6-3', "
                "'won', NULL, 7, :t, :t)"
            ),
            {
                "id": ids["match"],
                "athlete_id": ids["athlete"],
                "session_id": ids["session"],
                "tournament_id": ids["tournament"],
                "t": stamp,
            },
        )
        conn.execute(
            text(
                "INSERT INTO equipment (id, athlete_id, kind, name, details, active, created_at, "
                "updated_at) VALUES (:id, :athlete_id, 'racket', 'Blue', "
                'CAST(\'{"tension": 23, "tension_unit": "kg"}\' AS jsonb), true, :t, :t)'
            ),
            {"id": ids["equipment"], "athlete_id": ids["athlete"], "t": stamp},
        )
        conn.execute(
            text(
                "INSERT INTO equipment_events (id, athlete_id, equipment_id, kind, date, note, "
                "created_at, updated_at) VALUES (:id, :athlete_id, :equipment_id, 'restrung', "
                "'2026-10-01', NULL, :t, :t)"
            ),
            {
                "id": ids["event"],
                "athlete_id": ids["athlete"],
                "equipment_id": ids["equipment"],
                "t": stamp,
            },
        )


def _count(engine: Any, table: str, where: str = "") -> int:
    with engine.connect() as conn:
        return int(conn.execute(text(f"SELECT count(*) FROM {table} {where}")).scalar_one())


def _phase4_counts(engine: Any) -> dict[str, int]:
    return {table: _count(engine, table) for table in sorted(PHASE4_TABLES)}


def test_migration_0007_creates_the_phase4_tables_and_is_reversible(postgres_url: str) -> None:
    """0006 -> 0007 adds the three nullable weather columns to `sessions` and creates the four
    Phase 4 tables exactly as the ORM declares them (FK actions, uniques, indexes, JSONB
    `details`); the cascades and SET NULL hold; 0007 -> 0006 drops them again and leaves the
    sessions (without weather) and every earlier table untouched."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")  # clean slate even after a previously failed run
    names = ("user", "athlete", "session", "tournament", "match", "equipment", "event")
    ids = {name: uuid.uuid4() for name in names}
    stamp = datetime(2026, 10, 10, 12, 0, tzinfo=UTC)
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0006")
        assert _tables(postgres_url).isdisjoint(PHASE4_TABLES)
        assert WEATHER_COLUMNS.isdisjoint(_columns(postgres_url, "sessions"))

        command.upgrade(cfg, "0007")
        assert _tables(postgres_url) >= PHASE1_TABLES | PHASE3_TABLES | PHASE4_TABLES
        sessions = _columns(postgres_url, "sessions")
        assert set(sessions) >= WEATHER_COLUMNS
        assert all(sessions[column]["nullable"] is True for column in WEATHER_COLUMNS)
        inspector = inspect(engine)
        for table, expected in PHASE4_COLUMNS.items():
            columns = _columns(postgres_url, table)
            assert set(columns) == expected, table
            for required in ("athlete_id", "created_at", "updated_at"):
                assert columns[required]["nullable"] is False, (table, required)
            (athlete_fk,) = [
                fk
                for fk in inspector.get_foreign_keys(table)
                if fk["constrained_columns"] == ["athlete_id"]
            ]
            assert athlete_fk["referred_table"] == "athletes"
            assert str(athlete_fk["options"].get("ondelete", "")).upper() == "CASCADE"
            assert f"ix_{table}_athlete_id" in _index_names(postgres_url, table)
        fk_actions = {
            (fk["constrained_columns"][0], fk["referred_table"]): str(
                fk["options"].get("ondelete", "")
            ).upper()
            for table in ("matches", "equipment_events")
            for fk in inspector.get_foreign_keys(table)
        }
        assert fk_actions[("session_id", "sessions")] == "CASCADE"
        assert fk_actions[("tournament_id", "tournaments")] == "SET NULL"
        assert fk_actions[("equipment_id", "equipment")] == "CASCADE"
        assert {tuple(u["column_names"]) for u in inspector.get_unique_constraints("matches")} == {
            ("session_id", "position")
        }
        assert {"ix_matches_session_id", "ix_matches_tournament_id"} <= _index_names(
            postgres_url, "matches"
        )
        assert "ix_equipment_events_equipment_id_date" in _index_names(
            postgres_url, "equipment_events"
        )
        assert _columns(postgres_url, "matches")["score"]["type"].length == 60
        assert _columns(postgres_url, "matches")["tournament_id"]["nullable"] is True
        with engine.connect() as conn:
            jsonb = conn.execute(
                text(
                    "select data_type from information_schema.columns "
                    "where table_name = 'equipment' and column_name = 'details'"
                )
            ).scalar_one()
            assert jsonb == "jsonb"
        # The ORM models are the head schema: compare there (0008 later changed `matches`), and
        # come back to 0007 for the rest of this test.
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        command.downgrade(cfg, "0007")
        assert set(_columns(postgres_url, "matches")) == PHASE4_COLUMNS["matches"]

        _insert_athlete(engine, ids, stamp, "mig7@example.com")
        _insert_phase4_rows(engine, ids, stamp)
        assert _phase4_counts(engine) == dict.fromkeys(sorted(PHASE4_TABLES), 1)

        # One position per session.
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO matches (id, athlete_id, session_id, position, score, result, "
                    "created_at, updated_at) VALUES (:id, :a, :s, 0, '6-0', 'won', :t, :t)"
                ),
                {"id": uuid.uuid4(), "a": ids["athlete"], "s": ids["session"], "t": stamp},
            )

        # Deleting the tournament unlinks the match; deleting the item deletes its event;
        # deleting the session deletes its match.
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tournaments WHERE id = :id"), {"id": ids["tournament"]})
        assert _count(engine, "matches", "WHERE tournament_id IS NULL") == 1
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM equipment WHERE id = :id"), {"id": ids["equipment"]})
            conn.execute(text("DELETE FROM sessions WHERE id = :id"), {"id": ids["session"]})
        assert _phase4_counts(engine) == dict.fromkeys(sorted(PHASE4_TABLES), 0)

        # Downgrade drops the tables and the weather columns; the session rows stay.
        _insert_phase4_rows(engine, dict(ids, session=uuid.uuid4()), stamp)
        command.downgrade(cfg, "0006")
        assert _tables(postgres_url).isdisjoint(PHASE4_TABLES)
        assert WEATHER_COLUMNS.isdisjoint(_columns(postgres_url, "sessions"))
        assert _tables(postgres_url) >= PHASE1_TABLES | PHASE2_TABLES | PHASE3_TABLES
        assert _count(engine, "sessions") == 1
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        assert _count(engine, "sessions", "WHERE temperature_band IS NULL AND indoor IS NULL") == 1
        assert _phase4_counts(engine) == dict.fromkeys(sorted(PHASE4_TABLES), 0)

        # ON DELETE CASCADE from athletes reaches every Phase 4 table.
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM sessions"))
        _insert_phase4_rows(engine, ids, stamp)
        assert _phase4_counts(engine) == dict.fromkeys(sorted(PHASE4_TABLES), 1)
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM athletes WHERE id = :id"), {"id": ids["athlete"]})
        assert _phase4_counts(engine) == dict.fromkeys(sorted(PHASE4_TABLES), 0)
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0008: matches.score nullable, matches.retired_by (docs/PROGRESS.md 2026-10-11) -------------


def _insert_match(
    engine: Any,
    ids: dict[str, uuid.UUID],
    stamp: datetime,
    *,
    position: int,
    score: str | None,
    result: str,
    retired_by: str | None = None,
) -> uuid.UUID:
    match_id = uuid.uuid4()
    columns = "id, athlete_id, session_id, position, score, result, created_at, updated_at"
    values = ":id, :a, :s, :p, :score, :result, :t, :t"
    params: dict[str, Any] = {
        "id": match_id,
        "a": ids["athlete"],
        "s": ids["session"],
        "p": position,
        "score": score,
        "result": result,
        "t": stamp,
    }
    if retired_by is not None:
        columns += ", retired_by"
        values += ", :retired_by"
        params["retired_by"] = retired_by
    with engine.begin() as conn:
        conn.execute(text(f"INSERT INTO matches ({columns}) VALUES ({values})"), params)
    return match_id


def test_migration_0008_makes_score_nullable_adds_retired_by_and_is_reversible(
    postgres_url: str,
) -> None:
    """0007 -> 0008 keeps every match, makes `score` nullable and adds a nullable `retired_by`
    (String 16); 0008 -> 0007 deletes only the matches without a score (0007 cannot hold them
    and a score is never invented), drops `retired_by` and restores `score NOT NULL`."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")  # clean slate even after a previously failed run
    names = ("user", "athlete", "session", "tournament", "match", "equipment", "event")
    ids = {name: uuid.uuid4() for name in names}
    stamp = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0007")
        _insert_athlete(engine, ids, stamp, "mig8@example.com")
        _insert_phase4_rows(engine, ids, stamp)  # one match with score '6-4 6-3'
        with pytest.raises(IntegrityError):
            _insert_match(engine, ids, stamp, position=1, score=None, result="lost")

        # To head (0008 plus later revisions; of those only 0030 touches `matches`, adding
        # `format`, `games_played` and `doubles`), so the drift check compares against today's
        # models, as the earlier revisions' tests do.
        command.upgrade(cfg, "head")
        columns = _columns(postgres_url, "matches")
        assert columns["score"]["nullable"] is True
        assert columns["score"]["type"].length == 60
        assert columns["retired_by"]["nullable"] is True
        assert isinstance(columns["retired_by"]["type"], String)
        assert columns["retired_by"]["type"].length == 16
        assert set(columns) == PHASE4_COLUMNS["matches"] | {
            "retired_by",
            "format",
            "games_played",
            "doubles",
        }
        assert _schema_drift(postgres_url) == []  # 0008 (at head) matches the ORM models
        assert _count(engine, "matches", "WHERE score = '6-4 6-3' AND retired_by IS NULL") == 1

        _insert_match(engine, ids, stamp, position=1, score=None, result="lost")
        _insert_match(
            engine, ids, stamp, position=2, score="6-4 2-1 ret", result="won", retired_by="opponent"
        )
        _insert_match(engine, ids, stamp, position=3, score=None, result="walkover")
        assert _count(engine, "matches") == 4

        # Downgrade deletes the two score-less matches only, then drops `retired_by`.
        command.downgrade(cfg, "0007")
        columns = _columns(postgres_url, "matches")
        assert "retired_by" not in columns
        assert columns["score"]["nullable"] is False
        assert set(columns) == PHASE4_COLUMNS["matches"]
        with engine.connect() as conn:
            kept = conn.execute(text("SELECT score FROM matches ORDER BY position")).scalars()
            assert list(kept) == ["6-4 6-3", "6-4 2-1 ret"]
        assert _count(engine, "sessions") == 1
        assert _count(engine, "tournaments") == 1

        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        assert _count(engine, "matches", "WHERE retired_by IS NULL") == 2
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0009: Phase 5 sharing tables (docs/DATA_MODEL.md "Phase 5") -------------------------------

PHASE5_TABLES = {"grants", "guardian_invites", "guardian_links", "access_log"}
PLANNING_TABLES = {"group_plans", "planned_sessions"}


def _insert_phase5_rows(
    engine: Any, ids: dict[str, uuid.UUID], other_user: uuid.UUID, stamp: datetime
) -> None:
    """A grant from `ids["athlete"]` to `other_user`, an invite, a link and an access-log row."""
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, password_hash, is_active, token_version, "
                "created_at, updated_at) VALUES (:id, 'coach9@example.com', '$argon2id$stub', "
                "true, 0, :t, :t)"
            ),
            {"id": other_user, "t": stamp},
        )
        conn.execute(
            text(
                "INSERT INTO grants (id, owner_athlete_id, grantee_user_id, role, categories, "
                "purpose, starts_at, ends_at, status, digest, created_by_user_id, "
                "guardian_approved_by_user_id, revoked_by_user_id, created_at, updated_at) "
                "VALUES (:id, :a, :g, 'coach', CAST(:c AS jsonb), 'Block', :t, :t, 'active', "
                "false, :u, :g, :g, :t, :t)"
            ),
            {
                "id": ids["grant"],
                "a": ids["athlete"],
                "g": other_user,
                "u": ids["user"],
                "c": '["training"]',
                "t": stamp,
            },
        )
        conn.execute(
            text(
                "INSERT INTO guardian_invites (id, minor_athlete_id, code_hash, expires_at, "
                "redeemed_by_user_id, created_at, updated_at) "
                "VALUES (:id, :a, :h, :t, :g, :t, :t)"
            ),
            {"id": ids["invite"], "a": ids["athlete"], "h": "a" * 64, "g": other_user, "t": stamp},
        )
        conn.execute(
            text(
                "INSERT INTO guardian_links (id, guardian_user_id, minor_athlete_id, status, "
                "created_at, updated_at) VALUES (:id, :g, :a, 'pending_acceptance', :t, :t)"
            ),
            {"id": ids["link"], "g": other_user, "a": ids["athlete"], "t": stamp},
        )
        conn.execute(
            text(
                "INSERT INTO access_log (id, owner_athlete_id, viewer_user_id, grant_id, "
                "category, endpoint, created_at, updated_at) "
                "VALUES (:id, :a, :g, :gr, 'training', '/x', :t, :t)"
            ),
            {
                "id": ids["log"],
                "a": ids["athlete"],
                "g": other_user,
                "gr": ids["grant"],
                "t": stamp,
            },
        )


def test_migration_0009_creates_the_phase5_tables_and_is_reversible(postgres_url: str) -> None:
    """0008 -> 0009 creates the four sharing tables exactly as the ORM declares them (no drift);
    `code_hash` is unique and `categories` is JSONB; deleting the viewer keeps the owner's
    access-log row (viewer and approver SET NULL) while deleting the grantee removes the grant;
    deleting the owner athlete removes every Phase 5 row; 0009 -> 0008 drops the tables."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    ids = {name: uuid.uuid4() for name in ("user", "athlete", "grant", "invite", "link", "log")}
    other_user = uuid.uuid4()
    stamp = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0008")
        assert _tables(postgres_url).isdisjoint(PHASE5_TABLES)
        command.upgrade(cfg, "0009")
        assert _tables(postgres_url) >= PHASE5_TABLES
        # The ORM models are the head schema: compare there (0010 later added the planning
        # tables), and come back to 0009 for the rest of this test.
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        command.downgrade(cfg, "0009")
        assert _tables(postgres_url).isdisjoint(PLANNING_TABLES)
        assert "ix_access_log_owner_athlete_id_created_at" in _index_names(
            postgres_url, "access_log"
        )
        assert _columns(postgres_url, "access_log")["viewer_user_id"]["nullable"] is True
        with engine.connect() as conn:
            jsonb = conn.execute(
                text(
                    "select data_type from information_schema.columns "
                    "where table_name = 'grants' and column_name = 'categories'"
                )
            ).scalar_one()
            assert jsonb == "jsonb"

        _insert_athlete(engine, ids, stamp, "mig9@example.com")
        _insert_phase5_rows(engine, ids, other_user, stamp)
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO guardian_invites (id, minor_athlete_id, code_hash, expires_at, "
                    "created_at, updated_at) VALUES (:id, :a, :h, :t, :t, :t)"
                ),
                {"id": uuid.uuid4(), "a": ids["athlete"], "h": "a" * 64, "t": stamp},
            )

        # The grantee/viewer account goes: grant and link go with it, the log row stays.
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :id"), {"id": other_user})
        assert _count(engine, "grants") == 0
        assert _count(engine, "guardian_links") == 0
        assert _count(engine, "guardian_invites", "WHERE redeemed_by_user_id IS NULL") == 1
        assert (
            _count(engine, "access_log", "WHERE viewer_user_id IS NULL AND grant_id IS NULL") == 1
        )

        # The owner goes: every Phase 5 row referencing them goes too.
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM athletes WHERE id = :id"), {"id": ids["athlete"]})
        for table in PHASE5_TABLES:
            assert _count(engine, table) == 0, table

        command.downgrade(cfg, "0008")
        assert _tables(postgres_url).isdisjoint(PHASE5_TABLES)
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0010: Phase 5 planning tables (docs/DATA_MODEL.md "Phase 5 planning") -----------------------


def _insert_planning_rows(
    engine: Any, ids: dict[str, uuid.UUID], coach: uuid.UUID, stamp: datetime
) -> None:
    """A coach account, a session of `ids["athlete"]`, a group plan and an accepted proposal."""
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, password_hash, is_active, token_version, "
                "created_at, updated_at) VALUES (:id, 'coach10@example.com', '$argon2id$stub', "
                "true, 0, :t, :t)"
            ),
            {"id": coach, "t": stamp},
        )
        conn.execute(
            text(
                "INSERT INTO sessions (id, athlete_id, session_date, sport, original_text, "
                "overall_confidence, source, created_at, updated_at) "
                "VALUES (:id, :a, '2026-10-13', 'tennis', 'Planned session: Group', 0.8, "
                "'reported', :t, :t)"
            ),
            {"id": ids["session"], "a": ids["athlete"], "t": stamp},
        )
        conn.execute(
            text(
                "INSERT INTO group_plans (id, coach_user_id, title, planned_date, plan, "
                "created_at, updated_at) VALUES (:id, :c, 'Group', '2026-10-13', "
                "CAST(:p AS jsonb), :t, :t)"
            ),
            {"id": ids["group"], "c": coach, "p": '{"sport": "tennis"}', "t": stamp},
        )
        conn.execute(
            text(
                "INSERT INTO planned_sessions (id, athlete_id, created_by_user_id, group_id, "
                "planned_date, title, plan, status, accepted_session_id, decided_at, "
                "created_at, updated_at) VALUES (:id, :a, :c, :g, '2026-10-13', 'Group', "
                "CAST(:p AS jsonb), 'accepted', :s, :t, :t, :t)"
            ),
            {
                "id": ids["planned"],
                "a": ids["athlete"],
                "c": coach,
                "g": ids["group"],
                "s": ids["session"],
                "p": '{"sport": "tennis"}',
                "t": stamp,
            },
        )


def test_migration_0010_creates_the_planning_tables_and_is_reversible(postgres_url: str) -> None:
    """0009 -> 0010 creates `group_plans` and `planned_sessions` exactly as the ORM declares
    them (no drift; JSONB plans; FK actions); deleting the logged session, the group or the
    coach account keeps the athlete's planned session (references SET NULL); deleting the coach
    removes the group; deleting the athlete removes their planned sessions; 0010 -> 0009 drops
    both tables and leaves the Phase 5 sharing tables."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    ids = {name: uuid.uuid4() for name in ("user", "athlete", "session", "group", "planned")}
    coach = uuid.uuid4()
    stamp = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0009")
        assert _tables(postgres_url).isdisjoint(PLANNING_TABLES)
        command.upgrade(cfg, "0010")
        assert _tables(postgres_url) >= PLANNING_TABLES | PHASE5_TABLES
        # The ORM models are the head schema: drift is compared at head below (0011 later added
        # the Phase 6 tables and athlete columns).
        inspector = inspect(engine)
        fk_actions = {
            (table, fk["constrained_columns"][0]): (
                fk["referred_table"],
                str(fk["options"].get("ondelete", "")).upper(),
            )
            for table in PLANNING_TABLES
            for fk in inspector.get_foreign_keys(table)
        }
        assert fk_actions == {
            ("group_plans", "coach_user_id"): ("users", "CASCADE"),
            ("planned_sessions", "athlete_id"): ("athletes", "CASCADE"),
            ("planned_sessions", "created_by_user_id"): ("users", "SET NULL"),
            ("planned_sessions", "group_id"): ("group_plans", "SET NULL"),
            ("planned_sessions", "accepted_session_id"): ("sessions", "SET NULL"),
        }
        assert {
            "ix_planned_sessions_athlete_id_planned_date",
            "ix_planned_sessions_created_by_user_id",
            "ix_planned_sessions_group_id",
        } <= _index_names(postgres_url, "planned_sessions")
        columns = _columns(postgres_url, "planned_sessions")
        for required in ("athlete_id", "planned_date", "title", "plan", "status", "created_at"):
            assert columns[required]["nullable"] is False, required
        with engine.connect() as conn:
            types = dict(
                conn.execute(
                    text(
                        "select table_name, data_type from information_schema.columns "
                        "where column_name = 'plan' and table_name in "
                        "('group_plans', 'planned_sessions')"
                    )
                ).all()
            )
        assert types == {"group_plans": "jsonb", "planned_sessions": "jsonb"}

        _insert_athlete(engine, ids, stamp, "mig10@example.com")
        _insert_planning_rows(engine, ids, coach, stamp)
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM sessions WHERE id = :id"), {"id": ids["session"]})
        assert _count(engine, "planned_sessions", "WHERE accepted_session_id IS NULL") == 1
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :id"), {"id": coach})
        assert _count(engine, "group_plans") == 0
        assert (
            _count(
                engine,
                "planned_sessions",
                "WHERE group_id IS NULL AND created_by_user_id IS NULL AND status = 'accepted'",
            )
            == 1
        )
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM athletes WHERE id = :id"), {"id": ids["athlete"]})
        assert _count(engine, "planned_sessions") == 0

        command.downgrade(cfg, "0009")
        assert _tables(postgres_url).isdisjoint(PLANNING_TABLES)
        assert _tables(postgres_url) >= PHASE5_TABLES
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0011: Phase 6 integrations (docs/DATA_MODEL.md "Phase 6") ----------------------------------

PHASE6_TABLES = {"import_batches", "wearable_workouts", "recovery_metrics", "coach_qa_audit"}


def _insert_phase6_rows(engine: Any, ids: dict[str, uuid.UUID], stamp: datetime) -> None:
    """A session, an import batch, a workout linked to the session, a recovery value and an
    audit row of `ids["athlete"]`."""
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO sessions (id, athlete_id, session_date, sport, original_text, "
                "overall_confidence, source, created_at, updated_at) "
                "VALUES (:id, :a, '2026-10-05', 'tennis', '', 0.9, 'wearable', :t, :t)"
            ),
            {"id": ids["session"], "a": ids["athlete"], "t": stamp},
        )
        conn.execute(
            text(
                "INSERT INTO import_batches (id, athlete_id, source_app, kind, counts, "
                "created_at, updated_at) VALUES (:id, :a, 'apple_health', 'file', "
                "CAST(:c AS jsonb), :t, :t)"
            ),
            {"id": ids["batch"], "a": ids["athlete"], "c": '{"workouts_new": 2}', "t": stamp},
        )
        for key, workout_id, linked in (("k1", ids["workout"], ids["session"]),
                                        ("k2", ids["workout2"], None)):  # fmt: skip
            conn.execute(
                text(
                    "INSERT INTO wearable_workouts (id, athlete_id, source_app, source_key, "
                    "workout_type, family, start_at, end_at, local_date, duration_min, source, "
                    "confidence, status, linked_session_id, import_batch_id, created_at, "
                    "updated_at) VALUES (:id, :a, 'apple_health', :k, 'tennis', 'tennis', :t, "
                    ":t, '2026-10-05', 60, 'wearable', 0.9, :s, :l, :b, :t, :t)"
                ),
                {
                    "id": workout_id,
                    "a": ids["athlete"],
                    "k": key,
                    "s": "linked" if linked else "unreviewed",
                    "l": linked,
                    "b": ids["batch"],
                    "t": stamp,
                },
            )
        conn.execute(
            text(
                "INSERT INTO recovery_metrics (id, athlete_id, metric, date, value, source_app, "
                "source, confidence, import_batch_id, created_at, updated_at) VALUES (:id, :a, "
                "'resting_hr', '2026-10-05', 52, 'apple_health', 'wearable', 0.9, :b, :t, :t)"
            ),
            {"id": ids["recovery"], "a": ids["athlete"], "b": ids["batch"], "t": stamp},
        )
        conn.execute(
            text(
                "INSERT INTO coach_qa_audit (id, athlete_id, status, prompt_version, n_facts, "
                "n_citations, latency_ms, attempts, created_at, updated_at) VALUES (:id, :a, "
                "'answered', '1.0.0', 10, 1, 20, 1, :t, :t)"
            ),
            {"id": ids["audit"], "a": ids["athlete"], "t": stamp},
        )


def test_migration_0011_creates_the_phase6_tables_and_is_reversible(postgres_url: str) -> None:
    """0010 -> 0011 adds the opt-in columns (existing athletes opted out) and the four Phase 6
    tables exactly as the ORM declares them (no drift); one workout per session (unique link
    columns); deleting the session unlinks the workout; deleting the batch keeps the data;
    deleting the athlete removes every Phase 6 row; 0011 -> 0010 drops it all."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    names = ("user", "athlete", "session", "batch", "workout", "workout2", "recovery", "audit")
    ids = {name: uuid.uuid4() for name in names}
    stamp = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0010")
        _insert_athlete(engine, ids, stamp, "mig11@example.com")
        assert _tables(postgres_url).isdisjoint(PHASE6_TABLES)
        command.upgrade(cfg, "0011")
        assert _tables(postgres_url) >= PHASE6_TABLES | PLANNING_TABLES | PHASE5_TABLES
        # The ORM models are the head schema: compare there (0012 later added
        # `rate_limit_events`, 0013 `job_runs`), and come back to 0011 for the rest of this test.
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        command.downgrade(cfg, "0011")
        with engine.connect() as conn:
            opt_in = conn.execute(
                text("SELECT ai_coach_opt_in, ai_coach_opt_in_at FROM athletes WHERE id = :id"),
                {"id": ids["athlete"]},
            ).one()
        assert tuple(opt_in) == (False, None)

        inspector = inspect(engine)
        fk_actions = {
            (table, fk["constrained_columns"][0]): (
                fk["referred_table"],
                str(fk["options"].get("ondelete", "")).upper(),
            )
            for table in PHASE6_TABLES
            for fk in inspector.get_foreign_keys(table)
        }
        assert fk_actions == {
            ("import_batches", "athlete_id"): ("athletes", "CASCADE"),
            ("wearable_workouts", "athlete_id"): ("athletes", "CASCADE"),
            ("wearable_workouts", "linked_session_id"): ("sessions", "SET NULL"),
            ("wearable_workouts", "created_session_id"): ("sessions", "SET NULL"),
            ("wearable_workouts", "import_batch_id"): ("import_batches", "SET NULL"),
            ("recovery_metrics", "athlete_id"): ("athletes", "CASCADE"),
            ("recovery_metrics", "import_batch_id"): ("import_batches", "SET NULL"),
            ("coach_qa_audit", "athlete_id"): ("athletes", "CASCADE"),
        }
        audit_columns = set(_columns(postgres_url, "coach_qa_audit"))
        assert audit_columns == {
            "id",
            "athlete_id",
            "status",
            "redirect_kind",
            "prompt_version",
            "model",
            "n_facts",
            "n_citations",
            "latency_ms",
            "attempts",
            "created_at",
            "updated_at",
        }  # fmt: skip  (no question or answer text)
        assert "file_name" not in _columns(postgres_url, "import_batches")

        _insert_phase6_rows(engine, ids, stamp)
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(
                text("UPDATE wearable_workouts SET linked_session_id = :s WHERE id = :id"),
                {"s": ids["session"], "id": ids["workout2"]},
            )
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(
                text("UPDATE wearable_workouts SET source_key = 'k1' WHERE id = :id"),
                {"id": ids["workout2"]},
            )
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM sessions WHERE id = :id"), {"id": ids["session"]})
        assert _count(engine, "wearable_workouts", "WHERE linked_session_id IS NULL") == 2
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM import_batches WHERE id = :id"), {"id": ids["batch"]})
        assert _count(engine, "wearable_workouts", "WHERE import_batch_id IS NULL") == 2
        assert _count(engine, "recovery_metrics", "WHERE import_batch_id IS NULL") == 1
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM athletes WHERE id = :id"), {"id": ids["athlete"]})
        for table in PHASE6_TABLES:
            assert _count(engine, table) == 0, table

        command.downgrade(cfg, "0010")
        assert _tables(postgres_url).isdisjoint(PHASE6_TABLES)
        assert {"ai_coach_opt_in", "ai_coach_opt_in_at"}.isdisjoint(
            _columns(postgres_url, "athletes")
        )
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0012: the shared rate-limit store (launch readiness R1) ------------------------------------


def test_migration_0012_creates_rate_limit_events_and_is_reversible(postgres_url: str) -> None:
    """0011 -> 0012 adds `rate_limit_events` exactly as the ORM declares it (no drift): a hashed
    bucket, a scope and a time, no owner or identifier column, with the (bucket, created_at)
    and created_at indexes; 0012 -> 0011 drops it."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0011")
        assert "rate_limit_events" not in _tables(postgres_url)
        command.upgrade(cfg, "0012")
        # The ORM models are the head schema: compare there (0013 later added `job_runs`),
        # and come back to 0012 for the rest of this test.
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        command.downgrade(cfg, "0012")
        columns = _columns(postgres_url, "rate_limit_events")
        assert set(columns) == {"id", "bucket", "scope", "created_at"}
        assert all(not column["nullable"] for column in columns.values())
        assert _index_names(postgres_url, "rate_limit_events") >= {
            "ix_rate_limit_events_bucket_created_at",
            "ix_rate_limit_events_created_at",
        }
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO rate_limit_events (id, bucket, scope, created_at) "
                    "VALUES (:id, :bucket, 'login', now())"
                ),
                {"id": uuid.uuid4(), "bucket": "0" * 64},
            )
        assert _count(engine, "rate_limit_events") == 1

        command.downgrade(cfg, "0011")
        assert "rate_limit_events" not in _tables(postgres_url)
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0013: the daily job's run marker (launch readiness R3) -------------------------------------


def test_migration_0013_creates_job_runs_and_is_reversible(postgres_url: str) -> None:
    """0012 -> 0013 adds `job_runs` exactly as the ORM declares it (no drift): name, times,
    status and JSONB counts, no owner or text column, with the (name, started_at) index;
    0013 -> 0012 drops it."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0012")
        assert "job_runs" not in _tables(postgres_url)
        command.upgrade(cfg, "0013")
        # The ORM models are the head schema: compare there (0014 later added
        # `account_deletions`), and come back to 0013 for the rest of this test.
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        command.downgrade(cfg, "0013")
        columns = _columns(postgres_url, "job_runs")
        assert set(columns) == {"id", "name", "started_at", "finished_at", "status", "counts"}
        nullable = {name for name, column in columns.items() if column["nullable"]}
        assert nullable == {"finished_at", "counts"}
        assert "ix_job_runs_name_started_at" in _index_names(postgres_url, "job_runs")
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO job_runs (id, name, started_at, status, counts) "
                    "VALUES (:id, 'daily', now(), 'success', CAST(:counts AS jsonb))"
                ),
                {"id": uuid.uuid4(), "counts": '{"parse_runs_scrubbed": 0}'},
            )
        assert _count(engine, "job_runs") == 1

        command.downgrade(cfg, "0012")
        assert "job_runs" not in _tables(postgres_url)
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0014: the deletion ledger (launch readiness, backups and deletion) ------------------------


def test_migration_0014_creates_account_deletions_and_is_reversible(postgres_url: str) -> None:
    """0013 -> 0014 adds `account_deletions` exactly as the ORM declares it (no drift): an id,
    the deleted user's id (no foreign key, no email or name) and the time, with the user_id
    and deleted_at indexes; 0014 -> 0013 drops it."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0013")
        assert "account_deletions" not in _tables(postgres_url)
        command.upgrade(cfg, "0014")
        # The ORM models are the head schema: compare there (0015 later added the unique
        # `sessions.parse_run_id` index), and come back to 0014 for the rest of this test.
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        command.downgrade(cfg, "0014")
        columns = _columns(postgres_url, "account_deletions")
        assert set(columns) == {"id", "user_id", "deleted_at"}
        assert all(not column["nullable"] for column in columns.values())
        assert _index_names(postgres_url, "account_deletions") >= {
            "ix_account_deletions_user_id",
            "ix_account_deletions_deleted_at",
        }
        inspector_engine = create_engine(postgres_url)
        try:
            assert inspect(inspector_engine).get_foreign_keys("account_deletions") == []
        finally:
            inspector_engine.dispose()
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO account_deletions (id, user_id, deleted_at) "
                    "VALUES (:id, :user_id, now())"
                ),
                {"id": uuid.uuid4(), "user_id": uuid.uuid4()},
            )
        assert _count(engine, "account_deletions") == 1

        command.downgrade(cfg, "0013")
        assert "account_deletions" not in _tables(postgres_url)
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0015: one parse run backs at most one session (hardening H1) --------------------------------


def test_migration_0015_detaches_duplicates_adds_the_unique_index_and_is_reversible(
    postgres_url: str,
) -> None:
    """0014 -> 0015 keeps, per parse run, the earliest session's reference (`created_at`, then
    `id`) and clears the later duplicates' `parse_run_id` (no row deleted), then adds the
    partial unique index (no drift); a second session on the same run is then refused while
    sessions without a run stay unlimited. 0015 -> 0014 drops the index."""
    from app.db.models import ParseRun

    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0014")
        assert "uq_sessions_parse_run_id" not in _index_names(postgres_url, "sessions")
        early = datetime(2026, 10, 1, 8, 0, tzinfo=UTC)
        later = datetime(2026, 10, 2, 8, 0, tzinfo=UTC)
        # The user and athlete rows by SQL: the head ORM `User` has columns 0014 lacks (0017).
        mig_ids = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
        _insert_athlete(engine, mig_ids, early, "mig15@example.com")
        with Session(engine) as db:
            # Not `db.get(Athlete, ...)`: the head ORM `Athlete` has a column 0014 lacks
            # (0020 `secondary_sports`); only its id is needed here.
            athlete_id = mig_ids["athlete"]
            runs = [
                ParseRun(athlete_id=athlete_id, input_text=f"run {n}", model="fake",
                         prompt_version="1", kb_version="1", status="success", latency_ms=1,
                         attempts=1)
                for n in range(2)
            ]  # fmt: skip
            db.add_all(runs)
            db.flush()

            def session(run: ParseRun | None, created: datetime) -> uuid.UUID:
                # By SQL: the head ORM `TrainingSession` has columns 0014 lacks (0030
                # `start_time` and the effort ratings).
                session_id = uuid.uuid4()
                db.execute(
                    text(
                        "INSERT INTO sessions (id, athlete_id, session_date, sport, "
                        "original_text, parse_run_id, overall_confidence, source, created_at, "
                        "updated_at) VALUES (:id, :a, '2026-10-01', 'tennis', 't', :run, 0.8, "
                        "'reported', :t, :t)"
                    ),
                    {
                        "id": session_id,
                        "a": athlete_id,
                        "run": None if run is None else run.id,
                        "t": created,
                    },
                )
                return session_id

            # Inserted in this order so the kept (earliest) session is not the first row.
            duplicate_a = session(runs[0], later)
            kept = session(runs[0], early)
            duplicate_b = session(runs[0], later)
            single = session(runs[1], later)
            session(None, early)
            session(None, early)
            db.commit()
            ids = {
                "kept": kept, "a": duplicate_a, "b": duplicate_b,
                "single": single, "run0": runs[0].id, "run1": runs[1].id,
            }  # fmt: skip

        command.upgrade(cfg, "0015")
        # Drift against the current models is checked at head below: later revisions (0016:
        # provider connections) add tables the 0015 schema cannot have.
        assert "uq_sessions_parse_run_id" in _index_names(postgres_url, "sessions")
        assert _count(engine, "sessions") == 6
        with Session(engine) as db:
            refs = dict(db.execute(select(TrainingSession.id, TrainingSession.parse_run_id)).all())
        assert refs[ids["kept"]] == ids["run0"]
        assert refs[ids["single"]] == ids["run1"]
        assert refs[ids["a"]] is None and refs[ids["b"]] is None
        assert _count(engine, "parse_runs", "WHERE input_text IS NOT NULL") == 2

        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(
                text("UPDATE sessions SET parse_run_id = :run WHERE id = :id"),
                {"run": ids["run0"], "id": ids["a"]},
            )

        command.downgrade(cfg, "0014")
        assert "uq_sessions_parse_run_id" not in _index_names(postgres_url, "sessions")
        with engine.begin() as conn:  # duplicates are allowed again below 0015
            conn.execute(
                text("UPDATE sessions SET parse_run_id = :run WHERE id = :id"),
                {"run": ids["run0"], "id": ids["a"]},
            )
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0016: provider connections (integrations J2) ------------------------------------------------


def _insert_connection(
    engine: Any, athlete_id: uuid.UUID, status: str, external: str = "10129"
) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO provider_connections (id, athlete_id, provider, external_user_id, "
                "access_token_enc, scopes, status, connected_at, created_at, updated_at) "
                "VALUES (:id, :a, 'whoop', :e, 'ciphertext', 'offline', :s, now(), now(), now())"
            ),
            {"id": uuid.uuid4(), "a": athlete_id, "e": external, "s": status},
        )


def test_migration_0016_adds_provider_connections_and_is_reversible(postgres_url: str) -> None:
    """0015 -> 0016 adds `wearable_workouts.source_deleted_at` (existing workouts: null), the
    `provider_connections` and `oauth_states` tables; the partial unique index refuses two
    `active` connections to the same provider account but allows an active one next to one in
    `error`. 0016 -> 0015 drops both tables and the column and keeps every workout; head again
    has no drift."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    names = ("user", "athlete", "session", "batch", "workout", "workout2", "recovery", "audit")
    ids = {name: uuid.uuid4() for name in names}
    stamp = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0015")
        assert "source_deleted_at" not in _columns(postgres_url, "wearable_workouts")
        assert not {"provider_connections", "oauth_states"} & _tables(postgres_url)
        _insert_athlete(engine, ids, stamp, "mig16@example.com")
        _insert_phase6_rows(engine, ids, stamp)
        other = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
        _insert_athlete(engine, other, stamp, "mig16b@example.com")
        third = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
        _insert_athlete(engine, third, stamp, "mig16c@example.com")
        assert _count(engine, "wearable_workouts") == 2

        command.upgrade(cfg, "0016")
        assert {"provider_connections", "oauth_states"} <= _tables(postgres_url)
        assert _columns(postgres_url, "wearable_workouts")["source_deleted_at"]["nullable"]
        assert _count(engine, "wearable_workouts") == 2
        assert _count(engine, "wearable_workouts", "WHERE source_deleted_at IS NULL") == 2
        assert "uq_provider_connections_provider_external_user_id_active" in _index_names(
            postgres_url, "provider_connections"
        )

        _insert_connection(engine, ids["athlete"], "active")
        with pytest.raises(IntegrityError):
            _insert_connection(engine, other["athlete"], "active")
        _insert_connection(engine, other["athlete"], "error")  # active + error: allowed
        _insert_connection(engine, third["athlete"], "revoked")
        assert _count(engine, "provider_connections") == 3
        with pytest.raises(IntegrityError):  # one connection per athlete and provider
            _insert_connection(engine, ids["athlete"], "error", external="other-account")

        command.downgrade(cfg, "0015")
        assert not {"provider_connections", "oauth_states"} & _tables(postgres_url)
        assert "source_deleted_at" not in _columns(postgres_url, "wearable_workouts")
        assert _count(engine, "wearable_workouts") == 2
        assert _count(engine, "recovery_metrics") == 1

        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0017: email verification, link tokens, legal acceptance (launch final L1) ------------------


def _insert_auth_token(engine: Any, user_id: uuid.UUID, token_hash: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO auth_tokens (id, user_id, purpose, token_hash, expires_at, "
                "created_at, updated_at) "
                "VALUES (:id, :u, 'verify_email', :h, now(), now(), now())"
            ),
            {"id": uuid.uuid4(), "u": user_id, "h": token_hash},
        )


def test_migration_0017_adds_verification_and_tokens_and_is_reversible(postgres_url: str) -> None:
    """0016 -> 0017 adds the nullable `users` columns (an existing account stays unverified
    with no recorded acceptance) and `auth_tokens` (unique hash, cascades with the user).
    0017 -> 0016 drops them and keeps every user; head again has no drift."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    ids = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
    other = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
    stamp = datetime(2026, 10, 12, 12, 0, tzinfo=UTC)
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0016")
        _insert_athlete(engine, ids, stamp, "mig17@example.com")
        assert "email_verified_at" not in _columns(postgres_url, "users")

        command.upgrade(cfg, "0017")
        columns = _columns(postgres_url, "users")
        for name in ("email_verified_at", "terms_accepted_at", "terms_version", "privacy_version"):
            assert columns[name]["nullable"], name
        assert _count(engine, "users", "WHERE email_verified_at IS NULL") == 1
        assert _count(engine, "users", "WHERE terms_accepted_at IS NULL") == 1
        assert "auth_tokens" in _tables(postgres_url)
        assert {"ix_auth_tokens_user_id_purpose", "ix_auth_tokens_expires_at"} <= _index_names(
            postgres_url, "auth_tokens"
        )

        _insert_auth_token(engine, ids["user"], "a" * 64)
        with pytest.raises(IntegrityError):  # the hash is unique
            _insert_auth_token(engine, ids["user"], "a" * 64)
        _insert_athlete(engine, other, stamp, "mig17b@example.com")
        _insert_auth_token(engine, other["user"], "b" * 64)
        with engine.begin() as conn:  # tokens go with their user
            conn.execute(text("DELETE FROM users WHERE id = :id"), {"id": other["user"]})
        assert _count(engine, "auth_tokens") == 1

        command.downgrade(cfg, "0016")
        assert "auth_tokens" not in _tables(postgres_url)
        assert "email_verified_at" not in _columns(postgres_url, "users")
        assert _count(engine, "users") == 1

        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0018: grant acceptance (launch final L3) ---------------------------------------------------


def _insert_grant(
    engine: Any,
    grant_id: uuid.UUID,
    owner_athlete: uuid.UUID,
    owner_user: uuid.UUID,
    grantee: uuid.UUID | None,
    status: str,
    stamp: datetime,
) -> None:
    columns = "grantee_email_hash, " if grantee is None else ""
    values = "'" + "c" * 64 + "', " if grantee is None else ""
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO grants (id, owner_athlete_id, grantee_user_id, " + columns + "role, "
                "categories, purpose, starts_at, ends_at, status, digest, created_by_user_id, "
                "created_at, updated_at) VALUES (:id, :a, :g, " + values + "'coach', "
                "CAST('[\"training\"]' AS jsonb), 'Block', :t, :t, :s, false, :u, :t, :t)"
            ),
            {"id": grant_id, "a": owner_athlete, "g": grantee, "u": owner_user, "s": status,
             "t": stamp},
        )  # fmt: skip


def test_migration_0018_adds_acceptance_backfills_accepted_and_is_reversible(
    postgres_url: str,
) -> None:
    """0017 -> 0018: `grantee_user_id` nullable, the hash / hint / accepted_at / declined_at
    columns, the hash index, and every existing grant backfilled as accepted at its creation.
    0018 -> 0017: unattached invitations deleted, attached unanswered or declined grants revoked,
    accepted grants untouched; head again has no drift."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    owner = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
    coach = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
    stamp = datetime(2026, 10, 12, 12, 0, tzinfo=UTC)
    old, waiting, pending, declined = (uuid.uuid4() for _ in range(4))
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0017")
        _insert_athlete(engine, owner, stamp, "mig18@example.com")
        _insert_athlete(engine, coach, stamp, "mig18c@example.com")
        _insert_grant(engine, old, owner["athlete"], owner["user"], coach["user"], "active", stamp)

        command.upgrade(cfg, "0018")
        columns = _columns(postgres_url, "grants")
        assert columns["grantee_user_id"]["nullable"]
        for name in ("grantee_email_hash", "grantee_email_hint", "accepted_at", "declined_at"):
            assert columns[name]["nullable"], name
        assert "ix_grants_grantee_email_hash" in _index_names(postgres_url, "grants")
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT status, accepted_at, created_at FROM grants WHERE id = :id"),
                {"id": old},
            ).one()
        assert row.status == "active" and row.accepted_at == row.created_at
        # The ORM models are the head schema: compare there (0019 later added `import_jobs`),
        # and come back to 0018 for the rest of this test.
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        command.downgrade(cfg, "0018")

        _insert_grant(
            engine, waiting, owner["athlete"], owner["user"], None, "pending_acceptance", stamp
        )
        _insert_grant(
            engine,
            pending,
            owner["athlete"],
            owner["user"],
            coach["user"],
            "pending_acceptance",
            stamp,
        )
        _insert_grant(
            engine, declined, owner["athlete"], owner["user"], coach["user"], "declined", stamp
        )

        command.downgrade(cfg, "0017")
        assert "accepted_at" not in _columns(postgres_url, "grants")
        assert not _columns(postgres_url, "grants")["grantee_user_id"]["nullable"]
        with engine.connect() as conn:
            statuses = dict(conn.execute(text("SELECT id, status FROM grants")).all())
        assert statuses == {old: "active", pending: "revoked", declined: "revoked"}

        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0019: background import jobs (launch final L4) --------------------------------------------


def test_migration_0019_creates_import_jobs_and_is_reversible(postgres_url: str) -> None:
    """0018 -> 0019 adds `import_jobs` exactly as the ORM declares it (no drift): owner, source,
    status, JSONB counts, error code, batch (SET NULL) and times; no file name or content
    column; the athlete and (status, created_at) indexes. Deleting the athlete cascades, deleting
    the batch nulls `batch_id`. 0019 -> 0018 drops the table and leaves the batch alone."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    ids = {"user": uuid.uuid4(), "athlete": uuid.uuid4(), "batch": uuid.uuid4()}
    stamp = datetime(2026, 10, 13, 12, 0, tzinfo=UTC)
    job, other = uuid.uuid4(), uuid.uuid4()
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0018")
        assert "import_jobs" not in _tables(postgres_url)
        command.upgrade(cfg, "0019")
        # The ORM models are the head schema (0020 added `athletes.secondary_sports`, 0021 the
        # team tables): compare there, then come back to 0019 for the rest of this test.
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        command.downgrade(cfg, "0019")
        columns = _columns(postgres_url, "import_jobs")
        assert set(columns) == {
            "id",
            "athlete_id",
            "source_app",
            "status",
            "counts",
            "error_code",
            "batch_id",
            "finished_at",
            "created_at",
            "updated_at",
        }
        nullable = {name for name, column in columns.items() if column["nullable"]}
        assert nullable == {"counts", "error_code", "batch_id", "finished_at"}
        assert {"ix_import_jobs_athlete_id", "ix_import_jobs_status_created_at"} <= (
            _index_names(postgres_url, "import_jobs")
        )
        _insert_athlete(engine, ids, stamp, "mig19@example.com")
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO import_batches (id, athlete_id, source_app, kind, counts, "
                    "created_at, updated_at) VALUES (:id, :a, 'apple_health', 'file', "
                    "CAST('{}' AS jsonb), :t, :t)"
                ),
                {"id": ids["batch"], "a": ids["athlete"], "t": stamp},
            )
            for job_id, batch in ((job, ids["batch"]), (other, None)):
                conn.execute(
                    text(
                        "INSERT INTO import_jobs (id, athlete_id, source_app, status, counts, "
                        "batch_id, finished_at, created_at, updated_at) VALUES (:id, :a, "
                        "'apple_health', 'done', CAST(:c AS jsonb), :b, :t, :t, :t)"
                    ),
                    {"id": job_id, "a": ids["athlete"], "c": '{"skipped": 0}', "b": batch,
                     "t": stamp},
                )  # fmt: skip
            conn.execute(text("DELETE FROM import_batches WHERE id = :id"), {"id": ids["batch"]})
            assert (
                conn.execute(
                    text("SELECT batch_id FROM import_jobs WHERE id = :id"), {"id": job}
                ).scalar_one()
                is None
            )
        assert _count(engine, "import_jobs") == 2

        command.downgrade(cfg, "0018")
        assert "import_jobs" not in _tables(postgres_url)
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO import_jobs (id, athlete_id, source_app, status, created_at, "
                    "updated_at) VALUES (:id, :a, 'apple_health', 'processing', :t, :t)"
                ),
                {"id": uuid.uuid4(), "a": ids["athlete"], "t": stamp},
            )
            conn.execute(text("DELETE FROM users WHERE id = :id"), {"id": ids["user"]})
        assert _count(engine, "athletes") == 0
        assert _count(engine, "import_jobs") == 0  # ON DELETE CASCADE with the athlete
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0021: Phase 7b organizations, teams, seasons, memberships, team-scoped grants ------------

PHASE7B_TEAM_TABLES = {"organizations", "teams", "seasons", "memberships"}


def test_migration_0021_creates_team_tables_and_downgrade_revokes_team_grants(
    postgres_url: str,
) -> None:
    """0020 -> 0021 adds the four team tables and `grants.team_id` / `ended_by_membership_id`
    exactly as the ORM declares them (no drift), with RESTRICT from memberships and grants to
    teams, CASCADE from seasons to teams and from memberships to users, and the partial unique
    index over non-ended memberships. 0021 -> 0020 first revokes every live team-scoped grant
    (a personal grant is untouched), then drops the columns and tables; up again is clean."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    owner = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
    coach = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
    stamp = datetime(2026, 10, 28, 12, 0, tzinfo=UTC)
    org, team, season = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    member, coach_member = uuid.uuid4(), uuid.uuid4()
    personal, scoped, scoped_declined = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0020")
        assert _tables(postgres_url).isdisjoint(PHASE7B_TEAM_TABLES)
        command.upgrade(cfg, "0021")
        assert _tables(postgres_url) >= PHASE7B_TEAM_TABLES
        assert {"team_id", "ended_by_membership_id"} <= set(_columns(postgres_url, "grants"))
        assert "ix_grants_team_id_status" in _index_names(postgres_url, "grants")
        assert {"ux_memberships_team_user_open", "ux_memberships_team_invite_open"} <= (
            _index_names(postgres_url, "memberships")
        )
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        command.downgrade(cfg, "0021")
        fks = {
            (table, fk["constrained_columns"][0]): str(fk["options"].get("ondelete", "")).upper()
            for table in ("memberships", "grants", "seasons", "teams", "organizations")
            for fk in inspect(engine).get_foreign_keys(table)
        }
        assert fks[("memberships", "team_id")] == "RESTRICT"
        assert fks[("memberships", "organization_id")] == "RESTRICT"
        assert fks[("memberships", "user_id")] == "CASCADE"
        assert fks[("memberships", "invited_by_user_id")] == "SET NULL"
        assert fks[("grants", "team_id")] == "RESTRICT"
        assert fks[("grants", "ended_by_membership_id")] == "SET NULL"
        assert fks[("seasons", "team_id")] == "CASCADE"
        assert fks[("teams", "organization_id")] == "RESTRICT"
        assert fks[("organizations", "created_by_user_id")] == "SET NULL"

        _insert_athlete(engine, owner, stamp, "mig21@example.com")
        _insert_athlete(engine, coach, stamp, "mig21c@example.com")
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO organizations (id, name, created_by_user_id, created_at, "
                     "updated_at) VALUES (:id, 'Club', :u, :t, :t)"),
                {"id": org, "u": owner["user"], "t": stamp},
            )  # fmt: skip
            conn.execute(
                text("INSERT INTO teams (id, organization_id, name, created_at, updated_at) "
                     "VALUES (:id, :o, 'First', :t, :t)"),
                {"id": team, "o": org, "t": stamp},
            )  # fmt: skip
            conn.execute(
                text("INSERT INTO seasons (id, team_id, name, starts_on, ends_on, created_at, "
                     "updated_at) VALUES (:id, :tm, 'Autumn', '2026-09-01', '2026-12-01', :t, :t)"),
                {"id": season, "tm": team, "t": stamp},
            )  # fmt: skip
            for membership_id, person, role in (
                (member, owner, "athlete"),
                (coach_member, coach, "coach"),
            ):
                conn.execute(
                    text("INSERT INTO memberships (id, organization_id, team_id, user_id, role, "
                         "status, accepted_at, valid_from, created_at, updated_at) VALUES (:id, "
                         ":o, :tm, :u, :r, 'active', :t, :t, :t, :t)"),
                    {"id": membership_id, "o": org, "tm": team, "u": person["user"], "r": role,
                     "t": stamp},
                )  # fmt: skip
            # A second open membership of the same person in the same team is refused.
            with pytest.raises(IntegrityError), conn.begin_nested():
                conn.execute(
                    text("INSERT INTO memberships (id, organization_id, team_id, user_id, "
                         "role, status, created_at, updated_at) VALUES (:id, :o, :tm, :u, "
                         "'coach', 'invited', :t, :t)"),
                    {"id": uuid.uuid4(), "o": org, "tm": team, "u": owner["user"],
                     "t": stamp},
                )  # fmt: skip
        _insert_grant(engine, personal, owner["athlete"], owner["user"], coach["user"], "active",
                      stamp)  # fmt: skip
        _insert_grant(engine, scoped, owner["athlete"], owner["user"], coach["user"], "active",
                      stamp)  # fmt: skip
        _insert_grant(engine, scoped_declined, owner["athlete"], owner["user"], coach["user"],
                      "declined", stamp)  # fmt: skip
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE grants SET team_id = :tm WHERE id IN (:a, :b)"),
                {"tm": team, "a": scoped, "b": scoped_declined},
            )
            # RESTRICT: a team referenced by a grant or a membership cannot be deleted.
            with pytest.raises(IntegrityError), conn.begin_nested():
                conn.execute(text("DELETE FROM teams WHERE id = :id"), {"id": team})

        command.downgrade(cfg, "0020")
        assert _tables(postgres_url).isdisjoint(PHASE7B_TEAM_TABLES)
        assert "team_id" not in _columns(postgres_url, "grants")
        with engine.connect() as conn:
            rows = {
                row.id: (row.status, row.revoked_at)
                for row in conn.execute(text("SELECT id, status, revoked_at FROM grants"))
            }
        assert rows[personal] == ("active", None)
        assert rows[scoped][0] == "revoked" and rows[scoped][1] is not None
        assert rows[scoped_declined] == ("declined", None)

        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0022: Phase 7b T2b role column widths ----------------------------------------------------


def test_migration_0022_widens_roles_and_downgrade_only_narrows_sharing(postgres_url: str) -> None:
    """0021 -> 0022 widens `grants.role` and `memberships.role` to String 32 (no drift), so
    `sport_psychologist` (18 characters) fits. 0022 -> 0021 revokes every live grant in a T2b
    role or naming `nutrition` / `mental_health` (a declined one and an ordinary coach grant are
    untouched), renames the `sport_psychologist` grant role to `sport_psych`, deletes T2b-role
    memberships and narrows both columns back to String 16; up again is clean."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    owner = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
    pro = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
    stamp = datetime(2026, 10, 28, 12, 0, tzinfo=UTC)
    org, team, kept_member, psych_member = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    grants = {
        "coach": ("coach", '["training"]', "active"),
        "psych": ("sport_psychologist", '["wellness"]', "active"),
        "nutri": ("nutritionist", '["nutrition"]', "pending_acceptance"),
        "trainer": ("athletic_trainer", '["training"]', "active"),
        "physio_nutrition": ("physio", '["training", "nutrition"]', "active"),
        "declined": ("nutritionist", '["training"]', "declined"),
    }
    ids = {name: uuid.uuid4() for name in grants}
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0021")
        assert _columns(postgres_url, "grants")["role"]["type"].length == 16
        command.upgrade(cfg, "0022")
        for table in ("grants", "memberships"):
            assert _columns(postgres_url, table)["role"]["type"].length == 32
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        command.downgrade(cfg, "0022")

        _insert_athlete(engine, owner, stamp, "mig22@example.com")
        _insert_athlete(engine, pro, stamp, "mig22p@example.com")
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO organizations (id, name, created_at, updated_at) "
                     "VALUES (:id, 'Club', :t, :t)"),
                {"id": org, "t": stamp},
            )  # fmt: skip
            conn.execute(
                text("INSERT INTO teams (id, organization_id, name, created_at, updated_at) "
                     "VALUES (:id, :o, 'First', :t, :t)"),
                {"id": team, "o": org, "t": stamp},
            )  # fmt: skip
            for membership_id, person, role in (
                (kept_member, owner, "athlete"),
                (psych_member, pro, "sport_psychologist"),
            ):
                conn.execute(
                    text("INSERT INTO memberships (id, organization_id, team_id, user_id, role, "
                         "status, accepted_at, valid_from, created_at, updated_at) VALUES (:id, "
                         ":o, :tm, :u, :r, 'active', :t, :t, :t, :t)"),
                    {"id": membership_id, "o": org, "tm": team, "u": person["user"], "r": role,
                     "t": stamp},
                )  # fmt: skip
            for name, (role, categories, status) in grants.items():
                conn.execute(
                    text("INSERT INTO grants (id, owner_athlete_id, grantee_user_id, role, "
                         "categories, purpose, starts_at, ends_at, status, digest, "
                         "created_by_user_id, created_at, updated_at) VALUES (:id, :a, :g, :r, "
                         "CAST(:c AS jsonb), 'Block', :t, :t, :s, false, :u, :t, :t)"),
                    {"id": ids[name], "a": owner["athlete"], "g": pro["user"], "r": role,
                     "c": categories, "s": status, "u": owner["user"], "t": stamp},
                )  # fmt: skip

        command.downgrade(cfg, "0021")
        for table in ("grants", "memberships"):
            assert _columns(postgres_url, table)["role"]["type"].length == 16
        with engine.connect() as conn:
            rows = {
                row.id: (row.role, row.status, row.revoked_at)
                for row in conn.execute(text("SELECT id, role, status, revoked_at FROM grants"))
            }
            memberships = set(conn.execute(text("SELECT id FROM memberships")).scalars())
        assert rows[ids["coach"]] == ("coach", "active", None)
        assert rows[ids["declined"]] == ("nutritionist", "declined", None)
        for name in ("psych", "nutri", "trainer", "physio_nutrition"):
            assert rows[ids[name]][1] == "revoked" and rows[ids[name]][2] is not None, name
        assert rows[ids["psych"]][0] == "sport_psych"
        assert memberships == {kept_member}

        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0023: Phase 7b T3 records, restriction-summary recipients, audit events ------------------

PHASE7B_RECORD_TABLES = {"records", "restriction_summary_recipients", "audit_events"}


def test_migration_0023_creates_record_tables_widens_the_log_and_is_reversible(
    postgres_url: str,
) -> None:
    """0022 -> 0023 adds `records`, `restriction_summary_recipients` and `audit_events` exactly
    as the ORM declares them (no drift; CASCADE from the athlete, RESTRICT to the team, SET NULL
    from the author and the actor) and widens `access_log.category` to String 32, so a
    `restriction_summary` read can be logged. 0023 -> 0022 drops the three tables and the log
    rows whose category no longer fits (the reads of the dropped summaries), keeps every other
    log row, and narrows the column; up again is clean (up / down / up)."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    owner = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
    staff = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
    stamp = datetime(2026, 10, 28, 12, 0, tzinfo=UTC)
    org, team, record, recipient, event = (uuid.uuid4() for _ in range(5))
    kept_log, summary_log = uuid.uuid4(), uuid.uuid4()
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0022")
        assert _tables(postgres_url).isdisjoint(PHASE7B_RECORD_TABLES)
        assert _columns(postgres_url, "access_log")["category"]["type"].length == 16
        command.upgrade(cfg, "0023")
        assert _tables(postgres_url) >= PHASE7B_RECORD_TABLES
        assert _columns(postgres_url, "access_log")["category"]["type"].length == 32
        # The ORM models are the head schema (0024 added `users.primary_use`): compare there.
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        command.downgrade(cfg, "0023")
        fks = {
            (table, fk["constrained_columns"][0]): str(fk["options"].get("ondelete", "")).upper()
            for table in PHASE7B_RECORD_TABLES
            for fk in inspect(engine).get_foreign_keys(table)
        }
        assert fks[("records", "athlete_id")] == "CASCADE"
        assert fks[("records", "team_id")] == "RESTRICT"
        assert fks[("records", "author_user_id")] == "SET NULL"
        assert fks[("records", "approved_by_user_id")] == "SET NULL"
        assert fks[("restriction_summary_recipients", "record_id")] == "CASCADE"
        assert fks[("restriction_summary_recipients", "athlete_id")] == "CASCADE"
        assert fks[("restriction_summary_recipients", "recipient_user_id")] == "CASCADE"
        assert fks[("audit_events", "actor_user_id")] == "SET NULL"
        assert fks[("audit_events", "subject_athlete_id")] == "CASCADE"
        assert fks[("audit_events", "team_id")] == "SET NULL"

        _insert_athlete(engine, owner, stamp, "mig23@example.com")
        _insert_athlete(engine, staff, stamp, "mig23s@example.com")
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO organizations (id, name, created_at, updated_at) "
                     "VALUES (:id, 'Club', :t, :t)"),
                {"id": org, "t": stamp},
            )  # fmt: skip
            conn.execute(
                text("INSERT INTO teams (id, organization_id, name, created_at, updated_at) "
                     "VALUES (:id, :o, 'First', :t, :t)"),
                {"id": team, "o": org, "t": stamp},
            )  # fmt: skip
            conn.execute(
                text("INSERT INTO records (id, lineage_id, version, athlete_id, team_id, "
                     "record_type, status, event_at, author_user_id, approved_by_user_id, "
                     "approved_at, source, confidence, payload, created_at, updated_at) VALUES "
                     "(:id, :id, 1, :a, :tm, 'restriction_summary', 'approved', :t, :u, :u, :t, "
                     "'reported', 1.0, CAST(:p AS jsonb), :t, :t)"),
                {"id": record, "a": owner["athlete"], "tm": team, "u": staff["user"], "t": stamp,
                 "p": '{"lines": ["No serving"], "effective_from": "2026-10-28", '
                      '"ends_at": "2026-11-28"}'},
            )  # fmt: skip
            # One version per number in a lineage.
            with pytest.raises(IntegrityError), conn.begin_nested():
                conn.execute(
                    text("INSERT INTO records (id, lineage_id, version, athlete_id, "
                         "record_type, status, event_at, source, confidence, payload, "
                         "created_at, updated_at) VALUES (:id, :l, 1, :a, 'practice_note', "
                         "'draft', :t, 'reported', 1.0, CAST('{}' AS jsonb), :t, :t)"),
                    {"id": uuid.uuid4(), "l": record, "a": owner["athlete"], "t": stamp},
                )  # fmt: skip
            conn.execute(
                text("INSERT INTO restriction_summary_recipients (id, record_id, athlete_id, "
                     "recipient_user_id, created_at, updated_at) VALUES (:id, :r, :a, :u, :t, "
                     ":t)"),
                {"id": recipient, "r": record, "a": owner["athlete"], "u": staff["user"],
                 "t": stamp},
            )  # fmt: skip
            conn.execute(
                text("INSERT INTO audit_events (id, actor_user_id, subject_athlete_id, team_id, "
                     "action, outcome, object_type, object_id, created_at, updated_at) VALUES "
                     "(:id, :u, :a, :tm, 'record_read', 'allowed', 'record', :r, :t, :t)"),
                {"id": event, "u": staff["user"], "a": owner["athlete"], "tm": team,
                 "r": record, "t": stamp},
            )  # fmt: skip
            for log_id, category in ((kept_log, "training"), (summary_log, "restriction_summary")):
                conn.execute(
                    text("INSERT INTO access_log (id, owner_athlete_id, viewer_user_id, "
                         "category, endpoint, created_at, updated_at) VALUES (:id, :a, :u, :c, "
                         "'/api/v1/records/{record_id}', :t, :t)"),
                    {"id": log_id, "a": owner["athlete"], "u": staff["user"], "c": category,
                     "t": stamp},
                )  # fmt: skip
            # RESTRICT: a team referenced by a record cannot be deleted.
            with pytest.raises(IntegrityError), conn.begin_nested():
                conn.execute(text("DELETE FROM teams WHERE id = :id"), {"id": team})

        command.downgrade(cfg, "0022")
        assert _tables(postgres_url).isdisjoint(PHASE7B_RECORD_TABLES)
        assert _columns(postgres_url, "access_log")["category"]["type"].length == 16
        with engine.connect() as conn:
            logs = set(conn.execute(text("SELECT id FROM access_log")).scalars())
        assert logs == {kept_log}

        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        command.downgrade(cfg, "0022")
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0024: Phase 7b T5 `users.primary_use` --------------------------------------------------


def test_migration_0024_adds_primary_use_defaulting_to_athlete_and_is_reversible(
    postgres_url: str,
) -> None:
    """0023 -> 0024 adds `users.primary_use` NOT NULL String(16) with server default
    `'athlete'`: an account created before it reads `athlete`, and an insert that omits the
    column gets `athlete` too; no drift at head. 0024 -> 0023 drops only that column (the
    account stays); up again is clean (up / down / up)."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    before = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
    after = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
    stamp = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0023")
        assert "primary_use" not in _columns(postgres_url, "users")
        _insert_athlete(engine, before, stamp, "mig24a@example.com")

        command.upgrade(cfg, "0024")
        column = _columns(postgres_url, "users")["primary_use"]
        assert column["nullable"] is False
        assert column["type"].length == 16
        assert "athlete" in str(column["default"])
        # The ORM models are the head schema (0025 added `audit_events.seq` and changed a
        # foreign key): compare there, as the 0023 test does.
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        command.downgrade(cfg, "0024")
        _insert_athlete(engine, after, stamp, "mig24b@example.com")
        with engine.begin() as conn:
            rows = conn.execute(text("SELECT id, primary_use FROM users")).all()
            stored = {row.id: row.primary_use for row in rows}
            assert stored == {before["user"]: "athlete", after["user"]: "athlete"}
            conn.execute(
                text("UPDATE users SET primary_use = 'guardian' WHERE id = :id"),
                {"id": after["user"]},
            )
            with pytest.raises(IntegrityError), conn.begin_nested():
                conn.execute(
                    text("UPDATE users SET primary_use = NULL WHERE id = :id"),
                    {"id": before["user"]},
                )

        command.downgrade(cfg, "0023")
        assert "primary_use" not in _columns(postgres_url, "users")
        with engine.connect() as conn:
            users = set(conn.execute(text("SELECT id FROM users")).scalars())
        assert users == {before["user"], after["user"]}

        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        with engine.connect() as conn:
            uses = set(conn.execute(text("SELECT primary_use FROM users")).scalars())
        assert uses == {"athlete"}  # the downgrade dropped the stored choice
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0025: Phase 7b review `audit_events.seq`, `memberships.user_id` SET NULL ----------------


def test_migration_0025_numbers_audit_rows_sets_null_on_membership_users_and_is_reversible(
    postgres_url: str,
) -> None:
    """0024 -> 0025 adds `audit_events.seq` BIGINT NOT NULL, numbering existing rows in
    (`created_at`, `id`) order, backed by the sequence `audit_events_seq` (the column's server
    default, continuing after the backfill), and turns `memberships.user_id`'s foreign key into
    ON DELETE SET NULL: deleting a user keeps their (ended) membership row with `user_id` NULL.
    No drift at head. 0025 -> 0024 drops the column and the sequence and restores CASCADE;
    up / down / up is clean."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    person = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
    early, late = datetime(2026, 11, 1, tzinfo=UTC), datetime(2026, 11, 2, tzinfo=UTC)
    org, team, membership = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    # Two rows share `created_at`; `id` breaks the tie in the backfill.
    first, second = sorted([uuid.uuid4(), uuid.uuid4()], key=str)
    third = uuid.uuid4()
    engine = create_engine(postgres_url)

    def fk_ondelete() -> str:
        for fk in inspect(engine).get_foreign_keys("memberships"):
            if fk["constrained_columns"] == ["user_id"]:
                return str(fk["options"].get("ondelete", "")).upper()
        raise AssertionError("no memberships.user_id foreign key")

    try:
        command.upgrade(cfg, "0024")
        assert fk_ondelete() == "CASCADE"
        _insert_athlete(engine, person, early, "mig25@example.com")
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO organizations (id, name, created_at, updated_at) "
                     "VALUES (:id, 'Club', :t, :t)"),
                {"id": org, "t": early},
            )  # fmt: skip
            conn.execute(
                text("INSERT INTO teams (id, organization_id, name, created_at, updated_at) "
                     "VALUES (:id, :o, 'First', :t, :t)"),
                {"id": team, "o": org, "t": early},
            )  # fmt: skip
            conn.execute(
                text("INSERT INTO memberships (id, organization_id, team_id, user_id, role, "
                     "status, ended_reason, created_at, updated_at) VALUES (:id, :o, :tm, :u, "
                     "'coach', 'ended', 'left', :t, :t)"),
                {"id": membership, "o": org, "tm": team, "u": person["user"], "t": early},
            )  # fmt: skip
            for event_id, stamp in ((third, late), (second, early), (first, early)):
                conn.execute(
                    text("INSERT INTO audit_events (id, actor_user_id, action, outcome, "
                         "object_type, created_at, updated_at) VALUES (:id, :u, 'probe', "
                         "'done', 'export', :t, :t)"),
                    {"id": event_id, "u": person["user"], "t": stamp},
                )  # fmt: skip

        command.upgrade(cfg, "0025")
        column = _columns(postgres_url, "audit_events")["seq"]
        assert column["nullable"] is False
        assert "nextval" in str(column["default"])
        assert fk_ondelete() == "SET NULL"
        with engine.begin() as conn:
            numbered = dict(conn.execute(text("SELECT id, seq FROM audit_events")).all())
            assert [numbered[i] for i in (first, second, third)] == [1, 2, 3]
            new = uuid.uuid4()
            conn.execute(
                text("INSERT INTO audit_events (id, action, outcome, object_type, created_at, "
                     "updated_at) VALUES (:id, 'probe', 'done', 'export', :t, :t)"),
                {"id": new, "t": late},
            )  # fmt: skip
            assert (
                conn.execute(
                    text("SELECT seq FROM audit_events WHERE id = :id"), {"id": new}
                ).scalar_one()
                == 4
            )
            conn.execute(text("DELETE FROM users WHERE id = :id"), {"id": person["user"]})
            kept = conn.execute(
                text("SELECT user_id FROM memberships WHERE id = :id"), {"id": membership}
            ).all()
            assert kept == [(None,)]
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []

        command.downgrade(cfg, "0024")
        assert "seq" not in _columns(postgres_url, "audit_events")
        assert fk_ondelete() == "CASCADE"
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM audit_events")).scalar_one() == 4
            assert (
                conn.execute(
                    text("SELECT count(*) FROM pg_class WHERE relname = 'audit_events_seq'")
                ).scalar_one()
                == 0
            )
            assert conn.execute(
                text("SELECT user_id FROM memberships WHERE id = :id"), {"id": membership}
            ).all() == [(None,)]

        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        command.downgrade(cfg, "0024")
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


# --- 0029: package E `activities.reported_distance_m` ----------------------------------------


def test_migration_0029_adds_activity_distance_and_is_reversible(postgres_url: str) -> None:
    """0028 -> 0029 adds `activities.reported_distance_m`, a nullable double precision column and
    nothing else: the table's other columns are untouched. 0029 -> 0028 drops only that
    column; up again is clean (up / down / up) with no drift at head."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    try:
        command.upgrade(cfg, "0028")
        before = _columns(postgres_url, "activities")
        assert "reported_distance_m" not in before

        command.upgrade(cfg, "0029")
        after = _columns(postgres_url, "activities")
        assert set(after) == {*before, "reported_distance_m"}
        assert after["reported_distance_m"]["nullable"] is True
        assert "DOUBLE" in str(after["reported_distance_m"]["type"]).upper()
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []

        command.downgrade(cfg, "0028")
        assert set(_columns(postgres_url, "activities")) == set(before)

        command.upgrade(cfg, "head")
        assert "reported_distance_m" in _columns(postgres_url, "activities")
        assert _schema_drift(postgres_url) == []
    finally:
        command.downgrade(cfg, "base")


# --- 0030: package S session, match and profile fields ---------------------------------------

SESSION_PROFILE_COLUMNS: dict[str, dict[str, str]] = {
    "sessions": {
        "start_time": "TIME",
        "rpe_rated_at": "TIMESTAMP",
        "effort_legs": "DOUBLE",
        "effort_upper_body": "DOUBLE",
        "effort_breathing": "DOUBLE",
    },
    "matches": {"format": "VARCHAR", "games_played": "INTEGER", "doubles": "BOOLEAN"},
    "athletes": {"backhand": "VARCHAR", "max_heart_rate": "SMALLINT"},
}


def test_migration_0030_adds_session_match_and_profile_fields_and_is_reversible(
    postgres_url: str,
) -> None:
    """0029 -> 0030 adds ten nullable columns (five on `sessions`, three on `matches`, two on
    `athletes`) and nothing else; `sessions.rpe_rated_at` is timezone-aware. 0030 -> 0029
    drops exactly those; up again is clean (up / down / up) with no drift at head."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    try:
        command.upgrade(cfg, "0029")
        before = {table: _columns(postgres_url, table) for table in SESSION_PROFILE_COLUMNS}
        for table, new in SESSION_PROFILE_COLUMNS.items():
            assert set(new).isdisjoint(before[table]), table

        command.upgrade(cfg, "0030")
        for table, new in SESSION_PROFILE_COLUMNS.items():
            after = _columns(postgres_url, table)
            assert set(after) == {*before[table], *new}, table
            for name, kind in new.items():
                assert after[name]["nullable"] is True, (table, name)
                assert after[name]["default"] is None, (table, name)
                assert kind in str(after[name]["type"]).upper(), (table, name)
        sessions = _columns(postgres_url, "sessions")
        assert sessions["rpe_rated_at"]["type"].timezone is True
        assert sessions["start_time"]["type"].timezone is False
        for table, name in (("matches", "format"), ("athletes", "backhand")):
            assert _columns(postgres_url, table)[name]["type"].length == 16
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []

        command.downgrade(cfg, "0029")
        for table in SESSION_PROFILE_COLUMNS:
            assert set(_columns(postgres_url, table)) == set(before[table]), table

        command.upgrade(cfg, "head")
        for table, new in SESSION_PROFILE_COLUMNS.items():
            assert set(new) <= set(_columns(postgres_url, table)), table
        assert _schema_drift(postgres_url) == []
    finally:
        command.downgrade(cfg, "base")


HEALTH_LOG_TABLES = {"illness_notes", "health_problems", "measurements"}
HEALTH_LOG_SORENESS_COLUMNS = {"area", "side", "participation", "flags"}


def test_migration_0028_adds_the_health_log_and_is_reversible(postgres_url: str) -> None:
    """0027 -> 0028 (medical and biomechanics review, package H): `soreness_entries` gains
    nullable `area`, `side`, `participation` and `flags` (JSONB) and `region_id` becomes
    nullable; `wellness_checkins` gains nullable `sleep_hours`; `illness_notes`,
    `health_problems` and `measurements` are created with `athlete_id` ON DELETE CASCADE and
    one composite index each. Rows written before it read exactly as before. No drift at head.
    0028 -> 0027 drops the tables and columns and restores NOT NULL on `region_id`, keeping an
    area-only entry with the area id as its region. Up / down / up is clean."""
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    ids = {name: uuid.uuid4() for name in ("user", "athlete", "soreness", "wellness")}
    stamp = datetime(2026, 12, 1, tzinfo=UTC)
    area_only = uuid.uuid4()
    engine = create_engine(postgres_url)
    try:
        command.upgrade(cfg, "0027")
        assert HEALTH_LOG_TABLES.isdisjoint(_tables(postgres_url))
        _insert_athlete(engine, ids, stamp, "mig28@example.com")
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO soreness_entries (id, athlete_id, date, region_id, severity, "
                     "kind, note, created_at, updated_at) VALUES (:id, :a, '2026-11-30', 'knee', "
                     "6, 'pain', 'old note', :t, :t)"),
                {"id": ids["soreness"], "a": ids["athlete"], "t": stamp},
            )  # fmt: skip
            conn.execute(
                text("INSERT INTO wellness_checkins (id, athlete_id, date, sleep_quality, "
                     "fatigue, stress, soreness, created_at, updated_at) VALUES (:id, :a, "
                     "'2026-11-30', 5, 3, 2, 4, :t, :t)"),
                {"id": ids["wellness"], "a": ids["athlete"], "t": stamp},
            )  # fmt: skip

        command.upgrade(cfg, "0028")
        assert _tables(postgres_url) >= HEALTH_LOG_TABLES
        soreness = _columns(postgres_url, "soreness_entries")
        assert all(soreness[name]["nullable"] is True for name in HEALTH_LOG_SORENESS_COLUMNS)
        assert soreness["region_id"]["nullable"] is True
        assert "JSONB" in str(soreness["flags"]["type"]).upper()
        assert _columns(postgres_url, "wellness_checkins")["sleep_hours"]["nullable"] is True
        assert "ix_soreness_entries_athlete_id_region_id_date" in _index_names(
            postgres_url, "soreness_entries"
        )
        for table, index in (
            ("illness_notes", "ix_illness_notes_athlete_id_date"),
            ("health_problems", "ix_health_problems_athlete_id_onset_date"),
            ("measurements", "ix_measurements_athlete_id_date"),
        ):
            assert index in _index_names(postgres_url, table)
            (fk,) = inspect(engine).get_foreign_keys(table)
            assert fk["referred_table"] == "athletes"
            assert str(fk["options"].get("ondelete", "")).upper() == "CASCADE"
        with engine.begin() as conn:
            old = conn.execute(
                text("SELECT region_id, severity, kind, note, area, side, participation, flags "
                     "FROM soreness_entries WHERE id = :id"),
                {"id": ids["soreness"]},
            ).one()  # fmt: skip
            assert tuple(old) == ("knee", 6, "pain", "old note", None, None, None, None)
            assert (
                conn.execute(
                    text("SELECT sleep_hours FROM wellness_checkins WHERE id = :id"),
                    {"id": ids["wellness"]},
                ).scalar_one()
                is None
            )
            conn.execute(
                text("INSERT INTO soreness_entries (id, athlete_id, date, region_id, severity, "
                     "kind, area, side, participation, flags, created_at, updated_at) VALUES "
                     "(:id, :a, '2026-12-01', NULL, 3, 'pain', 'head', 'left', 'reduced', "
                     "CAST(:flags AS JSONB), :t, :t)"),
                {"id": area_only, "a": ids["athlete"], "flags": '["night_pain"]', "t": stamp},
            )  # fmt: skip
            conn.execute(
                text("UPDATE wellness_checkins SET sleep_hours = 7.5 WHERE id = :id"),
                {"id": ids["wellness"]},
            )
            conn.execute(
                text("INSERT INTO illness_notes (id, athlete_id, date, symptoms, trained, "
                     "created_at, updated_at) VALUES (:id, :a, '2026-12-01', "
                     "CAST(:symptoms AS JSONB), 'no', :t, :t)"),
                {"id": uuid.uuid4(), "a": ids["athlete"], "symptoms": '["fever"]', "t": stamp},
            )  # fmt: skip
            conn.execute(
                text("INSERT INTO health_problems (id, athlete_id, onset_date, area, days_missed, "
                     "created_at, updated_at) VALUES (:id, :a, '2026-12-01', 'knee', 0, :t, :t)"),
                {"id": uuid.uuid4(), "a": ids["athlete"], "t": stamp},
            )  # fmt: skip
            conn.execute(
                text("INSERT INTO measurements (id, athlete_id, date, kind, left_value, unit, "
                     "created_at, updated_at) VALUES (:id, :a, '2026-12-01', 'other', 1.5, 'kg', "
                     ":t, :t)"),
                {"id": uuid.uuid4(), "a": ids["athlete"], "t": stamp},
            )  # fmt: skip
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []

        # Deleting the athlete removes the health-log rows with it (account deletion).
        probe = {"user": uuid.uuid4(), "athlete": uuid.uuid4()}
        _insert_athlete(engine, probe, stamp, "mig28-probe@example.com")
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO measurements (id, athlete_id, date, kind, left_value, unit, "
                     "created_at, updated_at) VALUES (:id, :a, '2026-12-01', 'other', 2, 'kg', "
                     ":t, :t)"),
                {"id": uuid.uuid4(), "a": probe["athlete"], "t": stamp},
            )  # fmt: skip
            conn.execute(text("DELETE FROM users WHERE id = :id"), {"id": probe["user"]})
        assert _count(engine, "measurements") == 1

        command.downgrade(cfg, "0027")
        assert HEALTH_LOG_TABLES.isdisjoint(_tables(postgres_url))
        soreness = _columns(postgres_url, "soreness_entries")
        assert HEALTH_LOG_SORENESS_COLUMNS.isdisjoint(soreness)
        assert soreness["region_id"]["nullable"] is False
        assert "sleep_hours" not in _columns(postgres_url, "wellness_checkins")
        with engine.connect() as conn:
            found = conn.execute(text("SELECT id, region_id FROM soreness_entries")).all()
            assert {row[0]: row[1] for row in found} == {
                ids["soreness"]: "knee",
                area_only: "head",
            }
            assert conn.execute(text("SELECT count(*) FROM wellness_checkins")).scalar_one() == 1

        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
        command.downgrade(cfg, "0027")
        command.upgrade(cfg, "head")
        assert _schema_drift(postgres_url) == []
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")
