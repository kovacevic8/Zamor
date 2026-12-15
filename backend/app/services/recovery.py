"""Recovery metrics (Phase 6 AC6.3; docs/API.md "Recovery"; docs/LOAD_MODEL.md section 11.2).

Resting heart rate, HRV (SDNN, Apple Health), HRV (RMSSD, WHOOP / Garmin / Health Connect) and
sleep duration, each described by the engine's `recovery_summary`: the mean of the 7 days
ending today against the athlete's own range over the 28 days before those 7 (fixed descriptive
templates; no readiness score, no verdict). Owner-only:
recovery is not a sharing category and has no shared read path.

One source per metric (integrations default 3): when several source apps hold values of a
metric, the engine's `select_recovery_source` picks the one with the most days in the 28 days
ending today (ties: whoop, garmin, apple_health, health_connect). The summary, the series, the
response analyses (`insights`) and the Ask Zamor facts (`coach_facts`) all read that source's
values only; the other sources stay stored and are listed as `other_sources`.
"""

import datetime as dt
import logging
from typing import NamedTuple

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Athlete, RecoveryMetricRow
from app.load_engine import ENGINE_VERSION
from app.load_engine.recovery import (
    RECOVERY_METRICS,
    RecoveryMetric,
    RecoverySummary,
    RecoveryValue,
    SourceSelection,
    recovery_summary,
    select_recovery_source,
)
from app.schemas.common import Source
from app.schemas.imports import SourceApp
from app.schemas.recovery import RecoveryMetricOut, RecoveryPoint, RecoveryResponse
from app.services.auth import today_in_timezone

logger = logging.getLogger(__name__)

SERIES_DAYS = 28


def _value(row: RecoveryMetricRow) -> RecoveryValue:
    return RecoveryValue(
        date=row.date, value=row.value, source=Source(row.source), confidence=row.confidence
    )


def select_source(
    db: Session, athlete: Athlete, metric: RecoveryMetric, today: dt.date
) -> tuple[SourceSelection | None, dict[dt.date, RecoveryMetricRow]]:
    """The engine's source selection for `metric` as of `today` (values up to `today`), and the
    chosen source's rows by date (one row per date: the table is unique per metric, date and
    source app). `(None, {})` when the athlete has no value of the metric."""
    by_source: dict[str, list[RecoveryMetricRow]] = {}
    query = select(RecoveryMetricRow).where(
        RecoveryMetricRow.athlete_id == athlete.id,
        RecoveryMetricRow.metric == metric,
        RecoveryMetricRow.date <= today,
    )
    for row in db.scalars(query):
        by_source.setdefault(row.source_app, []).append(row)
    selection = select_recovery_source(
        {app: [_value(row) for row in rows] for app, rows in by_source.items()},
        metric=metric,
        latest_date=today,
    )
    if selection is None:
        return None, {}
    chosen = {row.date: row for row in by_source[selection.source_app]}
    return selection, dict(sorted(chosen.items()))


def daily_rows(
    db: Session,
    athlete: Athlete,
    metric: RecoveryMetric,
    today: dt.date,
    first: dt.date | None = None,
) -> dict[dt.date, RecoveryMetricRow]:
    """The selected source's rows (as of `today`) from `first` to `today`, filtered by athlete."""
    _selection, rows = select_source(db, athlete, metric, today)
    if first is None:
        return rows
    return {day: row for day, row in rows.items() if day >= first}


def summary_of(
    rows: dict[dt.date, RecoveryMetricRow], metric: RecoveryMetric, today: dt.date
) -> RecoverySummary:
    """The 7 days ending `today` (athlete's timezone) against the 28 days before them."""
    return recovery_summary(metric, [_value(row) for row in rows.values()], as_of=today)


class MetricView(NamedTuple):
    summary: RecoverySummary
    rows: dict[dt.date, RecoveryMetricRow]
    selection: SourceSelection | None


def summaries(db: Session, athlete: Athlete, today: dt.date) -> dict[RecoveryMetric, MetricView]:
    """Every metric's summary over the selected source's values up to `today`, with the rows
    it read and the engine's selection."""
    out: dict[RecoveryMetric, MetricView] = {}
    for metric in RECOVERY_METRICS:
        selection, rows = select_source(db, athlete, metric, today)
        out[metric] = MetricView(summary_of(rows, metric, today), rows, selection)
    return out


def get_recovery(db: Session, athlete: Athlete, now: dt.datetime) -> RecoveryResponse:
    today = today_in_timezone(athlete.timezone, now)
    first = today - dt.timedelta(days=SERIES_DAYS - 1)
    metrics: list[RecoveryMetricOut] = []
    for metric, view in summaries(db, athlete, today).items():
        selection = view.selection
        metrics.append(
            RecoveryMetricOut(
                metric=metric,
                summary=view.summary,
                series=[
                    RecoveryPoint(date=day, value=row.value, source_app=SourceApp(row.source_app))
                    for day, row in view.rows.items()
                    if day >= first
                ],
                source_app=SourceApp(selection.source_app) if selection is not None else None,
                selected_source=selection,
                selection_reason=selection.reason if selection is not None else None,
                other_sources=(
                    [SourceApp(app) for app in selection.other_sources]
                    if selection is not None
                    else []
                ),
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
