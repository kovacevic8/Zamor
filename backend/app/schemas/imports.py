"""Phase 6 wearable imports and reconciliation API contracts (docs/API.md "Imports",
"Reconciliation"; docs/DATA_MODEL.md "Phase 6").

The batch request (`ImportBatchIn`) is the contract a future native companion app (HealthKit /
Health Connect on the phone) posts to; the Apple Health file import produces the same rows.
Nothing here is ever free text: workout types are normalized by the engine and unknown types are
stored as `other`; source keys are opaque ids restricted to a safe alphabet.
"""

import datetime as dt
import math
import uuid
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.load_engine.reconcile import ReasonCode
from app.schemas.common import Source, Sport

MAX_BATCH_ITEMS = 2000
MAX_WORKOUT_HOURS = 24


class SourceApp(StrEnum):
    """Where an imported workout or recovery value came from. `whoop` and `garmin` arrive only
    through provider connections (docs/INTEGRATIONS.md), never through `POST /imports/batch`."""

    APPLE_HEALTH = "apple_health"
    HEALTH_CONNECT = "health_connect"
    WHOOP = "whoop"
    GARMIN = "garmin"


class BatchSourceApp(StrEnum):
    """The source apps a companion-app batch may name (`ImportBatchIn.source_app`)."""

    APPLE_HEALTH = "apple_health"
    HEALTH_CONNECT = "health_connect"


class WorkoutStatus(StrEnum):
    UNREVIEWED = "unreviewed"
    LINKED = "linked"
    ADDED = "added"
    IGNORED = "ignored"


RecoveryMetricName = Literal["resting_hr", "hrv_sdnn", "hrv_rmssd", "sleep_min"]
"""`hrv_rmssd` in a batch: `health_connect` only (Health Connect's HRV record is RMSSD; Apple
Health reports SDNN, so `apple_health` + `hrv_rmssd` is a `422`)."""

RECOVERY_BOUNDS: dict[str, tuple[float, float]] = {
    "resting_hr": (20.0, 200.0),
    "hrv_sdnn": (1.0, 500.0),
    "hrv_rmssd": (1.0, 500.0),  # provider connections only (docs/INTEGRATIONS.md section 4)
    "sleep_min": (1.0, 1440.0),
}
"""Accepted values per metric (bpm, ms, minutes); anything else is rejected as implausible."""

SourceKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._:-]{1,64}$")]
WorkoutTypeIn = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_ ]{1,64}$")]
HeartRate = Annotated[float, Field(ge=20.0, le=250.0, allow_inf_nan=False)]


# --- import results ---------------------------------------------------------------------------


class ImportCounts(BaseModel):
    """What an import did. Counts only: never file names or content."""

    model_config = ConfigDict(extra="forbid")

    workouts_new: int = Field(ge=0)
    workouts_existing: int = Field(ge=0, description="Already imported (same source key).")
    recovery_days: int = Field(ge=0, description="New recovery values (metric-days) stored.")
    recovery_existing: int = Field(ge=0, description="Metric-days already stored; unchanged.")
    skipped: int = Field(
        ge=0,
        description="Items of a kept type that were dropped: older than the import window, in "
        "the future, unparseable or out of range.",
    )


class ImportResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_id: uuid.UUID
    source_app: SourceApp
    counts: ImportCounts


# --- background file import (launch final L4) -------------------------------------------------


class ImportJobStatus(StrEnum):
    PROCESSING = "processing"
    DONE = "done"
    FAILED = "failed"


ImportJobErrorCode = Literal["invalid_import", "import_too_large", "import_failed"]
"""Why a background import failed: the file is not a readable export (`invalid_import`), its
zip or export.xml passes a cap once opened (`import_too_large`), or the worker failed or was
interrupted (`import_failed`, also set by the daily job for a job stuck over an hour)."""


class ImportJobAccepted(BaseModel):
    """`202` of `POST /imports/apple-health`: the upload is on the server and is being parsed."""

    model_config = ConfigDict(extra="forbid")

    job_id: uuid.UUID
    status: Literal["processing"] = "processing"


class ImportJobOut(BaseModel):
    """`GET /imports/jobs/{id}`. Counts and codes only: never a file name or file content."""

    model_config = ConfigDict(extra="forbid")

    job_id: uuid.UUID
    status: ImportJobStatus
    source_app: SourceApp
    counts: ImportCounts | None = Field(description="Set when `status` is `done`, else null.")
    batch_id: uuid.UUID | None = Field(
        description="The stored import record when `done` (null once that record is deleted)."
    )
    error_code: ImportJobErrorCode | None = Field(
        description="Set when `status` is `failed`, else null."
    )
    error_message: str | None = Field(
        description="Safety-reviewed copy for `error_code` (the same text as the synchronous "
        "error of that code), else null."
    )
    created_at: dt.datetime
    finished_at: dt.datetime | None


