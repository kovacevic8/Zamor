"""Wearable-vs-logged reconciliation (Phase 6). See docs/LOAD_MODEL.md section 11.1.

Pure functions: no I/O, clock, randomness, LLM or database. The matcher only **suggests** a link
between an imported workout and a logged session; it never produces, changes or removes a load.
Imported workouts never count toward load on their own: the weekly aggregation
(`aggregate.weekly_summary`) only ever receives logged sessions (`SessionLoadInput`), so an
unconfirmed workout cannot change any session or weekly number (the invariant of section 11.1).
A workout reaches the load model only when the athlete confirms it, either as a new session
(`wearable_session_inputs`: duration from the device, RPE reported) or as the wearable duration
of a linked session (`linked_duration_choice`).

Every rule, weight and threshold below is an expert default, not yet reviewed by a sport
scientist (pre-launch checklist).
"""

import datetime as dt
import math
import re
from collections.abc import Mapping, Sequence
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.knowledge.models import ActivityDefinition, KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import SOURCE_CERTAINTY_ORDER
from app.load_engine.session_rpe import session_rpe_load
from app.schemas.common import ActivityKind, Source, Sport

# --- families --------------------------------------------------------------------------------

WorkoutFamily = Literal[
    "tennis",
    "racket_other",
    "strength",
    "running",
    "cycling",
    "walking",
    "hiit",
    "mobility",
    "swimming",
    "other",
]
"""Activity family of an imported workout, from `WORKOUT_TYPE_FAMILY` (section 11.1)."""

SessionFamily = Literal[
    "tennis",
    "strength",
    "running",
    "cycling",
    "conditioning",
    "mobility",
    "swimming",
    "other",
]
"""Activity family of a logged session's activity, from its KB entry (`activity_family`)."""

WORKOUT_TYPE_FAMILY: Mapping[str, WorkoutFamily] = {
    # racket sports
    "tennis": "tennis",
    "badminton": "racket_other",
    "squash": "racket_other",
    "racquetball": "racket_other",
    "table_tennis": "racket_other",
    "pickleball": "racket_other",
    "padel": "racket_other",
    # strength
    "traditional_strength_training": "strength",
    "functional_strength_training": "strength",
    "strength_training": "strength",
    "weightlifting": "strength",
    "core_training": "strength",
    "powerlifting": "strength",  # WHOOP
    # running
    "running": "running",
    "running_treadmill": "running",
    "treadmill_running": "running",  # Garmin
    "trail_running": "running",  # Garmin
    # cycling
    "cycling": "cycling",
    "biking": "cycling",
    "biking_stationary": "cycling",
    "hand_cycling": "cycling",
    "indoor_cycling": "cycling",  # Garmin
    "spin": "cycling",  # WHOOP
    # walking
    "walking": "walking",
    "hiking": "walking",
    # interval / mixed conditioning
    "high_intensity_interval_training": "hiit",
    "mixed_cardio": "hiit",
    "cross_training": "hiit",
    "jump_rope": "hiit",
    "boot_camp": "hiit",
    "calisthenics": "hiit",
    "hiit": "hiit",  # WHOOP, Garmin
    "functional_fitness": "hiit",  # WHOOP (mixed strength and conditioning)
    "cardio": "hiit",  # Garmin (generic cardio, like Apple's mixed cardio)
    # mobility / yoga
    "yoga": "mobility",
    "pilates": "mobility",
    "flexibility": "mobility",
    "mind_and_body": "mobility",
    "stretching": "mobility",
    "cooldown": "mobility",
    "preparation_and_recovery": "mobility",
    # swimming
    "swimming": "swimming",
    "swimming_pool": "swimming",
    "swimming_open_water": "swimming",
    "lap_swimming": "swimming",  # Garmin
    "open_water_swimming": "swimming",  # Garmin
    # explicitly generic: WHOOP `activity`, Garmin `OTHER`, and rowing (no rowing family; same
    # as Apple Health's rowing, which is unmapped)
    "activity": "other",
    "other": "other",
    "rowing": "other",
}
"""Normalized workout type (see `normalize_workout_type`) -> family. Anything else is `other`.

Sources: Apple Health `HKWorkoutActivityType*`, Health Connect `EXERCISE_TYPE_*`, WHOOP API v2
`sport_name` (lowercase, e.g. `functional fitness`) and Garmin activity types (uppercase, e.g.
`TREADMILL_RUNNING`). Names shared by several sources (`tennis`, `running`, `cycling`, `yoga`,
`walking`, `hiking`, `padel`, `pickleball`, `squash`, `badminton`, `weightlifting`,
`strength_training`, `pilates`, `stretching`, `swimming`) map once."""

