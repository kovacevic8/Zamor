"""Recovery metrics (Phase 6 AC6.3; docs/API.md "Recovery"; docs/LOAD_MODEL.md section 11.2).

Resting heart rate, HRV (SDNN) and sleep duration, each described by the engine's
`recovery_summary` against the athlete's own 28-day baseline (fixed descriptive templates; no
readiness score, no verdict). Owner-only: recovery is not a sharing category and has no shared
read path. When two source apps hold a value for the same date, one is used, in the fixed order
`SOURCE_PREFERENCE` (the engine takes one value per date).
"""

import datetime as dt
import logging

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Athlete, RecoveryMetricRow
from app.load_engine import ENGINE_VERSION
from app.load_engine.recovery import (
    RECOVERY_METRICS,
    RecoveryMetric,
    RecoverySummary,
    RecoveryValue,
    recovery_summary,
)
from app.schemas.common import Source
from app.schemas.imports import SourceApp
from app.schemas.recovery import RecoveryMetricOut, RecoveryPoint, RecoveryResponse
from app.services.auth import today_in_timezone

logger = logging.getLogger(__name__)

SOURCE_PREFERENCE: tuple[str, ...] = (SourceApp.APPLE_HEALTH.value, SourceApp.HEALTH_CONNECT.value)
SERIES_DAYS = 28


def daily_rows(
    db: Session,
    athlete: Athlete,
    metric: RecoveryMetric,
    first: dt.date | None = None,
    last: dt.date | None = None,
) -> dict[dt.date, RecoveryMetricRow]:
    """One row per date (the preferred source app's), filtered by athlete."""
    query = select(RecoveryMetricRow).where(
        RecoveryMetricRow.athlete_id == athlete.id, RecoveryMetricRow.metric == metric
    )
    if first is not None:
        query = query.where(RecoveryMetricRow.date >= first)
    if last is not None:
        query = query.where(RecoveryMetricRow.date <= last)
    rank = {app: index for index, app in enumerate(SOURCE_PREFERENCE)}
    chosen: dict[dt.date, RecoveryMetricRow] = {}
    for row in db.scalars(query):
        current = chosen.get(row.date)
        if current is None or rank.get(row.source_app, len(rank)) < rank.get(
            current.source_app, len(rank)
        ):
            chosen[row.date] = row
    return dict(sorted(chosen.items()))


def summary_of(rows: dict[dt.date, RecoveryMetricRow], metric: RecoveryMetric) -> RecoverySummary:
    return recovery_summary(
        metric,
        [
            RecoveryValue(
                date=day, value=row.value, source=Source(row.source), confidence=row.confidence
            )
            for day, row in rows.items()
        ],
    )


def summaries(
    db: Session, athlete: Athlete, today: dt.date
) -> dict[RecoveryMetric, tuple[RecoverySummary, dict[dt.date, RecoveryMetricRow]]]:
    """Every metric's summary over the values up to `today`, with the rows it read."""
    out: dict[RecoveryMetric, tuple[RecoverySummary, dict[dt.date, RecoveryMetricRow]]] = {}
    for metric in RECOVERY_METRICS:
        rows = daily_rows(db, athlete, metric, last=today)
        out[metric] = (summary_of(rows, metric), rows)
    return out


def get_recovery(db: Session, athlete: Athlete, now: dt.datetime) -> RecoveryResponse:
    today = today_in_timezone(athlete.timezone, now)
    first = today - dt.timedelta(days=SERIES_DAYS - 1)
    metrics: list[RecoveryMetricOut] = []
    for metric, (summary, rows) in summaries(db, athlete, today).items():
        metrics.append(
            RecoveryMetricOut(
                metric=metric,
                summary=summary,
                series=[
                    RecoveryPoint(date=day, value=row.value, source_app=SourceApp(row.source_app))
                    for day, row in rows.items()
                    if day >= first
                ],
            )
        )
    return RecoveryResponse(today=today, metrics=metrics, engine_version=ENGINE_VERSION)


def delete_recovery(db: Session, athlete: Athlete, source_app: SourceApp | None) -> int:
    """Delete the athlete's imported recovery values (one source app, or all). Returns the
    number of rows deleted."""
    statement = delete(RecoveryMetricRow).where(RecoveryMetricRow.athlete_id == athlete.id)
    if source_app is not None:
        statement = statement.where(RecoveryMetricRow.source_app == source_app.value)
    result = db.execute(statement.execution_options(synchronize_session=False))
    db.commit()
    deleted = int(getattr(result, "rowcount", 0) or 0)
    logger.info(
        "recovery deleted athlete_id=%s source_app=%s rows=%d",
        athlete.id,
        source_app.value if source_app is not None else "all",
        deleted,
    )
    return deleted
