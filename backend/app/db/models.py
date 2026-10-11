"""Phase 1 tables, the Phase 2 `corrections.session_id` change, the Phase 2 `load_estimates`
table, the pre-launch `waitlist_signups` table and the Phase 3 `vocabulary_entries`,
`wellness_checkins`, `soreness_entries` and `weekly_reports` tables, and the Phase 4 session weather
context with the `tournaments`, `matches`, `equipment` and `equipment_events` tables
(docs/DATA_MODEL.md).

Enum-valued columns store the lowercase `StrEnum` values from `app.schemas.common` as plain
strings; validation happens at the DTO layer. `activities` mirrors `ParsedActivity` exactly:
if that schema changes, this module, the migration and `docs/DATA_MODEL.md` change together.
"""

import datetime as dt
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    Case,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    case,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UTCDateTime, UUIDPrimaryKeyMixin, json_type
from app.schemas.parsed_session import ParsedActivity

ACTIVITY_FIELD_ORDER: tuple[str, ...] = tuple(ParsedActivity.model_fields)
"""The `ParsedActivity` fields in schema order. Corrections written by one PATCH are written in
this order and share one `created_at`, so it is also their tie-break when read back
(docs/API.md "GET /sessions/{id}")."""

SESSION_FIELD_ORDER: tuple[str, ...] = (
    "session_rpe",
    "duration_min",
    "surface",
    "notes",
    "temperature_band",
    "humidity_band",
    "indoor",
)
"""The session-level fields `PATCH /sessions/{id}` may correct, in the order one PATCH writes
them. Session-level corrections rank after every activity field when rows sharing a
`created_at` are read back. `duration_min` exists at both levels, so a correction's level
(`activity_id` null or not) is part of its rank, never the field name alone."""

_ACTIVITY_FIELD_RANK: dict[str, int] = {
    name: index for index, name in enumerate(ACTIVITY_FIELD_ORDER)
}
_SESSION_FIELD_RANK: dict[str, int] = {
    name: len(ACTIVITY_FIELD_ORDER) + index for index, name in enumerate(SESSION_FIELD_ORDER)
}
UNKNOWN_FIELD_RANK: int = len(ACTIVITY_FIELD_ORDER) + len(SESSION_FIELD_ORDER)
"""Rank of a `Correction.field` that is in neither order (sorts last at either level)."""


def field_rank(field: str, *, session_level: bool) -> int:
    """Python twin of `correction_field_rank()`: activity fields 0.., then session fields,
    then unknown. Used to sort corrections in the API layer exactly as the DB orders them."""
    ranks = _SESSION_FIELD_RANK if session_level else _ACTIVITY_FIELD_RANK
    return ranks.get(field, UNKNOWN_FIELD_RANK)


def correction_field_rank() -> Case[int]:
    """SQL rank of a correction: `ACTIVITY_FIELD_ORDER` position for activity-level rows,
    then `SESSION_FIELD_ORDER` position (offset past the activity fields) for session-level
    rows (`activity_id IS NULL`); unknown fields sort last at either level."""
    return case(
        (
            Correction.activity_id.is_(None),
            case(_SESSION_FIELD_RANK, value=Correction.field, else_=UNKNOWN_FIELD_RANK),
        ),
        else_=case(_ACTIVITY_FIELD_RANK, value=Correction.field, else_=UNKNOWN_FIELD_RANK),
    )


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True, index=True)
    """Always stored lowercased (the DTO lowercases; the unique index enforces one account)."""
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    """argon2id hash. The plain password is never stored, returned or logged."""
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    """Embedded in every JWT as `tv`; incremented by change-password and logout-all."""

    athlete: Mapped["Athlete"] = relationship(back_populates="user", uselist=False)


