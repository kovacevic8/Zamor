"""Phase 6 recovery and response-analysis API contracts (docs/API.md "Recovery", "Insights").

The summaries and analyses are the engine's own frozen models (`app.load_engine.recovery`,
`app.load_engine.associations`, docs/LOAD_MODEL.md sections 11.2 and 11.3), returned as they
are: fixed descriptive templates, `source` and `confidence` on every result.
"""

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field

from app.load_engine.associations import Association
from app.load_engine.recovery import (
    RecoveryMetric,
    RecoverySummary,
    SelectionReason,
    SourceSelection,
)
from app.schemas.imports import SourceApp


class RecoveryPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: dt.date
    value: float
    source_app: SourceApp


class RecoveryMetricOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric: RecoveryMetric
    summary: RecoverySummary
    series: list[RecoveryPoint] = Field(
        description="The metric's values in the 28 days ending today (athlete's timezone), "
        "oldest first; one value per date, all from `source_app`."
    )
    source_app: SourceApp | None = Field(
        default=None,
        description="The source app whose values the summary and series use (the engine's "
        "`select_recovery_source`: most days in the 28 days ending today; ties whoop, garmin, "
        "apple_health, health_connect). Null when the metric has no value.",
    )
    selected_source: SourceSelection | None = Field(
        default=None,
        description="The engine's full `SourceSelection` (source_app, reason, days in the "
        "window, window_start/end, other_sources); null when the metric has no value. "
        "`source_app`, `selection_reason` and `other_sources` repeat its fields for convenience.",
    )
    selection_reason: SelectionReason | None = Field(
        default=None, description="`only_source`, `most_days` or `tie_break_order`."
    )
    other_sources: list[SourceApp] = Field(
        default_factory=list,
        description="Other source apps holding values of this metric (stored, not used in the "
        'summary): shown as "also from".',
    )


class RecoveryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    today: dt.date
    metrics: list[RecoveryMetricOut]
    engine_version: str


class AssociationsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[Association]
    first_date: dt.date = Field(description="First day of the history the analyses read.")
    last_date: dt.date
    engine_version: str