# --- batch import (companion-app contract) ----------------------------------------------------


class BatchWorkoutIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_key: SourceKey = Field(description="The source's record id (e.g. a UUID).")
    workout_type: WorkoutTypeIn = Field(
        description="HealthKit `HKWorkoutActivityType...` or Health Connect `EXERCISE_TYPE_...` "
        "name; unknown types are stored as `other`."
    )
    start_at: AwareDatetime
    end_at: AwareDatetime
    avg_hr: HeartRate | None = None
    max_hr: HeartRate | None = None
    distance_m: Annotated[float, Field(ge=0, le=1_000_000, allow_inf_nan=False)] | None = None

    @model_validator(mode="after")
    def _interval(self) -> Self:
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        if self.end_at - self.start_at > dt.timedelta(hours=MAX_WORKOUT_HOURS):
            raise ValueError(f"a workout can last at most {MAX_WORKOUT_HOURS} hours")
        return self


class BatchRecoveryIn(BaseModel):
    """One day's value. Sleep is dated by the wake-up date (minutes asleep that night)."""

    model_config = ConfigDict(extra="forbid")

    metric: RecoveryMetricName
    date: dt.date
    value: float = Field(allow_inf_nan=False)

    @model_validator(mode="after")
    def _plausible(self) -> Self:
        low, high = RECOVERY_BOUNDS[self.metric]
        if not (math.isfinite(self.value) and low <= self.value <= high):
            raise ValueError(f"{self.metric} must be between {low:g} and {high:g}")
        return self


class ImportBatchIn(BaseModel):
    """`POST /imports/batch`: the normalized import contract for a native companion app."""

    model_config = ConfigDict(extra="forbid")

    source_app: BatchSourceApp
    workouts: list[BatchWorkoutIn] = Field(default_factory=list, max_length=MAX_BATCH_ITEMS)
    recovery: list[BatchRecoveryIn] = Field(default_factory=list, max_length=MAX_BATCH_ITEMS)

    @model_validator(mode="after")
    def _size(self) -> Self:
        if len(self.workouts) + len(self.recovery) > MAX_BATCH_ITEMS:
            raise ValueError(f"a batch holds at most {MAX_BATCH_ITEMS} items in total")
        if self.source_app is BatchSourceApp.APPLE_HEALTH and any(
            value.metric == "hrv_rmssd" for value in self.recovery
        ):
            raise ValueError("apple_health reports HRV as hrv_sdnn, not hrv_rmssd")
        return self


# --- reconciliation ---------------------------------------------------------------------------


class WorkoutOut(BaseModel):
    """An imported workout as its owner sees it."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: uuid.UUID
    source_app: SourceApp
    workout_type: str = Field(description="Engine-normalized type, `other` when unknown.")
    family: str
    start_at: dt.datetime
    end_at: dt.datetime
    local_date: dt.date
    duration_min: float = Field(description="end_at - start_at, in minutes.")
    avg_hr: float | None
    max_hr: float | None
    distance_m: float | None
    source: Source
    confidence: float
    status: WorkoutStatus
    linked_session_id: uuid.UUID | None
    created_session_id: uuid.UUID | None
    duration_replaced: bool = Field(
        description="True while a link uses this workout's duration for the session."
    )
    source_deleted_at: dt.datetime | None = Field(
        default=None,
        description="When the provider (WHOOP, Garmin) deleted this workout after the athlete "
        "had linked it or added it as a session; null otherwise. The session stays.",
    )
    created_at: dt.datetime


class SuggestedSession(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    session_date: dt.date
    sport: Sport
    activity_names: list[str] = Field(
        description="Knowledge-base names of the session's activities (`Unrecognised "
        "activity` for an unmapped one); never the athlete's own words."
    )
    duration_min: float | None


class LinkSuggestionOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session: SuggestedSession
    score: float = Field(ge=0.0, le=1.0)
    reasons: list[ReasonCode]
    start_gap_min: float | None


class WorkoutReviewItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workout: WorkoutOut
    suggestion: LinkSuggestionOut | None = Field(
        description="The engine's suggested session (unreviewed workouts only; deterministic)."
    )


class WorkoutListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[WorkoutReviewItem]
    total: int
    limit: int
    offset: int
    engine_version: str


WorkoutStatusFilter = Literal["unreviewed", "linked", "added", "ignored", "all"]


class LinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: uuid.UUID
    use_wearable_duration: bool = Field(
        default=False,
        description="False (default): the session keeps its own duration and load. True: the "
        "session's duration becomes the workout's (duration source `wearable`) and its load is "
        "recomputed.",
    )


class AddAsSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_rpe: float = Field(ge=0.0, le=10.0, allow_inf_nan=False)
    canonical_id: (
        Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+$", max_length=80)] | None
    ) = Field(
        default=None,
        description="A minutes-based knowledge-base activity compatible with the workout's "
        "family; omitted = the family's generic activity.",
    )