FAMILY_COMPATIBILITY: Mapping[WorkoutFamily, frozenset[SessionFamily]] = {
    "tennis": frozenset({"tennis"}),
    "racket_other": frozenset({"tennis"}),
    "strength": frozenset({"strength", "conditioning"}),
    "running": frozenset({"running", "conditioning"}),
    "cycling": frozenset({"cycling", "conditioning"}),
    "walking": frozenset({"running"}),
    "hiit": frozenset({"conditioning", "strength", "running"}),
    "mobility": frozenset({"mobility"}),
    "swimming": frozenset({"swimming"}),
    "other": frozenset({"other"}),
}
"""Workout family -> the session families it may be linked to (section 11.1 table)."""

_SPORT_FAMILY: Mapping[Sport, SessionFamily] = {
    Sport.TENNIS: "tennis",
    Sport.RUNNING: "running",
    Sport.STRENGTH: "strength",
    Sport.SWIMMING: "swimming",
}

_PREFIXES = ("hk_workout_activity_type_", "exercise_type_")


def normalize_workout_type(workout_type: str) -> str:
    """`HKWorkoutActivityTypeTraditionalStrengthTraining` -> `traditional_strength_training`;
    `EXERCISE_TYPE_TENNIS` -> `tennis`; `Table Tennis` -> `table_tennis`; WHOOP
    `functional fitness` -> `functional_fitness`; Garmin `TREADMILL_RUNNING` ->
    `treadmill_running`. Lowercase, any run of non-alphanumerics -> one underscore."""
    text = workout_type.strip()
    text = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", "_", text)  # HKWorkout -> HK_Workout
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", text)  # CamelCase -> Camel_Case
    text = re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_").lower()
    for prefix in _PREFIXES:
        if text.startswith(prefix):
            return text[len(prefix) :]
    return text


def workout_family(workout_type: str) -> WorkoutFamily:
    """The family of a workout type from the fixed mapping; unknown types are `other`."""
    return WORKOUT_TYPE_FAMILY.get(normalize_workout_type(workout_type), "other")


def activity_family(activity: ActivityDefinition) -> SessionFamily:
    """The family of a KB activity, from its sport, kind and movement patterns (section 11.1)."""
    # the sport decides first, then the kind of activity
    if activity.sport in _SPORT_FAMILY:
        return _SPORT_FAMILY[activity.sport]
    if activity.kind is ActivityKind.STRENGTH:
        return "strength"
    if activity.kind in (ActivityKind.MOBILITY, ActivityKind.RECOVERY):
        return "mobility"
    if "cycling" in activity.movement_patterns:
        return "cycling"
    if activity.kind is ActivityKind.CONDITIONING:
        return "conditioning"
    return "other"


def session_families(
    sport: Sport, canonical_ids: Sequence[str | None], kb: KnowledgeBase
) -> frozenset[SessionFamily]:
    """The families of a logged session: one per activity with a known `canonical_id`, plus the
    family of the session's sport. Unknown or missing ids add nothing; a session with neither a
    mapped activity nor a family sport is `{"other"}`."""
    families: set[SessionFamily] = set()
    if sport in _SPORT_FAMILY:
        families.add(_SPORT_FAMILY[sport])
    for canonical_id in canonical_ids:
        if canonical_id is None:
            continue
        entry = kb.activities.get(canonical_id)
        if entry is not None:
            families.add(activity_family(entry))
    return frozenset(families) if families else frozenset({"other"})


# --- inputs and outputs -----------------------------------------------------------------------

START_WINDOW_MIN = 90.0
"""A session start within this many minutes of the workout start counts as close in time."""
DURATION_TOLERANCE = 0.30
"""Durations within +-30 % of the logged session's duration count as similar."""
SCORE_POINTS: Mapping[str, int] = {
    "same_local_date": 2,
    "compatible_activity_family": 2,
    "same_activity_family": 1,
    "start_within_90_min": 3,
    "time_overlap": 1,
    "duration_similar": 1,
}
"""Points per reason code; score = points / 10 (maximum 1.0). Integer points keep ties exact."""

ReasonCode = Literal[
    "same_local_date",
    "compatible_activity_family",
    "same_activity_family",
    "start_within_90_min",
    "time_overlap",
    "duration_similar",
]

_REASON_ORDER: tuple[ReasonCode, ...] = (
    "same_local_date",
    "compatible_activity_family",
    "same_activity_family",
    "start_within_90_min",
    "time_overlap",
    "duration_similar",
)


def _check_aware(value: dt.datetime, name: str) -> dt.datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value


