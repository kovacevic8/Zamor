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
    BigInteger,
    Boolean,
    Case,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    Sequence,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
    case,
    event,
    false,
    text,
    update,
)
from sqlalchemy.engine.interfaces import ExecutionContext
from sqlalchemy.orm import Mapped, ORMExecuteState, mapped_column, relationship
from sqlalchemy.orm import Session as OrmSession

from app.db.base import Base, TimestampMixin, UTCDateTime, UUIDPrimaryKeyMixin, json_type
from app.schemas.parsed_session import ParsedActivity

ACTIVITY_FIELD_ORDER: tuple[str, ...] = tuple(ParsedActivity.model_fields)
"""The `ParsedActivity` fields in schema order. Corrections written by one PATCH are written in
this order and share one `created_at`, so it is also their tie-break when read back
(docs/API.md "GET /sessions/{id}")."""

ACTIVITY_MANUAL_FIELDS: tuple[str, ...] = ("reported_distance_m",)
"""Activity columns that are not `ParsedActivity` fields: entered by hand, never by the parser.
`PATCH /sessions/{id}/activities/{position}` corrects them after the `ParsedActivity` fields;
their corrections rank as unknown fields (last among rows sharing a `created_at`)."""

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

SESSION_MANUAL_FIELDS: tuple[str, ...] = (
    "start_time",
    "effort_legs",
    "effort_upper_body",
    "effort_breathing",
)
"""Session columns entered by hand that are not `ParsedSession` fields (migration 0030): the
parser never fills them. `PATCH /sessions/{id}` corrects them after the `SESSION_FIELD_ORDER`
fields, in this order; their corrections rank as unknown fields (last among rows sharing a
`created_at`). None of them is part of any load number."""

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
    """Embedded in every JWT as `tv`; incremented by change-password, password reset and
    logout-all."""
    email_verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    """When the current `email` was confirmed through a link (launch final). Null: unverified,
    including every account created before migration 0017. Grants, guardian invites and
    provider connections need it (`app.api.deps.VerifiedUser`)."""
    terms_accepted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    """When the person accepted the terms and the privacy notice at signup (null for accounts
    created before migration 0017)."""
    terms_version: Mapped[str | None] = mapped_column(String(16), nullable=True)
    privacy_version: Mapped[str | None] = mapped_column(String(16), nullable=True)
    """The accepted documents' versions (`app.core.legal.document_version`)."""
    primary_use: Mapped[str] = mapped_column(
        String(16), nullable=False, default="athlete", server_default=text("'athlete'")
    )
    """Phase 7b (migration 0024): `athlete` | `staff` | `guardian` (`app.schemas.auth.PrimaryUse`),
    chosen at signup, changeable through `PATCH /auth/profile`. Picks the home screen only; it
    grants no access. `staff` / `guardian` need an age of 18 or over (`403 adults_only`). Rows
    from before 0024 are `athlete`."""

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
    """A `Sport` value. Required at signup since Phase 7; rows from before migration 0020 keep
    `tennis`. The parser reads it (with `secondary_sports`) for sport-aware hints."""
    secondary_sports: Mapped[list[str]] = mapped_column(
        json_type(), nullable=False, default=list, server_default=text("'[]'")
    )
    """Phase 7 (migration 0020): JSON array of distinct `Sport` values, never containing
    `primary_sport`, at most 5, in the athlete's order; `[]` when none."""
    handedness: Mapped[str | None] = mapped_column(String(16), nullable=True)
    backhand: Mapped[str | None] = mapped_column(String(16), nullable=True)
    """Migration 0030: `one_handed` | `two_handed` (`app.schemas.common.Backhand`), entered by
    the athlete on the profile; null when not said. Used only to word which arm a stroke is on."""
    max_heart_rate: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    """Migration 0030: the athlete's own entered or tested maximum heart rate in beats per
    minute (100-230); null when not entered. Owner-only: it is never part of a shared payload
    and never an input to a load number."""
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    units: Mapped[str] = mapped_column(String(16), nullable=False)
    ai_coach_opt_in: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    """Phase 6: Ask Zamor is off until the athlete turns it on (`PUT /coach-qa/opt-in`); the
    opt-in discloses that structured summaries are sent to the model provider."""
    ai_coach_opt_in_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    """When Ask Zamor was last turned on; null while it has never been on (kept when turned off,
    cleared only with the account)."""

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
    __table_args__ = (
        # One parse run backs at most one session (hardening H1, migration 0015).
        Index(
            "uq_sessions_parse_run_id",
            "parse_run_id",
            unique=True,
            postgresql_where=text("parse_run_id IS NOT NULL"),
            sqlite_where=text("parse_run_id IS NOT NULL"),
        ),
    )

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
    start_time: Mapped[dt.time | None] = mapped_column(Time, nullable=True)
    """Migration 0030: local time of day the session started (the athlete's wall clock on
    `session_date`), entered by hand; null when not entered. Never a load input."""
    rpe_rated_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    """Migration 0030: when `session_rpe` was last given or changed, set by the server only
    (never by the client); null without a rating and for ratings stored before 0030."""
    effort_legs: Mapped[float | None] = mapped_column(Float, nullable=True)
    effort_upper_body: Mapped[float | None] = mapped_column(Float, nullable=True)
    effort_breathing: Mapped[float | None] = mapped_column(Float, nullable=True)
    """Migration 0030: the athlete's optional 0-10 ratings of how hard the session was for the
    legs, the upper body and breathing. For the athlete's own record: never used in any load
    number, never shared."""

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
    linked_workout: Mapped["WearableWorkout | None"] = relationship(
        foreign_keys="WearableWorkout.linked_session_id", viewonly=True, uselist=False
    )
    """Phase 6: the imported workout linked to this session (read-only view; the workout owns
    the link)."""
    origin_workout: Mapped["WearableWorkout | None"] = relationship(
        foreign_keys="WearableWorkout.created_session_id", viewonly=True, uselist=False
    )
    """Phase 6: the imported workout this session was added from (read-only view)."""

    @property
    def wearable_linked(self) -> bool:
        """True when an imported workout is linked to this session or created it (hardening
        H2, `SessionSummary.wearable_linked`)."""
        return self.linked_workout is not None or self.origin_workout is not None

    @property
    def activity_count(self) -> int:
        return len(self.activities)

    @property
    def match_count(self) -> int:
        return len(self.matches)


