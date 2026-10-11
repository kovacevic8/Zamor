"""Phase 6 recovery and response-analysis API contracts (docs/API.md "Recovery", "Insights").

The summaries and analyses are the engine's own frozen models (`app.load_engine.recovery`,
`app.load_engine.associations`, docs/LOAD_MODEL.md sections 11.2 and 11.3), returned as they
are: fixed descriptive templates, `source` and `confidence` on every result.
"""

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field

from app.load_engine.associations import Association
from app.load_engine.recovery import RecoveryMetric, RecoverySummary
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
        "oldest first; one value per date."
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