class ImportedWorkout(BaseModel):
    """An imported workout as the matcher sees it (the caller maps its stored row)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    workout_id: UUID
    start: dt.datetime = Field(description="Timezone-aware start instant.")
    end: dt.datetime = Field(description="Timezone-aware end instant, >= start.")
    local_date: dt.date = Field(
        description="The athlete's calendar date of `start` in their timezone (`local_date_of`)."
    )
    family: WorkoutFamily
    already_linked: bool = False

    @property
    def duration_min(self) -> float:
        return (self.end - self.start).total_seconds() / 60.0


class LoggedSessionRef(BaseModel):
    """A logged session as the matcher sees it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    session_id: UUID
    local_date: dt.date
    start: dt.datetime | None = Field(
        default=None, description="Timezone-aware start instant when the athlete gave one."
    )
    duration_min: float | None = Field(default=None, gt=0)
    families: frozenset[SessionFamily] = Field(min_length=1)
    already_linked: bool = False


class LinkSuggestion(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    session_id: UUID
    score: float = Field(ge=0.0, le=1.0)
    reasons: list[ReasonCode]
    start_gap_min: float | None = Field(
        description="|workout start - session start| in minutes; null when the session has no "
        "start time."
    )


class WorkoutMatch(BaseModel):
    """One unlinked workout and at most one suggested session (null when none qualifies)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    workout_id: UUID
    suggestion: LinkSuggestion | None
    engine_version: str = ENGINE_VERSION


def local_date_of(instant: dt.datetime, tz: dt.tzinfo) -> dt.date:
    """The calendar date of an aware instant in the athlete's timezone (pure: the caller builds
    the `tzinfo`, e.g. `zoneinfo.ZoneInfo(athlete.timezone)`)."""
    return _check_aware(instant, "instant").astimezone(tz).date()


# --- scoring ----------------------------------------------------------------------------------


def _candidate(
    workout: ImportedWorkout, session: LoggedSessionRef
) -> tuple[int, float | None, list[ReasonCode]] | None:
    """(points, start gap in minutes, reasons) for an eligible pair, else None."""
    # different day, not a match
    if workout.local_date != session.local_date:
        return None
    compatible = FAMILY_COMPATIBILITY[workout.family]
    # e.g. a "running" workout from the watch can't be linked to a mobility session
    if not compatible & session.families:
        return None
    reasons: list[ReasonCode] = ["same_local_date", "compatible_activity_family"]
    if workout.family in session.families:
        reasons.append("same_activity_family")

    gap: float | None = None
    if session.start is not None:
        # minutes between the two start times
        gap = abs((workout.start - session.start).total_seconds()) / 60.0
        session_end = (
            session.start + dt.timedelta(minutes=session.duration_min)
            if session.duration_min is not None
            else session.start
        )
        overlap = workout.start <= session_end and session.start <= workout.end
        within = gap <= START_WINDOW_MIN
        # too far apart and no overlap
        if not (within or overlap):
            return None
        if within:
            reasons.append("start_within_90_min")
        if overlap:
            reasons.append("time_overlap")
    # about the same length (within 30%)
    if session.duration_min is not None and (
        abs(workout.duration_min - session.duration_min)
        <= DURATION_TOLERANCE * session.duration_min
    ):
        reasons.append("duration_similar")
    reasons.sort(key=_REASON_ORDER.index)
    # add up the points for every reason that applied
    return sum(SCORE_POINTS[r] for r in reasons), gap, reasons


def _check_unique(ids: Sequence[UUID], what: str) -> None:
    if len(set(ids)) != len(ids):
        raise ValueError(f"duplicate {what} id")


def suggest_links(
    workouts: Sequence[ImportedWorkout], sessions: Sequence[LoggedSessionRef]
) -> list[WorkoutMatch]:
    """Suggest at most one logged session per unlinked workout (section 11.1).

    Eligible pairs: same local date, compatible family, and (when the session has a start time)
    a start within 90 min or overlapping intervals. Pairs are taken greedily in the order
    (score desc, start gap asc with unknown last, session id, workout id); a session or workout
    already taken, or already linked, is skipped, so links stay one-to-one. Output: one entry per
    unlinked workout, ordered by (start, workout id). Input order never changes the result.
    """
    _check_unique([w.workout_id for w in workouts], "workout")
    _check_unique([s.session_id for s in sessions], "session")
    for w in workouts:
        _check_aware(w.start, "workout start")
        _check_aware(w.end, "workout end")
        if w.end < w.start:
            raise ValueError("workout end is before its start")
    for s in sessions:
        if s.start is not None:
            _check_aware(s.start, "session start")

    # only workouts and sessions that aren't linked yet
    open_workouts = sorted(
        (w for w in workouts if not w.already_linked), key=lambda w: (w.start, w.workout_id)
    )
    open_sessions = [s for s in sessions if not s.already_linked]

    pairs: list[tuple[int, float, UUID, UUID, float | None, list[ReasonCode]]] = []
    for w in open_workouts:
        for s in open_sessions:
            found = _candidate(w, s)
            if found is None:
                continue
            points, gap, reasons = found
            # no start time -> sort it last
            gap_key = math.inf if gap is None else gap
            pairs.append((-points, gap_key, s.session_id, w.workout_id, gap, reasons))
    pairs.sort(key=lambda p: (p[0], p[1], p[2], p[3]))

    chosen: dict[UUID, LinkSuggestion] = {}
    taken_sessions: set[UUID] = set()
    for neg_points, _, session_id, workout_id, gap, reasons in pairs:
        # greedy: best pair first, and every workout and session gets used once
        if workout_id in chosen or session_id in taken_sessions:
            continue
        taken_sessions.add(session_id)
        chosen[workout_id] = LinkSuggestion(
            session_id=session_id,
            score=-neg_points / 10,
            reasons=reasons,
            start_gap_min=gap,
        )
    return [
        WorkoutMatch(workout_id=w.workout_id, suggestion=chosen.get(w.workout_id))
        for w in open_workouts
    ]


# --- confirmed workouts -----------------------------------------------------------------------

WEARABLE_SESSION_CONFIDENCE = 0.9
"""Confidence of a session created from a confirmed workout (expert default, section 11.1):
the duration is device-measured (auto-detected start/stop and pauses add some uncertainty) and
the RPE is a structured athlete entry, so no parse uncertainty applies."""

DurationSource = Literal["reported", "wearable"]


class WearableSessionInputs(BaseModel):
    """What "add as session" stores for a confirmed workout (section 11.1)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    session_date: dt.date
    duration_min: float = Field(gt=0)
    duration_source: Literal["wearable"] = "wearable"
    session_rpe: float = Field(ge=0, le=10)
    rpe_source: Literal["reported"] = "reported"
    session_rpe_load: float = Field(ge=0)
    unit: Literal["AU"] = "AU"
    source: Source = Field(description="Least certain input source: `wearable`.")
    confidence: float = Field(ge=0.0, le=1.0)
    engine_version: str = ENGINE_VERSION