class Activity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Mirrors `ParsedActivity` column for column (plus identity and order), plus the
    hand-entered `reported_distance_m` (`ACTIVITY_MANUAL_FIELDS`)."""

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
    reported_distance_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    """Distance in metres the athlete entered by hand (migration 0029). Not a `ParsedActivity`
    field: the parser never fills it. Summed into the running-distance site counts
    (docs/LOAD_MODEL.md section 15); not part of any load estimate."""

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
    estimator_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    """Rulebook, prompt and schema versions of the AI estimator behind the row's AI parts
    (`app.services.ai_estimates.estimator_version`); NULL for a row without AI parts. A row
    whose value differs from the current one is stale (migration 0027, ADR 0003)."""
    estimator_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    """Model id behind the row's AI parts; NULL without AI parts (migration 0027)."""

    session: Mapped[TrainingSession] = relationship(back_populates="load_estimate")


class AiActivityProfileRow(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One stored AI profile of one activity the knowledge base does not know, per athlete
    (docs/DATA_MODEL.md "AI activity profiles", ADR 0003, migration 0027).

    Keyed by `profile_key`: the SHA-256 of the normalised activity descriptor (name, sport,
    kind, base unit; never the dose) with the knowledge-base, rulebook, prompt and schema
    versions, the model id, the effort and the sample counts. The same activity described the
    same way therefore reuses the row and costs no model call; any version or model change is a
    new key and a new row (old rows are kept). `status` is `pending` (scheduled), `running`
    (claimed by a background run), `ready`
    (`profile` holds the combined profile), `cannot_estimate` (the model answered that it
    cannot place the text) or `failed` (`failure_code` says why). `request` is the descriptor
    as sent (D11: the activity's name as written, sport, kind and stated quantities; nothing
    else about the athlete). `samples` holds every raw answer with its usage and stop reason;
    `checks` every recorded check event. No number in this table is a stored estimate: the
    engine computes those from `profile` and each session's own dose.
    """

    __tablename__ = "ai_activity_profiles"
    __table_args__ = (
        UniqueConstraint(
            "athlete_id", "profile_key", name="uq_ai_activity_profiles_athlete_id_profile_key"
        ),
    )

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    profile_key: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    failure_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    request: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False)
    profile: Mapped[dict[str, Any] | None] = mapped_column(
        json_type(none_as_null=True), nullable=True
    )
    samples: Mapped[list[Any]] = mapped_column(json_type(), nullable=False)
    checks: Mapped[list[Any]] = mapped_column(json_type(), nullable=False)
    usage: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False)
    agreement: Mapped[dict[str, Any] | None] = mapped_column(
        json_type(none_as_null=True), nullable=True
    )
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    """The profile's own confidence factor (fit x sample agreement x clamp penalties)."""
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    effort: Mapped[str] = mapped_column(String(16), nullable=False)
    rulebook_version: Mapped[str] = mapped_column(String(32), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(32), nullable=False)
    kb_version: Mapped[str] = mapped_column(String(32), nullable=False)
    calls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    """Provider calls made for this row since `requested_at` (the daily cap counts them)."""
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class WaitlistSignup(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One early-access request from the public landing page (docs/DATA_MODEL.md "Pre-launch:
    waitlist"). An email and a 13-or-older self-declaration, nothing else: no foreign keys, never
    joined to athlete data, excluded from any athlete export, held only until the beta invites
    go out or deletion is requested (Phase 6: deleting an account also deletes a row with the
    same email, `app.services.account_deletion`). `email` is stored trimmed and lowercased;
    the unique index is what makes a repeated signup a no-op (`app.services.waitlist`)."""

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
    sleep_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    """Hours slept as the athlete reports them, 0-16 in steps of 0.5 (migration 0028). NULL on
    every older row and whenever the athlete leaves it out."""
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    """Private free text; never logged, never shared without a `wellness` grant."""


class RestDay(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One day the athlete marked as a rest day (2026-12-02; docs/DATA_MODEL.md "Rest days",
    docs/API.md "Rest days", docs/LOAD_MODEL.md section 6.16). One row per athlete and day
    (unique on `athlete_id`, `date`; `PUT /rest-days/{date}` is idempotent). The row is a fact
    the athlete stated, with no number: a rest day and a not-logged day both add 0 AU to every
    total, the row only says which zero is known rest. A mark on a day that also has a session
    is ignored (the session wins). Data category: `training` (`app.core.sharing`), private by
    default; no shared read path returns it yet. Deleted on request, never by a retention job.
    """

    __tablename__ = "rest_days"
    __table_args__ = (UniqueConstraint("athlete_id", "date", name="uq_rest_days_athlete_id_date"),)

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)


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
    region_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    """A knowledge-base load region. Set on every row written before migration 0028 and by
    clients that log from the body map; NULL when the entry names only an `area`."""
    severity: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    """Private free text; never logged, never shared without a `soreness` grant."""
    # Migration 0028 (medical and biomechanics review, package H). All nullable: an older row
    # has none of them and stays valid. A row has `area`, `region_id` or both (service-enforced).
    area: Mapped[str | None] = mapped_column(String(40), nullable=True)
    """A pain-log body area (`knowledge_base/body_areas.yaml`), as the athlete chose it. NULL
    on rows that carry only `region_id`; the API then derives the area from the region."""
    side: Mapped[str | None] = mapped_column(String(8), nullable=True)
    """`left`, `right`, `both` or `centre`; NULL when not stated."""
    participation: Mapped[str | None] = mapped_column(String(24), nullable=True)
    """The athlete's answer to "Did it change your training?": `none`, `full_with_symptoms`,
    `reduced` or `could_not_train`; NULL when not answered."""
    flags: Mapped[list[str] | None] = mapped_column(json_type(none_as_null=True), nullable=True)
    """The optional ticks (`app.schemas.soreness.SorenessFlag`), in the fixed order; NULL when
    none was ticked. The athlete's own statements, never an assessment."""


class IllnessNote(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One illness note of one athlete on one day (migration 0028; docs/DATA_MODEL.md "Health
    log", docs/API.md "Illness notes"): the symptoms the athlete ticked, whether they trained,
    and an optional private note. Symptoms present, never a cause or a condition. Several
    rows per day are allowed. Owner-only (`app.core.sharing.OWNER_ONLY_TABLES`): no grant
    exposes it and no shared read path exists. Deleted per entry on request and with the
    account (CASCADE), never by a retention job.
    """

    __tablename__ = "illness_notes"
    __table_args__ = (Index("ix_illness_notes_athlete_id_date", "athlete_id", "date"),)

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False
    )
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    symptoms: Mapped[list[str]] = mapped_column(json_type(), nullable=False)
    """One or more of `app.schemas.illness.IllnessSymptom`, in the fixed order."""
    trained: Mapped[str] = mapped_column(String(8), nullable=False)
    """`yes`, `reduced` or `no`."""
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    """Private free text; never logged, never shared."""


class HealthProblem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One health-problem record the athlete keeps about themselves (migration 0028;
    docs/DATA_MODEL.md "Health log", docs/API.md "Health problems"): when it started, the body
    area and side, whether it began with a specific moment, the days of training or
    competition missed, an optional end date and a private note. There is no field for a cause
    or a condition name. Owner-only (`app.core.sharing.OWNER_ONLY_TABLES`). Deleted per record
    on request and with the account (CASCADE).
    """

    __tablename__ = "health_problems"
    __table_args__ = (
        Index("ix_health_problems_athlete_id_onset_date", "athlete_id", "onset_date"),
    )

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False
    )
    onset_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    area: Mapped[str] = mapped_column(String(40), nullable=False)
    """A pain-log body area (`knowledge_base/body_areas.yaml`)."""
    side: Mapped[str | None] = mapped_column(String(8), nullable=True)
    sudden_onset: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    """Whether it began with a specific moment; NULL when the athlete did not say."""
    days_missed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    """Days of training or competition missed so far, as the athlete counts them."""
    end_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    """Private free text; never logged, never shared."""


class Measurement(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One measurement a professional took of the athlete, kept by the athlete (migration
    0028; docs/DATA_MODEL.md "Health log", docs/API.md "Measurements"): the date, who measured,
    the kind, a left and a right value, the unit and a private note. Stored and returned as
    entered: no threshold, band or comparison is ever computed from it. Owner-only
    (`app.core.sharing.OWNER_ONLY_TABLES`). Deleted per record on request and with the account
    (CASCADE).
    """

    __tablename__ = "measurements"
    __table_args__ = (Index("ix_measurements_athlete_id_date", "athlete_id", "date"),)

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False
    )
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    measured_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    """Who measured, as the athlete wrote it. Free text: never logged, never shared."""
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    """One of `app.schemas.health_records.MeasurementKind`."""
    left_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    right_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    """Private free text; never logged, never shared."""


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
    format: Mapped[str | None] = mapped_column(String(16), nullable=True)
    """Migration 0030: `MatchFormat` (`best_of_3 | best_of_5 | pro_set | tiebreak_sets |
    other`), entered by hand; null when not said."""
    games_played: Mapped[int | None] = mapped_column(Integer, nullable=True)
    """Migration 0030: games played in the match as the athlete entered them (0-200); null when
    not entered. Never derived from `score` here."""
    doubles: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    """Migration 0030: true for doubles, false for singles, null when not said."""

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


# --- Phase 5: sharing, guardian links, access log (docs/DATA_MODEL.md "Phase 5") -------------


class Grant(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One owner athlete's grant of named data categories to one grantee user in one role
    (docs/DATA_MODEL.md "Phase 5", docs/PROGRESS.md Decisions 2026-10-11 Phase 5 defaults).

    Only the owner creates a grant (never a guardian, never the grantee). `categories` is a JSON
    list of `DataCategory` values; nothing is implied by another category. `status` stores
    `pending_acceptance`, `declined`, `active`, `pending_guardian` or `revoked`; `expired` is
    derived (`now > ends_at`) and the
    effective status (minor owner, guardian approval still backed by an ACTIVE guardian link) is
    computed by `app.core.permissions.effective_grant_status`. `reviewed_at` is set when the
    owner edits or confirms the grant; a grant created while the owner was a minor and not
    reviewed since their 18th birthday is listed with `needs_review`. Grants are never deleted
    by the API (revoked instead), so the access log keeps its reference. Account metadata:
    `app.core.sharing.ACCOUNT_METADATA_TABLES`, never itself shareable.

    Launch final L3 (migration 0018): a grant starts `pending_acceptance` and goes live only when
    the grantee accepts it (`accepted_at`; then `active`, or `pending_guardian` for a minor
    owner's coach / S&C / physio grant) or ends when they decline (`declined`, `declined_at`).
    The typed email is never stored: `grantee_email_hash` is a keyed HMAC of it
    (`app.services.sharing.grantee_email_hash`) and `grantee_email_hint` a masked form shown
    only to the owner. `grantee_user_id` is NULL until an account with that verified email
    exists (the invitation is then attached to it).
    """

    __tablename__ = "grants"
    __table_args__ = (
        Index("ix_grants_grantee_user_id_status", "grantee_user_id", "status"),
        Index("ix_grants_team_id_status", "team_id", "status"),
    )

    owner_athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    grantee_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    """NULL while the invitation waits for an account with a verified matching email."""
    grantee_email_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    """HMAC-SHA256 (hex) of the email the owner typed; NULL on grants made before migration 0018."""
    grantee_email_hint: Mapped[str | None] = mapped_column(String(320), nullable=True)
    """The typed email masked (`a•••@example.com`) for the owner's own list; never the address."""
    accepted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    declined_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    """A `GrantRole` value (`app.schemas.sharing`): `coach`, `s_and_c`, `physio`, `guardian`,
    `family`, and from Phase 7b `clinician`, `nutritionist`, `sport_psychologist`,
    `athletic_trainer` (String 32 from migration 0022: `sport_psychologist` has 18 characters)."""
    categories: Mapped[list[str]] = mapped_column(json_type(), nullable=False)
    purpose: Mapped[str] = mapped_column(String(120), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    ends_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    """At most `starts_at + 365 days` (validated by the service)."""
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    digest: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    guardian_approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    guardian_approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    revoked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("teams.id", ondelete="RESTRICT"), nullable=True
    )
    """Phase 7b (migration 0021, P7-D4): a team-scoped grant. Both the owner and the grantee
    must be active members of that team (the grantee in a staff role) for it to be effective;
    ending either membership revokes it. NULL for a personal grant."""
    ended_by_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("memberships.id", ondelete="SET NULL"), nullable=True
    )
    """Phase 7b (P7-D8): the membership whose end revoked this grant; drives the transition
    report."""


class GuardianInvite(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A one-time code a minor creates for a guardian to redeem (docs/DATA_MODEL.md "Phase 5").

    Only an HMAC-SHA256 hash of the code is stored (`code_hash`, unique); the code itself is
    returned once to the minor and never stored or logged. Valid for 7 days; creating a new
    invite closes the minor's earlier open ones. Account metadata, never shareable."""

    __tablename__ = "guardian_invites"

    minor_athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    redeemed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    redeemed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class GuardianLink(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A guardian user linked to a minor athlete (docs/DATA_MODEL.md "Phase 5").

    Stored `status`: `pending_acceptance` (redeemed, the minor has not accepted), `cooling_off`
    (accepted; `active_from = accepted_at + 48 h`), `cancelled` (either side, before or after
    activation) or `ended`. `active` and the 18th-birthday end (`ended_reason = turned_18`) are
    derived by `app.core.permissions.effective_link_status`. A link alone exposes no data.
    Account metadata, never shareable."""

    __tablename__ = "guardian_links"

    guardian_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    minor_athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    active_from: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    ended_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)


class AccessLogEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One read of an athlete's data by another user through a grant (docs/DATA_MODEL.md
    "Phase 5"). Append-only: written by `app.core.permissions.authorize` in the same transaction
    as the read; no API route updates or deletes it, and the ORM refuses updates and deletes
    (`_refuse_access_log_change`). Rows go only with the owner athlete (CASCADE). `viewer_user_id`
    and `grant_id` become null if that account or grant row is ever removed, so the owner keeps
    the record. `updated_at` exists for the all-tables convention and always equals
    `created_at`."""

    __tablename__ = "access_log"
    __table_args__ = (
        Index("ix_access_log_owner_athlete_id_created_at", "owner_athlete_id", "created_at"),
    )

    owner_athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False
    )
    viewer_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    grant_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("grants.id", ondelete="SET NULL"), nullable=True
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    """A `DataCategory` value. String 32 from migration 0023 (`restriction_summary` has 19
    characters)."""
    endpoint: Mapped[str] = mapped_column(String(120), nullable=False)


class GroupPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A group session a coach proposed to several athletes at once (docs/DATA_MODEL.md
    "Phase 5 planning", docs/API.md "Planning (Phase 5)").

    Coach-authored and coach-owned: `title` and `plan` (a `ParsedSession` JSON with its
    free-text fields cleared) are the coach's own words, with no athlete data in it. Each
    recipient gets their own `planned_sessions` row (`group_id`), which is that athlete's
    `training` data. Shown only to its coach. `withdrawn_at` is set when the coach withdraws
    it (open proposals become `withdrawn`). Registered in
    `app.core.sharing.GRANTEE_AUTHORED_TABLES`, never shareable."""

    __tablename__ = "group_plans"

    coach_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    planned_date: Mapped[date] = mapped_column(Date, nullable=False)
    plan: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False)
    withdrawn_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class PlannedSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One planned session in one athlete's plan (docs/DATA_MODEL.md "Phase 5 planning").

    Either the athlete's own plan (`created_by_user_id` = the athlete's user, `group_id`
    null) or a coach's proposal (`created_by_user_id` = the coach, `group_id` set). `plan` is
    a `ParsedSession` JSON (free-text fields cleared, `session_date` = `planned_date`); its
    activities carry their own `confidence` and `source`, so the row has no separate columns
    for them. `status`: `proposed` (open), `accepted` (logged as the athlete's own session,
    `accepted_session_id`), `declined`, `withdrawn` (by the coach while open). `decided_at` is
    when it left `proposed`. Category `training` (`app.core.sharing.CATEGORY_OF_TABLE`)."""

    __tablename__ = "planned_sessions"
    __table_args__ = (
        Index("ix_planned_sessions_athlete_id_planned_date", "athlete_id", "planned_date"),
    )

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("group_plans.id", ondelete="SET NULL"), nullable=True, index=True
    )
    planned_date: Mapped[date] = mapped_column(Date, nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    plan: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    accepted_session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


# --- Phase 6: wearable imports, recovery metrics, Ask Zamor audit (docs/DATA_MODEL.md "Phase 6")


class ImportBatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One import run (an Apple Health file or a companion-app batch) of one athlete
    (docs/DATA_MODEL.md "Phase 6"). Holds counts only: never a file name, never file content.
    `kind` is `file` or `batch`; `counts` is the JSON of `ImportCounts`. Owner-only
    (`app.core.sharing.OWNER_ONLY_TABLES`)."""

    __tablename__ = "import_batches"

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_app: Mapped[str] = mapped_column(String(16), nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    counts: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False)


class ImportJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One background Apple Health file import (docs/DATA_MODEL.md "import_jobs", launch final
    L4, migration 0019). Created once the upload is on disk; the parse runs after the `202`.

    Holds no file name and no file content: only the owner, the source, `status`
    (`processing`, `done`, `failed`), the outcome `counts` (the JSON of `ImportCounts`, done
    only), a stable `error_code` (failed only), the resulting `batch_id` and `finished_at`.
    Owner-only (`app.core.sharing.OWNER_ONLY_TABLES`), exported and deleted with the account.
    The daily job marks a job still `processing` after an hour as `failed` (`import_failed`)
    and deletes finished jobs after `IMPORT_JOBS_RETENTION_DAYS`."""

    __tablename__ = "import_jobs"
    __table_args__ = (Index("ix_import_jobs_status_created_at", "status", "created_at"),)

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_app: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    counts: Mapped[dict[str, Any] | None] = mapped_column(
        json_type(none_as_null=True), nullable=True
    )
    error_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("import_batches.id", ondelete="SET NULL"), nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class WearableWorkout(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One imported workout (docs/DATA_MODEL.md "Phase 6", docs/LOAD_MODEL.md section 11.1).

    Never counts toward load on its own: only a confirmed link with the wearable duration or an
    "add as session" reaches the load model, through the normal session pipeline.
    `workout_type` is the engine-normalized type (`normalize_workout_type`) when it is a known
    type, else `other`: never free text. `source_key` is the source's UUID, else a SHA-256 of
    the workout's content; unique per athlete and `source_app`, so a re-import adds nothing.
    `status`: `unreviewed`, `linked` (`linked_session_id`), `added` (`created_session_id`) or
    `ignored`. Each session is linked to at most one workout (unique `linked_session_id` and
    `created_session_id`). When a link replaced the session's duration, `previous_duration_min`
    and `previous_session_source` keep what to restore on unlink. Owner-only."""

    __tablename__ = "wearable_workouts"
    __table_args__ = (
        UniqueConstraint(
            "athlete_id",
            "source_app",
            "source_key",
            name="uq_wearable_workouts_athlete_id_source_app_source_key",
        ),
        Index("ix_wearable_workouts_athlete_id_local_date", "athlete_id", "local_date"),
    )

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False
    )
    source_app: Mapped[str] = mapped_column(String(16), nullable=False)
    source_key: Mapped[str] = mapped_column(String(64), nullable=False)
    workout_type: Mapped[str] = mapped_column(String(64), nullable=False)
    family: Mapped[str] = mapped_column(String(16), nullable=False)
    start_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    end_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    local_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    duration_min: Mapped[float] = mapped_column(Float, nullable=False)
    """`end_at - start_at` in minutes (the engine's workout duration)."""
    avg_hr: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_hr: Mapped[float | None] = mapped_column(Float, nullable=True)
    distance_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    """Always `wearable`."""
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    linked_session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    created_session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    duration_replaced: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    previous_duration_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    previous_session_source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("import_batches.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source_deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    """Integrations (migration 0016): when the provider deleted this workout after the athlete
    had linked or added it (the row and its session stay; docs/INTEGRATIONS.md section 5)."""


class RecoveryMetricRow(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One day's value of one recovery metric from one source app (docs/DATA_MODEL.md "Phase 6",
    docs/LOAD_MODEL.md section 11.2). `metric`: `resting_hr` (bpm), `hrv_sdnn` (ms) or
    `sleep_min` (minutes, dated by the wake-up date). Unique per athlete, metric, date and
    `source_app`; a re-import never changes a stored day. Descriptive only; owner-only."""

    __tablename__ = "recovery_metrics"
    __table_args__ = (
        UniqueConstraint(
            "athlete_id",
            "metric",
            "date",
            "source_app",
            name="uq_recovery_metrics_athlete_id_metric_date_source_app",
        ),
    )

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    metric: Mapped[str] = mapped_column(String(16), nullable=False)
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    source_app: Mapped[str] = mapped_column(String(16), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    """Always `wearable`."""
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("import_batches.id", ondelete="SET NULL"), nullable=True, index=True
    )


# --- Integrations: provider connections (docs/DATA_MODEL.md "Integrations", docs/INTEGRATIONS.md)


class ProviderConnection(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One athlete's connection to one provider (`whoop`, `garmin`). Owner-only
    (`OWNER_ONLY_TABLES`).

    Tokens are stored only as Fernet ciphertext (`app.integrations.crypto`): never logged,
    returned or exported (`DROPPED_COLUMNS`). `external_user_id` is the provider's opaque user
    id, used to route webhooks; unique per provider among `active` rows. `status`: `active`,
    `error` (repeated authorization failures: reconnect) or `revoked` (the provider ended
    access). `last_error_code` is a fixed code, never a message. `auth_failures` counts
    consecutive authorization failures (`error` at 3)."""

    __tablename__ = "provider_connections"
    __table_args__ = (
        UniqueConstraint(
            "athlete_id", "provider", name="uq_provider_connections_athlete_id_provider"
        ),
        Index(
            "uq_provider_connections_provider_external_user_id_active",
            "provider",
            "external_user_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
    )

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    external_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    access_token_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    refresh_token_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    scopes: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    connected_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    auth_failures: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )

    def __repr__(self) -> str:  # never the token columns
        return (
            f"ProviderConnection(id={self.id!s}, provider={self.provider!r}, "
            f"status={self.status!r})"
        )


class OAuthState(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One started connect flow (docs/INTEGRATIONS.md section 3). `state_hash` is the SHA-256 of
    the random state (the state itself is never stored); single use (`used_at`), 10 minutes
    (`expires_at`), bound to the athlete and provider. `code_verifier_enc` is the encrypted PKCE
    verifier (Garmin; null for WHOOP). `redirect_after` is a validated app path. Pruned by the
    daily job once expired. Owner-only."""

    __tablename__ = "oauth_states"

    state_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    code_verifier_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    redirect_after: Mapped[str] = mapped_column(String(80), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, index=True)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    def __repr__(self) -> str:
        return f"OAuthState(id={self.id!s}, provider={self.provider!r})"


class CoachQAAudit(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One Ask Zamor question (docs/COACH_QA.md "Privacy"). Metadata only: never the question,
    the answer, the facts or a model error. `status` is the `CoachAnswer` status or
    `unavailable` (provider error); the daily limit counts this athlete's rows of the UTC day
    that were not redirected. `redirect_kind` is only `health` or `injury_prediction`: crisis
    and wellbeing redirects are stored without a kind (`coach_qa.audited_redirect_kind`).
    Owner-only."""

    __tablename__ = "coach_qa_audit"
    __table_args__ = (Index("ix_coach_qa_audit_athlete_id_created_at", "athlete_id", "created_at"),)

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    redirect_kind: Mapped[str | None] = mapped_column(String(24), nullable=True)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    n_facts: Mapped[int] = mapped_column(Integer, nullable=False)
    n_citations: Mapped[int] = mapped_column(Integer, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False)


# --- Phase 7b: organizations, teams, seasons, memberships (docs/DATA_MODEL.md "Phase 7b") -----

MEMBERSHIP_OPEN = text("status <> 'ended'")
"""Partial-index predicate: a membership or invitation that has not ended (stored status)."""


class Organization(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A club, academy or federation (migration 0021). Team structure keyed by users, with no
    athlete reference: `app.core.sharing.ORGANIZATION_TABLES`. Never deleted in Phase 7b (no
    endpoint; teams, grants and memberships reference it with RESTRICT). Its creator is its only
    `org_admin`; when that account is deleted the organization stays, without an admin (open
    question, docs/PROGRESS.md P7-D16)."""

    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    """Checked by the contact-detail filter (`422 name_not_allowed`)."""
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )


class Team(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One team of an organization. Never deleted in Phase 7b (RESTRICT from grants and
    memberships), so team-scoped data can never silently become personal."""

    __tablename__ = "teams"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class Season(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A labelled date range of a team (`ends_on >= starts_on`, at most 366 days; validated by
    `SeasonCreate`). Nothing is filtered by season in Phase 7b."""

    __tablename__ = "seasons"

    team_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)


class Membership(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One person's place in a team (or, for `org_admin`, in an organization), and the invitation
    that led to it (docs/DATA_MODEL.md "Phase 7b").

    Stored `status`: `invited` (an invitation; effective `ended` / `expired` once past
    `invite_expires_at`), `active`, `suspended`, `ended` (`ended_reason` `declined`, `withdrawn`,
    `expired`, `left` or `removed`). The invited email is never stored: `invite_email_hash` is a
    keyed HMAC (label `athleteos/team-invite-email/v1`) and `invite_email_hint` a masked form for
    the inviting side. `user_id` is NULL while an invitation waits for an active, verified, adult
    account with that email; it is never set to a minor's account. Membership is not consent: no
    row here unlocks any athlete data. One non-ended row per (team, user) and per (team, invited
    email hash): partial unique indexes on both backends."""

    __tablename__ = "memberships"
    __table_args__ = (
        Index("ix_memberships_team_id_status", "team_id", "status"),
        Index("ix_memberships_user_id_status", "user_id", "status"),
        Index("ix_memberships_organization_id_role", "organization_id", "role"),
        Index(
            "ux_memberships_team_user_open",
            "team_id",
            "user_id",
            unique=True,
            postgresql_where=MEMBERSHIP_OPEN,
            sqlite_where=MEMBERSHIP_OPEN,
        ),
        Index(
            "ux_memberships_team_invite_open",
            "team_id",
            "invite_email_hash",
            unique=True,
            postgresql_where=MEMBERSHIP_OPEN,
            sqlite_where=MEMBERSHIP_OPEN,
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("teams.id", ondelete="RESTRICT"), nullable=True
    )
    """NULL only for an `org_admin` membership."""
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    """NULL for a waiting invitation, and for an ended membership whose account was deleted
    (migration 0025: SET NULL; account deletion deletes the person's open memberships and
    invitations and anonymises their ended ones, so an athlete's transition report keeps "a
    deleted account")."""
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    """A `TeamRole` value (`app.schemas.teams`); String 32 from migration 0022."""
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    ended_reason: Mapped[str | None] = mapped_column(String(16), nullable=True)
    invite_email_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    invite_email_hint: Mapped[str | None] = mapped_column(String(320), nullable=True)
    invited_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    invite_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    valid_from: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    valid_to: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    ended_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


# --- Phase 7b T3: the shared record and the audit trail (migration 0023) ---------------------

AUDIT_EVENT_SEQUENCE = Sequence("audit_events_seq", metadata=Base.metadata)
"""Postgres sequence behind `audit_events.seq` (migration 0025). SQLite has no sequences."""

_sqlite_audit_seq: dict[str, int] = {}
"""SQLite only (tests): the last `audit_events.seq` handed out, per database URL."""


def next_audit_seq(context: ExecutionContext) -> int:
    """`audit_events.seq` default: `nextval('audit_events_seq')` on Postgres (one value per row,
    also inside an executemany); on SQLite (tests only, one process) a counter seeded from
    `MAX(seq)` of that database the first time."""
    connection = context.root_connection
    if connection.dialect.name == "postgresql":
        return int(connection.execute(AUDIT_EVENT_SEQUENCE.next_value()).scalar_one())
    key = f"{connection.engine.url}#{id(connection.engine)}"
    if key not in _sqlite_audit_seq:
        current = connection.execute(text("SELECT MAX(seq) FROM audit_events")).scalar()
        _sqlite_audit_seq[key] = int(current or 0)
    _sqlite_audit_seq[key] += 1
    return _sqlite_audit_seq[key]


class Record(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One version of a record about an athlete (docs/DATA_MODEL.md "Phase 7b", P7-D1, D2, D16).

    Every version is its own row; `lineage_id` (the id of version 1) ties them together. Payload,
    `event_at`, `record_type`, `athlete_id` and `team_id` are never updated after insert; only
    `status`, `approved_*`, `superseded_at`, `archived_at` and `updated_at` change. A lineage has
    at most one `draft` and one `approved` version (`app.services.records`). A version with
    `approved_at` NULL was never approved: it is shown to its author only, whatever its status.
    The category of a row comes from its `record_type` (`app.core.sharing.ROW_CATEGORY_TABLES`).
    Human-written: `source` `reported`, `confidence` 1.0, stamped by the server."""

    __tablename__ = "records"
    __table_args__ = (
        UniqueConstraint("lineage_id", "version", name="uq_records_lineage_id_version"),
        Index("ix_records_athlete_id_record_type_status", "athlete_id", "record_type", "status"),
    )

    lineage_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("teams.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    record_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    event_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    author_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    superseded_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False)


class RestrictionSummaryRecipient(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One named recipient of one `restriction_summary` version (P7-D5). `athlete_id` equals
    the record's, so the row is filtered by its owner like every athlete-data row
    (`CATEGORY_OF_TABLE`: `restriction_summary`)."""

    __tablename__ = "restriction_summary_recipients"
    __table_args__ = (
        UniqueConstraint(
            "record_id", "recipient_user_id", name="uq_restriction_summary_recipients_record_user"
        ),
    )

    record_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("records.id", ondelete="CASCADE"), nullable=False
    )
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recipient_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )


class AuditEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Append-only audit trail of Phase 7b record reads and writes, membership changes,
    transition-report reads and account exports (P7-D10). Ids, action, outcome and a reason code
    only: never record content, names or emails. Like `access_log`, the ORM refuses updates and
    deletes (also bulk statements); the one exception is account deletion clearing a deleted
    actor (`anonymise_audit_actor`). Rows about an athlete go with that athlete (CASCADE).
    `updated_at` always equals `created_at`. Account metadata (`ACCOUNT_METADATA_TABLES`)."""

    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_subject_athlete_id_created_at", "subject_athlete_id", "created_at"),
        Index("ix_audit_events_actor_user_id_created_at", "actor_user_id", "created_at"),
    )

    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    subject_athlete_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("athletes.id", ondelete="CASCADE"), nullable=True
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("teams.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    """`allowed`, `denied` or `done`."""
    reason: Mapped[str | None] = mapped_column(String(40), nullable=True)
    object_type: Mapped[str] = mapped_column(String(24), nullable=False)
    """`record`, `membership`, `grant`, `transition_report` or `export`."""
    object_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    """No foreign key: the object may be gone (a deleted record keeps its audit rows)."""
    endpoint: Mapped[str | None] = mapped_column(String(120), nullable=True)
    seq: Mapped[int] = mapped_column(BigInteger, nullable=False, default=next_audit_seq)
    """Insertion order (migration 0025): rows written in one request share `created_at`, so
    every read of the trail orders by (`created_at`, `seq`), never by the random `id`."""


def _refuse_access_log_change(*_args: Any) -> None:
    raise RuntimeError("access_log is append-only")


event.listen(AccessLogEntry, "before_update", _refuse_access_log_change)
event.listen(AccessLogEntry, "before_delete", _refuse_access_log_change)

_ACCESS_LOG_ANONYMISE_VIEWER = "athleteos_access_log_anonymise_viewer"
"""Execution option that marks the one permitted bulk UPDATE of `access_log`
(`anonymise_access_log_viewer`). Private to this module: no other code path sets it."""


def _refuse_access_log_bulk_change(state: ORMExecuteState) -> None:
    """The append-only guard for ORM-enabled bulk statements (`session.execute(update(...))` /
    `delete(...)`), which bypass the mapper events above. Every bulk UPDATE or DELETE of
    `access_log` is refused except the account-deletion anonymisation, which only sets
    `viewer_user_id` to NULL. Rows about a deleted athlete go by the database's
    `ON DELETE CASCADE`, never through the ORM."""
    if not (state.is_update or state.is_delete):
        return
    if not any(mapper.class_ is AccessLogEntry for mapper in state.all_mappers):
        return
    if state.is_update and state.execution_options.get(_ACCESS_LOG_ANONYMISE_VIEWER) is True:
        return
    raise RuntimeError("access_log is append-only")


event.listen(OrmSession, "do_orm_execute", _refuse_access_log_bulk_change)


def anonymise_access_log_viewer(db: OrmSession, user_id: uuid.UUID) -> int:
    """Account deletion (docs/DATA_MODEL.md "Account export and deletion"): the other owners'
    `access_log` rows in which `user_id` was the viewer keep their time, category, endpoint and
    owner; only `viewer_user_id` becomes NULL ("a deleted account"). The single update the
    append-only log allows; returns the number of rows anonymised. No commit."""
    result = db.execute(
        update(AccessLogEntry)
        .where(AccessLogEntry.viewer_user_id == user_id)
        .values(viewer_user_id=None)
        .execution_options(**{_ACCESS_LOG_ANONYMISE_VIEWER: True, "synchronize_session": False})
    )
    return int(getattr(result, "rowcount", 0) or 0)


def _refuse_audit_change(*_args: Any) -> None:
    raise RuntimeError("audit_events is append-only")


event.listen(AuditEvent, "before_update", _refuse_audit_change)
event.listen(AuditEvent, "before_delete", _refuse_audit_change)

_AUDIT_ANONYMISE_ACTOR = "athleteos_audit_events_anonymise_actor"
"""Execution option marking the one permitted bulk UPDATE of `audit_events`
(`anonymise_audit_actor`). Private to this module."""


def _refuse_audit_bulk_change(state: ORMExecuteState) -> None:
    """The append-only guard of `audit_events` for ORM bulk statements (see
    `_refuse_access_log_bulk_change`): every bulk UPDATE or DELETE is refused except the
    account-deletion anonymisation, which only sets `actor_user_id` to NULL."""
    if not (state.is_update or state.is_delete):
        return
    if not any(mapper.class_ is AuditEvent for mapper in state.all_mappers):
        return
    if state.is_update and state.execution_options.get(_AUDIT_ANONYMISE_ACTOR) is True:
        return
    raise RuntimeError("audit_events is append-only")


event.listen(OrmSession, "do_orm_execute", _refuse_audit_bulk_change)


def anonymise_audit_actor(db: OrmSession, user_id: uuid.UUID) -> int:
    """Account deletion (P7-D16): audit rows in which `user_id` was the actor keep everything
    but the actor, which becomes NULL ("a deleted account"). The single update `audit_events`
    allows; returns the number of rows anonymised. No commit."""
    result = db.execute(
        update(AuditEvent)
        .where(AuditEvent.actor_user_id == user_id)
        .values(actor_user_id=None)
        .execution_options(**{_AUDIT_ANONYMISE_ACTOR: True, "synchronize_session": False})
    )
    return int(getattr(result, "rowcount", 0) or 0)


class RateLimitEvent(UUIDPrimaryKeyMixin, Base):
    """One counted request of one rate limiter (docs/DATA_MODEL.md "rate_limit_events",
    `app.core.rate_limit`). Every limiter of every process shares this table, so limits hold
    across instances and restarts.

    Holds no identifier and no athlete data: `bucket` is an HMAC-SHA256 (keyed by a server
    pepper, never stored) of the limiter scope and its key (an email, IP address, user or
    athlete id), so a raw email or IP address never reaches the database and a bucket cannot
    be linked back to a person without the pepper. `scope` names the limiter (`login`,
    `signup_ip`, ...) for operations only. Rows are append-only counters, pruned once older
    than the longest window (`prune_rate_limit_events`); there is no owner and no
    `updated_at`."""

    __tablename__ = "rate_limit_events"
    __table_args__ = (
        Index("ix_rate_limit_events_bucket_created_at", "bucket", "created_at"),
        Index("ix_rate_limit_events_created_at", "created_at"),
    )

    bucket: Mapped[str] = mapped_column(String(64), nullable=False)
    scope: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)


class JobRun(UUIDPrimaryKeyMixin, Base):
    """One run of a scheduled job (`app.jobs.daily`), the scheduler's "last run" marker
    (docs/DATA_MODEL.md "job_runs", docs/ARCHITECTURE.md "Scheduled jobs").

    Operational, not athlete data: no owner, no text, only the job name, its times, its outcome
    (`running`, `success`, `failed`) and `counts` (step name -> rows or files affected, `-1` for
    a step that failed). Written once at the start of a run and finished at its end; rows older
    than `JOB_RUNS_RETENTION_DAYS` are deleted by the daily job itself."""

    __tablename__ = "job_runs"
    __table_args__ = (Index("ix_job_runs_name_started_at", "name", "started_at"),)

    name: Mapped[str] = mapped_column(String(64), nullable=False)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    counts: Mapped[dict[str, int] | None] = mapped_column(
        json_type(none_as_null=True), nullable=True
    )


class AccountDeletion(UUIDPrimaryKeyMixin, Base):
    """The deletion ledger (docs/DATA_MODEL.md "account_deletions", docs/DEPLOYMENT.md
    "Restore"): one row per erased account, written in the same transaction as the erasure
    (`app.services.account_deletion.erase_account`).

    After a backup is restored, `python -m app.jobs.reapply_deletions` erases again every user
    whose id is listed here, so an account deleted after the dump was taken does not come back.
    Holds only the deleted user's random id and the time: no email, name or any other data,
    and no foreign key (the user row is gone). Rows older than
    `ACCOUNT_DELETIONS_RETENTION_DAYS` (35, longer than the 14-day backup window) are deleted
    by the daily job."""

    __tablename__ = "account_deletions"
    __table_args__ = (
        Index("ix_account_deletions_user_id", "user_id"),
        Index("ix_account_deletions_deleted_at", "deleted_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    deleted_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)


class AuthToken(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A single-use emailed link token (docs/DATA_MODEL.md "auth_tokens", launch final).

    `purpose`: `verify_email` (24 h), `reset_password` (30 min) or `change_email` (24 h, with the
    requested `new_email`). Only the SHA-256 of the random token is stored (`token_hash`); the
    token itself exists only in the emailed link. `used_at` marks it consumed (a token is never
    accepted twice). Owner `user_id` (ON DELETE CASCADE: tokens go with the account). Not
    exported (secrets); rows expired or used more than a day ago are deleted by the daily job."""

    __tablename__ = "auth_tokens"
    __table_args__ = (Index("ix_auth_tokens_user_id_purpose", "user_id", "purpose"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    purpose: Mapped[str] = mapped_column(String(16), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    new_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, index=True)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    def __repr__(self) -> str:  # never the hash or the address
        return f"AuthToken(id={self.id!s}, purpose={self.purpose!r})"