class Athlete(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "athletes"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    date_of_birth: Mapped[date] = mapped_column(Date, nullable=False)
    is_minor: Mapped[bool] = mapped_column(Boolean, nullable=False)
    primary_sport: Mapped[str] = mapped_column(String(32), nullable=False)
    handedness: Mapped[str | None] = mapped_column(String(16), nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    units: Mapped[str] = mapped_column(String(16), nullable=False)

    user: Mapped[User] = relationship(back_populates="athlete")


class ParseRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One parser call (success or failure). Scrubbed, never deleted, when its session goes."""

    __tablename__ = "parse_runs"

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    input_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    kb_version: Mapped[str] = mapped_column(String(32), nullable=False)
    raw_output: Mapped[dict[str, Any] | None] = mapped_column(
        json_type(none_as_null=True), nullable=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    errors: Mapped[list[str] | None] = mapped_column(json_type(none_as_null=True), nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    scrubbed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class TrainingSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A saved training entry. Table name `sessions`; the class name avoids clashing with the
    SQLAlchemy `Session`."""

    __tablename__ = "sessions"

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    session_date: Mapped[date] = mapped_column(Date, nullable=False)
    sport: Mapped[str] = mapped_column(String(32), nullable=False)
    duration_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    session_rpe: Mapped[float | None] = mapped_column(Float, nullable=True)
    surface: Mapped[str | None] = mapped_column(String(32), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    parse_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("parse_runs.id", ondelete="SET NULL"), nullable=True
    )
    overall_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    temperature_band: Mapped[str | None] = mapped_column(String(16), nullable=True)
    """Phase 4 athlete-entered context (`TemperatureBand`); never a load modifier."""
    humidity_band: Mapped[str | None] = mapped_column(String(16), nullable=True)
    """Phase 4 athlete-entered context (`HumidityBand`); never a load modifier."""
    indoor: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    """Phase 4 athlete-entered context; null when not said."""

    activities: Mapped[list["Activity"]] = relationship(
        back_populates="session",
        order_by="Activity.position",
        cascade="all, delete-orphan",
    )
    corrections: Mapped[list["Correction"]] = relationship(
        back_populates="session",
        # Every correction of this session, activity-level and session-level alike. Oldest
        # first; rows sharing a `created_at` follow `ACTIVITY_FIELD_ORDER` then
        # `SESSION_FIELD_ORDER` (`correction_field_rank`).
        order_by=lambda: (Correction.created_at, correction_field_rank()),
        cascade="all, delete-orphan",
    )
    load_estimate: Mapped["LoadEstimateRow | None"] = relationship(
        back_populates="session",
        uselist=False,
        cascade="all, delete-orphan",
    )
    """The session's stored load estimate (at most one; `None` until first computed)."""
    matches: Mapped[list["Match"]] = relationship(
        back_populates="session",
        order_by="Match.position",
        cascade="all, delete-orphan",
    )
    """Phase 4: matches played in this session, in `position` order."""

    @property
    def activity_count(self) -> int:
        return len(self.activities)

    @property
    def match_count(self) -> int:
        return len(self.matches)


class Activity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Mirrors `ParsedActivity` column for column (plus identity and order)."""

    __tablename__ = "activities"
    __table_args__ = (
        UniqueConstraint("session_id", "position", name="uq_activities_session_id_position"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    name_raw: Mapped[str] = mapped_column(String(300), nullable=False)
    canonical_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    duration_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    sets: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    load_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    count_unit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    intensity: Mapped[str | None] = mapped_column(String(16), nullable=True)
    rpe: Mapped[float | None] = mapped_column(Float, nullable=True)
    side: Mapped[str | None] = mapped_column(String(8), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    assumptions: Mapped[list[str]] = mapped_column(json_type(), nullable=False, default=list)

    session: Mapped[TrainingSession] = relationship(back_populates="activities")
    corrections: Mapped[list["Correction"]] = relationship(
        back_populates="activity",
        # Oldest first; rows sharing a `created_at` (one PATCH) follow `ACTIVITY_FIELD_ORDER`.
        order_by=lambda: (Correction.created_at, correction_field_rank()),
        cascade="all, delete-orphan",
    )


class Correction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Append-only record of one athlete correction to one field.

    `activity_id` set: a correction to that activity's `field` (`ACTIVITY_FIELD_ORDER`).
    `activity_id` null: a correction to a session-level `field` (`SESSION_FIELD_ORDER`).
    `session_id` is always set (an activity-level row carries its activity's session), so one
    query per session returns both kinds and deleting the session removes both.
    """

    __tablename__ = "corrections"

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    activity_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("activities.id", ondelete="CASCADE"), nullable=True, index=True
    )
    field: Mapped[str] = mapped_column(String(40), nullable=False)
    before: Mapped[Any] = mapped_column(json_type(), nullable=False)
    """JSON value before the correction; JSON `null` when the field was unset."""
    after: Mapped[Any] = mapped_column(json_type(), nullable=False)

    session: Mapped[TrainingSession] = relationship(back_populates="corrections")
    activity: Mapped[Activity | None] = relationship(back_populates="corrections")


class LoadEstimateRow(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """The stored load estimate of one session (docs/DATA_MODEL.md "Phase 2", docs/LOAD_MODEL.md).

    One row per session (`session_id` unique), written by `app.services.load.store_estimate`
    after every session write and lazily on first read for sessions saved before Phase 2.
    `regional` is the JSON of `RegionalLoadResult` (exposures with contributions, region totals,
    unmapped activities, per-activity factors). Every value is a relative estimate in AU with
    its `confidence`, `kb_version` and `engine_version`; a row whose versions differ from the
    current ones is stale and recomputed, never reinterpreted. `athlete_id` is the owner filter
    on every query. The class name avoids clashing with the `LoadEstimate` API schema.
    """

    __tablename__ = "load_estimates"

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kb_version: Mapped[str] = mapped_column(String(32), nullable=False)
    engine_version: Mapped[str] = mapped_column(String(32), nullable=False)
    session_rpe_load: Mapped[float | None] = mapped_column(Float, nullable=True)
    """`duration_min x session_rpe` in AU; NULL when either is missing."""
    regional: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    """Value-weighted mean of the exposure confidences; NULL when nothing was mapped."""
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    """Least certain `Source` among the session's inputs (reported < wearable < video <
    ai_estimated); added by migration 0004."""
    computed_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)

    session: Mapped[TrainingSession] = relationship(back_populates="load_estimate")


class WaitlistSignup(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One early-access request from the public landing page (docs/DATA_MODEL.md "Pre-launch:
    waitlist"). An email and a 13-or-older self-declaration, nothing else: no foreign keys, never
    joined to athlete data, excluded from any athlete export, held only until the beta invites
    go out or deletion is requested. `email` is stored trimmed and lowercased; the unique index
    is what makes a repeated signup a no-op (`app.services.waitlist`)."""

    __tablename__ = "waitlist_signups"

    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True, index=True)
    age_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    """Always true for a stored row (the service rejects anything else); kept as a column so the
    record of what was declared travels with the email."""
    source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    """Which entry point showed the form, one of `WAITLIST_SOURCES`
    (`app.schemas.waitlist`), never free text; null when not given."""


class VocabularyEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One confirmed phrase -> knowledge-base activity mapping of one athlete
    (docs/DATA_MODEL.md "Phase 3", docs/API.md "Vocabulary").

    `phrase_normalized` is the phrase after `app.knowledge.models.normalize_alias` (lowercase,
    alphanumerics only, single spaces), so "X-Drill!" and "x drill" are one row; the unique
    constraint on (`athlete_id`, `phrase_normalized`) is what makes `POST /vocabulary` an
    upsert. `canonical_id` is validated against the knowledge base on write. `confirmed_at`
    is refreshed every time the athlete re-confirms the phrase. Data category: `training`
    (`app.core.sharing.CATEGORY_OF_TABLE`).
    """

    __tablename__ = "vocabulary_entries"
    __table_args__ = (
        UniqueConstraint(
            "athlete_id",
            "phrase_normalized",
            name="uq_vocabulary_entries_athlete_id_phrase_normalized",
        ),
    )

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    phrase_normalized: Mapped[str] = mapped_column(String(120), nullable=False)
    canonical_id: Mapped[str] = mapped_column(String(80), nullable=False)
    confirmed_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)


class WellnessCheckin(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One daily wellness check-in (docs/DATA_MODEL.md "Phase 3", docs/API.md "Wellness"):
    four 1-7 self-ratings and an optional private note, one row per athlete and day
    (unique on `athlete_id`, `date`; `PUT /wellness/{date}` upserts). Data category:
    `wellness`, private by default and never shared without an explicit per-category grant
    (docs/SAFETY_AND_LANGUAGE.md "Privacy"; `app.core.sharing`). Deleted per entry on
    request, never by a retention job.
    """

    __tablename__ = "wellness_checkins"
    __table_args__ = (
        UniqueConstraint("athlete_id", "date", name="uq_wellness_checkins_athlete_id_date"),
    )

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    sleep_quality: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    fatigue: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    stress: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    soreness: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    """Overall soreness, 1-7; per-region entries live in `soreness_entries`."""
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    """Private free text; never logged, never shared without a `wellness` grant."""


class SorenessEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One soreness or pain entry for one body region on one day (docs/DATA_MODEL.md
    "Phase 3", docs/API.md "Soreness and pain"). `region_id` is a knowledge-base body region
    (validated on write), `severity` is 0-10, `kind` is `soreness` or `pain`; only `pain`
    rows feed the guidance rule (`app.services.soreness.evaluate_guidance`). Several rows per
    region and day are allowed. The composite index serves the per-region 7-day window the
    guidance rule reads. Data category: `soreness`, private by default (`app.core.sharing`);
    deleted per entry on request, never by a retention job.
    """

    __tablename__ = "soreness_entries"
    __table_args__ = (
        Index("ix_soreness_entries_athlete_id_region_id_date", "athlete_id", "region_id", "date"),
    )

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False
    )
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    region_id: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    """Private free text; never logged, never shared without a `soreness` grant."""


class WeeklyReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """The cached weekly narrative of one athlete and week (docs/DATA_MODEL.md "Phase 3";
    service and endpoints in `app.services.reports`, Phase 3 T4). One row per athlete and
    `week_start` (unique); `inputs_hash` fingerprints the structured facts the narrative was
    written from so a changed input regenerates it; `content` is the `NarrativeReport` JSON;
    `status` is `ok` (passed the safety checker) or `fallback` (replaced by `SAFE_FALLBACK`).
    Derived data: dropped by the migration downgrade, regenerated on the next view. Data
    category: `wellness` (derived from load and wellness, so the most restrictive of its
    inputs; `app.core.sharing.CATEGORY_OF_TABLE`).
    """

    __tablename__ = "weekly_reports"
    __table_args__ = (
        UniqueConstraint(
            "athlete_id", "week_start", name="uq_weekly_reports_athlete_id_week_start"
        ),
    )

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    week_start: Mapped[dt.date] = mapped_column(Date, nullable=False)
    inputs_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)


class Tournament(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A tournament the athlete entered (docs/DATA_MODEL.md "Phase 4"): a name, a date range
    (`end_date >= start_date`, at most 31 days, validated by the DTO) and optional surface and
    location. It groups sessions by date and matches by `matches.tournament_id`; deleting it
    unlinks its matches (`SET NULL`). Data category: `matches` (`app.core.sharing`)."""

    __tablename__ = "tournaments"

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    start_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    end_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    surface: Mapped[str | None] = mapped_column(String(32), nullable=True)
    location: Mapped[str | None] = mapped_column(String(120), nullable=True)


class Match(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One match played in a session (docs/DATA_MODEL.md "Phase 4"). `score` is stored
    normalised (`app.schemas.tennis.normalize_score`) or null when no score was reported (Phase
    5 T0), `result` is a `MatchResult`, `retired_by` a `RetiredBy` or null, `surface`
    null means the session's surface applies, `self_rating` is 1-10, `position` orders the
    session's matches (unique per session). Deleted with its session (CASCADE); unlinked when
    its tournament is deleted (SET NULL). Data category: `matches`. The athlete's own report:
    nothing here is estimated, so there is no `source`/`confidence` column."""

    __tablename__ = "matches"
    __table_args__ = (
        UniqueConstraint("session_id", "position", name="uq_matches_session_id_position"),
    )

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tournament_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("tournaments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    opponent_level: Mapped[str | None] = mapped_column(String(40), nullable=True)
    score: Mapped[str | None] = mapped_column(String(60), nullable=True)
    result: Mapped[str] = mapped_column(String(16), nullable=False)
    retired_by: Mapped[str | None] = mapped_column(String(16), nullable=True)
    surface: Mapped[str | None] = mapped_column(String(32), nullable=True)
    self_rating: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)

    session: Mapped[TrainingSession] = relationship(back_populates="matches")


class Equipment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A racket, set of strings or pair of shoes (docs/DATA_MODEL.md "Phase 4"). `details` is
    the JSON of `EquipmentDetails` (model, string type, tension with unit, size); `active`
    false hides its usage minutes. Display only: no reminders, no wear claims. Data category:
    `training`."""

    __tablename__ = "equipment"

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    details: Mapped[dict[str, Any] | None] = mapped_column(
        json_type(none_as_null=True), nullable=True
    )
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    events: Mapped[list["EquipmentEvent"]] = relationship(
        back_populates="equipment",
        cascade="all, delete-orphan",
        order_by=lambda: (EquipmentEvent.date.desc(), EquipmentEvent.created_at.desc()),
    )


class EquipmentEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A dated event of one equipment item (`restrung`, `replaced`, `started_using`, `retired`)
    with an optional private note. Deleted with its item (CASCADE). Data category: `training`."""

    __tablename__ = "equipment_events"
    __table_args__ = (Index("ix_equipment_events_equipment_id_date", "equipment_id", "date"),)

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    equipment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    """Private free text; never logged."""

    equipment: Mapped[Equipment] = relationship(back_populates="events")