def _least_certain(*sources: Source) -> Source:
    return max(sources, key=SOURCE_CERTAINTY_ORDER.index)


def wearable_session_inputs(workout: ImportedWorkout, rpe: float) -> WearableSessionInputs:
    """Inputs of a session created from a confirmed workout: duration from the device
    (`end - start`), session RPE reported by the athlete (required), load = section 1."""
    _check_aware(workout.start, "workout start")
    _check_aware(workout.end, "workout end")
    duration = workout.duration_min
    load = session_rpe_load(duration, rpe)  # raises for duration <= 0 or RPE outside 0-10
    return WearableSessionInputs(
        session_date=workout.local_date,
        duration_min=duration,
        session_rpe=rpe,
        session_rpe_load=load,
        source=_least_certain(Source.REPORTED, Source.WEARABLE),
        confidence=WEARABLE_SESSION_CONFIDENCE,
    )


class LinkedDurationChoice(BaseModel):
    """The duration (and resulting session-RPE load) of a session linked to a workout."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    duration_min: float | None
    duration_source: DurationSource | None
    session_rpe_load: float | None
    unit: Literal["AU"] = "AU"
    engine_version: str = ENGINE_VERSION


def linked_duration_choice(
    session_duration_min: float | None,
    session_rpe: float | None,
    workout: ImportedWorkout,
    *,
    use_wearable_duration: bool,
) -> LinkedDurationChoice:
    """Linking alone never changes the session load: with `use_wearable_duration=False` the
    session keeps its own (reported) duration and the load is exactly section 1's
    `duration x RPE` of the logged values. Only when the athlete chooses the wearable duration
    does the duration (and so the load) come from the workout. Null load when either input is
    missing."""
    # linking alone never changes the load. only if they pick the watch's duration
    if use_wearable_duration:
        duration: float | None = workout.duration_min
        duration_source: DurationSource | None = "wearable"
    else:
        duration = session_duration_min
        duration_source = "reported" if session_duration_min is not None else None
    load = (
        session_rpe_load(duration, session_rpe)
        if duration is not None and session_rpe is not None
        else None
    )
    return LinkedDurationChoice(
        duration_min=duration, duration_source=duration_source, session_rpe_load=load
    )
