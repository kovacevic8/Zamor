"""Response analyses (Phase 6 AC6.5; docs/API.md "Insights"; docs/LOAD_MODEL.md section 11.3).

Runs every analysis of the engine's fixed `CATALOGUE` over the athlete's own history. This module
only builds the series the catalogue describes; the statistics, the minimum samples, the status,
the wording, `source` and `confidence` are all the engine's. Owner-only.

Series (decided here, documented in docs/API.md):
- History: the 52 complete weeks before the current week (Monday start). Weekly analyses use
  complete weeks only on both sides (the current week is incomplete); daily analyses use the
  days before today for load and the night ending today for the last sleep / resting HR value.
- x: session-RPE load totals of **logged** weeks / days only (at least one session), from the
  engine's `window_load` / `daily_totals`; `x_source` and `x_confidence` are the engine's
  window source and value-weighted confidence over the whole history.
- y: mean overall soreness / fatigue check-in of each week with at least one check-in
  (`reported`); sleep duration and resting heart rate per date from the imported recovery values
  of the **selected source** (`recovery.select_source` as of today: one source app per metric,
  never a mix; `wearable`, confidence = the lowest confidence among the values used).
"""

import datetime as dt
from collections import defaultdict

from sqlalchemy.orm import Session

from app.db.models import Athlete
from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import daily_totals, window_load
from app.load_engine.associations import CATALOGUE, AnalysisId, Association, association
from app.load_engine.recovery import RecoveryMetric
from app.schemas.common import Source
from app.schemas.load import SessionLoadInput
from app.schemas.recovery import AssociationsResponse
from app.services import load as load_service
from app.services import recovery as recovery_service
from app.services import wellness as wellness_service
from app.services.auth import today_in_timezone

HISTORY_WEEKS = 52
WEEK = dt.timedelta(days=7)


def history_window(today: dt.date) -> tuple[dt.date, dt.date]:
    """(first Monday, last complete day): 52 complete weeks before the current week."""
    this_monday = today - dt.timedelta(days=today.weekday())
    return this_monday - HISTORY_WEEKS * WEEK, today - dt.timedelta(days=1)


def _weekly_load(
    inputs: list[SessionLoadInput], first: dt.date, this_monday: dt.date
) -> dict[dt.date, float]:
    out: dict[dt.date, float] = {}
    week = first
    while week < this_monday:
        window = window_load(inputs, week, week + dt.timedelta(days=6))
        if window.sessions > 0:
            out[week] = window.total_session_rpe_load
        week += WEEK
    return out


def _daily_load(
    inputs: list[SessionLoadInput], first: dt.date, last: dt.date
) -> dict[dt.date, float]:
    out: dict[dt.date, float] = {}
    week = first
    while week <= last:
        for day in daily_totals(inputs, week):
            if day.logged and day.date <= last:
                out[day.date] = day.session_rpe_load
        week += WEEK
    return out


def _weekly_wellness_means(
    db: Session, athlete: Athlete, first: dt.date, last: dt.date
) -> tuple[dict[dt.date, float], dict[dt.date, float]]:
    soreness: dict[dt.date, list[int]] = defaultdict(list)
    fatigue: dict[dt.date, list[int]] = defaultdict(list)
    for row in wellness_service.fetch_checkins(db, athlete, first, last):
        week = row.date - dt.timedelta(days=row.date.weekday())
        soreness[week].append(row.soreness)
        fatigue[week].append(row.fatigue)

    def means(values: dict[dt.date, list[int]]) -> dict[dt.date, float]:
        return {week: sum(items) / len(items) for week, items in values.items() if items}

    return means(soreness), means(fatigue)


def _recovery_series(
    db: Session, athlete: Athlete, metric: RecoveryMetric, first: dt.date, last: dt.date
) -> tuple[dict[dt.date, float], float | None]:
    rows = recovery_service.daily_rows(db, athlete, metric, last, first)
    values = {day: row.value for day, row in rows.items()}
    confidence = min((row.confidence for row in rows.values()), default=None)
    return values, confidence


def associations(
    db: Session, athlete: Athlete, kb: KnowledgeBase, now: dt.datetime
) -> AssociationsResponse:
    today = today_in_timezone(athlete.timezone, now)
    first, last = history_window(today)
    this_monday = today - dt.timedelta(days=today.weekday())
    inputs = load_service.session_load_inputs(db, athlete, first, last, kb)
    whole = window_load(inputs, first, last)
    x_source = whole.source if whole.source is not None else Source.REPORTED
    x_confidence = whole.confidence

    weekly = _weekly_load(inputs, first, this_monday)
    daily = _daily_load(inputs, first, last)
    # Complete weeks only, on both sides of the weekly analyses.
    soreness, fatigue = _weekly_wellness_means(
        db, athlete, first, this_monday - dt.timedelta(days=1)
    )
    sleep, sleep_conf = _recovery_series(db, athlete, "sleep_min", first, today)
    resting, resting_conf = _recovery_series(db, athlete, "resting_hr", first, today)

    def run(
        analysis_id: AnalysisId,
        x: dict[dt.date, float],
        y: dict[dt.date, float],
        y_source: Source = Source.REPORTED,
        y_confidence: float | None = None,
    ) -> Association:
        return association(
            analysis_id,
            x,
            y,
            x_source=x_source,
            y_source=y_source,
            x_confidence=x_confidence,
            y_confidence=y_confidence,
        )

    results = {
        "weekly_load_vs_next_week_soreness": run(
            "weekly_load_vs_next_week_soreness", weekly, soreness
        ),
        "daily_load_vs_next_day_sleep": run(
            "daily_load_vs_next_day_sleep", daily, sleep, Source.WEARABLE, sleep_conf
        ),
        "daily_load_vs_next_day_resting_hr": run(
            "daily_load_vs_next_day_resting_hr", daily, resting, Source.WEARABLE, resting_conf
        ),
        "weekly_load_vs_weekly_fatigue": run("weekly_load_vs_weekly_fatigue", weekly, fatigue),
    }
    return AssociationsResponse(
        items=[results[analysis_id] for analysis_id in CATALOGUE],
        first_date=first,
        last_date=last,
        engine_version=ENGINE_VERSION,
    )
