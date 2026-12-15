"""The Ask Zamor fact pack (docs/COACH_QA.md "Contract", "Fact ids"; Phase 6 AC6.4).

Built from the database **through engine outputs only**: weekly summaries (`load_service.weekly`),
per-session load estimates, the weekly wellness means of the narrative (`reports.build_wellness`),
recovery summaries (`recovery_summary`) and the shown analyses (`association`). Values are
rounded as the app displays them (half up). Nothing in a fact is athlete free text: activities
appear by knowledge-base name only, never `name_raw`, notes, original log text, wellness or
soreness notes, tournament names or a match's opponent level. The athlete's name is never in
the pack (`athlete_first_name` stays null).

Contents (oldest first within each kind; ids from `app.parser.coach_qa.facts`):
- the last 12 weeks (the current week and the 11 before it) with at least one session:
  `w{year}-{week}.load` (`week_summary`: total, sessions, days logged and the two change
  descriptors; never monotony or strain) and `.regions` (top 3 estimated regions);
  weeks with check-ins: `.wellness` (`wellness_week`); weeks with soreness ratings:
  `.soreness` (`soreness_week`, soreness entries only, never pain entries);
- sessions of the last 28 days (at most `MAX_SESSIONS`, the most recent): `s{n}`;
- matches of the last 12 weeks (at most `MAX_MATCHES`): `m{n}`;
- recovery summaries with a latest value: `r.resting_hr`, `r.hrv_sdnn`, `r.hrv_rmssd`,
  `r.sleep_duration`, each over the engine-selected source's series only (one source app per
  metric, `recovery.summaries`);
- analyses whose status is `shown`: `a.{analysis_id}`;
- profile: `p.primary_sport`, `p.handedness` (when set).
"""

import datetime as dt
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Athlete, Match, SorenessEntry, TrainingSession
from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.associations import Association
from app.load_engine.recovery import (
    RANGE_LABEL,
    RecoveryMetric,
    RecoverySummary,
    presentation_value,
)
from app.parser.coach_qa.facts import (
    analysis_fact_id,
    match_fact_id,
    profile_fact_id,
    recovery_fact_id,
    session_fact_id,
    week_fact_id,
)
from app.schemas.coach_qa import MAX_STRING_VALUE_CHARS, Fact, FactPack, FactValue
from app.schemas.common import Source
from app.services import insights as insights_service
from app.services import load as load_service
from app.services import recovery as recovery_service
from app.services import reports as reports_service
from app.services.auth import today_in_timezone

WEEKS = 12
SESSION_DAYS = 28
MAX_SESSIONS = 60
MAX_MATCHES = 30
TOP_REGIONS = 3

WEEK_LOAD_LABEL = "Weekly estimated load (session RPE x minutes, AU)"
WEEK_REGIONS_LABEL = "Most loaded body regions this week (estimated exposure, AU)"
WELLNESS_LABEL = "Wellness check-ins this week (1-7 scales)"
SORENESS_LABEL = "Soreness ratings logged this week (0-10)"
MATCH_LABEL = "Tennis match (self rating on a 1-10 scale)"

RECOVERY_IDS: dict[RecoveryMetric, str] = {
    "resting_hr": "resting_hr",
    "hrv_sdnn": "hrv_sdnn",
    "hrv_rmssd": "hrv_rmssd",
    "sleep_min": "sleep_duration",
}
_RECOVERY_LABEL_TAIL = f"7-day average vs {RANGE_LABEL}"
RECOVERY_LABELS: dict[RecoveryMetric, str] = {
    "resting_hr": f"Resting heart rate (bpm), {_RECOVERY_LABEL_TAIL}",
    "hrv_sdnn": f"Heart rate variability, SDNN (ms), {_RECOVERY_LABEL_TAIL}",
    "hrv_rmssd": f"Heart rate variability, RMSSD (ms), {_RECOVERY_LABEL_TAIL}",
    "sleep_min": f"Sleep duration (minutes), {_RECOVERY_LABEL_TAIL}",
}
RECOVERY_UNIT_KEY: dict[RecoveryMetric, str] = {
    "resting_hr": "bpm",
    "hrv_sdnn": "ms",
    "hrv_rmssd": "ms",
    "sleep_min": "min",
}
DESCRIPTOR_WORDS: dict[str, str] = {
    "within_usual": f"within {RANGE_LABEL}",
    "above_usual": f"above {RANGE_LABEL}",
    "below_usual": f"below {RANGE_LABEL}",
    "not_enough_data": "not enough values yet for the range",
    "not_enough_nights": "not enough values this week for a 7-day average",
}
"""The engine's descriptor in the engine's own words (docs/LOAD_MODEL.md section 11.2). It
describes the 7-day average, never the latest value. The 10th-90th percentile band is "the
range most of your last 28 days fell in" (the engine's `RANGE_LABEL`), never "your usual range"
(docs/research/medical-biomechanics-review.md 3.8) and no longer "the middle half" (that named
the 25th-75th band)."""
LOWER_PRECISION_WORDS = "less precise; trend only"
"""The fact's `precision` value when the engine marks the metric `precision: lower` (SDNN)."""
ANALYSIS_LABELS: dict[str, str] = {
    "weekly_load_vs_next_week_soreness": (
        "Weekly estimated load and the following week's soreness ratings"
    ),
    "daily_load_vs_next_day_sleep": "Daily estimated load and the following night's sleep",
    "daily_load_vs_next_day_resting_hr": (
        "Daily estimated load and the next day's resting heart rate"
    ),
    "weekly_load_vs_weekly_fatigue": "Weekly estimated load and fatigue ratings in the same week",
}


def display(value: float, decimals: int = 0) -> int | float:
    """Half-up rounding as displayed: an int for whole numbers, else at most `decimals`."""
    quantum = Decimal(1).scaleb(-decimals)
    rounded = Decimal(repr(float(value))).quantize(quantum, rounding=ROUND_HALF_UP)
    return int(rounded) if decimals == 0 else float(rounded)


def _put(values: dict[str, FactValue], key: str, value: float | None, decimals: int = 0) -> None:
    if value is not None:
        values[key] = display(value, decimals)


def _confidence(value: float | None) -> float | None:
    return None if value is None else float(display(value, 2))


def _title(word: str) -> str:
    return word.replace("_", " ").capitalize()


def _joined_names(names: list[str]) -> str | None:
    """KB names joined with ", " within the fact string limit (the rest are dropped)."""
    out: list[str] = []
    for name in dict.fromkeys(names):
        candidate = ", ".join([*out, name])
        if len(candidate) > MAX_STRING_VALUE_CHARS:
            break
        out.append(name)
    return ", ".join(out) or None


# --- weeks ------------------------------------------------------------------------------------


def _week_facts(db: Session, athlete: Athlete, week: dt.date, kb: KnowledgeBase) -> list[Fact]:
    facts: list[Fact] = []
    summary = load_service.weekly(db, athlete, week, kb)
    if summary.sessions:
        values: dict[str, FactValue] = {
            "total_load_au": display(summary.total_session_rpe_load),
            "sessions": len(summary.sessions),
            "days_logged": summary.days_logged,
        }
        _put(values, "change_vs_previous_week_pct", summary.change_vs_previous_week_pct)
        _put(values, "change_vs_4_week_average_pct", summary.change_vs_4_week_average_pct)
        # Monotony and strain are deliberately not given to Ask Zamor (owner decision
        # 2026-12-04; docs/research/medical-biomechanics-review.md sections 2.1 and 7: weak
        # evidence). The engine still computes them for the API.
        source = summary.source if summary.source is not None else Source.REPORTED
        facts.append(
            Fact(
                id=week_fact_id(week, "load"),
                kind="week_summary",
                week_start=week,
                label=WEEK_LOAD_LABEL,
                values=values,
                source=source,
                confidence=_confidence(summary.confidence),
                ref=week.isoformat(),
            )
        )
        regions = [r for r in summary.regions if r.total > 0][:TOP_REGIONS]
        if regions:
            facts.append(
                Fact(
                    id=week_fact_id(week, "regions"),
                    kind="week_summary",
                    week_start=week,
                    label=WEEK_REGIONS_LABEL,
                    values={r.region_id: display(r.total) for r in regions},
                    source=source,
                    confidence=_confidence(summary.confidence),
                    ref=week.isoformat(),
                )
            )

    wellness = reports_service.build_wellness(db, athlete, week)
    if wellness is not None and wellness.means is not None:
        w_values: dict[str, FactValue] = {"days_logged": wellness.days_logged}
        for metric in ("sleep_quality", "fatigue", "stress", "soreness"):
            w_values[f"{metric}_mean"] = display(getattr(wellness.means, metric), 1)
            vs = getattr(wellness.vs_usual, metric) if wellness.vs_usual is not None else None
            if vs is not None:
                w_values[f"{metric}_vs_usual"] = vs
        facts.append(
            Fact(
                id=week_fact_id(week, "wellness"),
                kind="wellness_week",
                week_start=week,
                label=WELLNESS_LABEL,
                values=w_values,
                source=Source.REPORTED,
                ref=week.isoformat(),
            )
        )

    entries = list(
        db.scalars(
            select(SorenessEntry).where(
                SorenessEntry.athlete_id == athlete.id,
                SorenessEntry.kind == "soreness",
                SorenessEntry.date >= week,
                SorenessEntry.date <= week + dt.timedelta(days=6),
            )
        )
    )
    if entries:
        # An entry names a load region, a body area (migration 0028) or both; one that names
        # only an area is counted under that area ("area:<id>" never collides with a region id).
        counts = Counter(entry.region_id or f"area:{entry.area}" for entry in entries)
        top_region = min(counts, key=lambda region: (-counts[region], region))
        region = kb.body_regions.get(top_region) or kb.body_areas.get(
            top_region.removeprefix("area:")
        )
        s_values: dict[str, FactValue] = {
            "entries": len(entries),
            "highest_rating": max(entry.severity for entry in entries),
        }
        if region is not None:
            s_values["most_logged_region"] = region.name
        facts.append(
            Fact(
                id=week_fact_id(week, "soreness"),
                kind="soreness_week",
                week_start=week,
                label=SORENESS_LABEL,
                values=s_values,
                source=Source.REPORTED,
                ref=week.isoformat(),
            )
        )
    return facts


# --- sessions and matches ---------------------------------------------------------------------


def _session_facts(db: Session, athlete: Athlete, today: dt.date, kb: KnowledgeBase) -> list[Fact]:
    first = today - dt.timedelta(days=SESSION_DAYS - 1)
    sessions = list(
        db.scalars(
            select(TrainingSession)
            .where(
                TrainingSession.athlete_id == athlete.id,
                TrainingSession.session_date >= first,
                TrainingSession.session_date <= today,
            )
            .options(selectinload(TrainingSession.activities))
            .order_by(TrainingSession.session_date, TrainingSession.created_at, TrainingSession.id)
        )
    )[-MAX_SESSIONS:]
    loads = {
        item.session_id: item
        for item in load_service.session_load_inputs(db, athlete, first, today, kb)
    }
    facts: list[Fact] = []
    for n, session in enumerate(sessions, start=1):
        load = loads.get(session.id)
        activities = sorted(session.activities, key=lambda activity: activity.position)
        names = [
            kb.activities[a.canonical_id].name
            for a in activities
            if a.canonical_id is not None and a.canonical_id in kb.activities
        ]
        values: dict[str, FactValue] = {"sport": session.sport}
        _put(values, "duration_min", session.duration_min)
        _put(values, "session_rpe", session.session_rpe, 1)
        if load is not None:
            _put(values, "load_au", load.session_rpe_load)
        joined = _joined_names(names)
        if joined is not None:
            values["activities"] = joined
        unmapped = len(activities) - len(names)
        if unmapped:
            values["unrecognised_activities"] = unmapped
        if session.surface is not None:
            values["surface"] = session.surface
        facts.append(
            Fact(
                id=session_fact_id(n),
                kind="session",
                date=session.session_date,
                label=f"{_title(session.sport)} session",
                values=values,
                source=load.source if load is not None else Source(session.source),
                confidence=_confidence(load.confidence if load is not None else None),
                ref=str(session.id),
            )
        )
    return facts


def _match_facts(db: Session, athlete: Athlete, first: dt.date, today: dt.date) -> list[Fact]:
    rows = list(
        db.execute(
            select(Match, TrainingSession.session_date, TrainingSession.surface)
            .join(TrainingSession, TrainingSession.id == Match.session_id)
            .where(
                Match.athlete_id == athlete.id,
                TrainingSession.athlete_id == athlete.id,
                TrainingSession.session_date >= first,
                TrainingSession.session_date <= today,
            )
            .order_by(
                TrainingSession.session_date,
                TrainingSession.created_at,
                TrainingSession.id,
                Match.position,
            )
        )
    )[-MAX_MATCHES:]
    facts: list[Fact] = []
    for n, (match, day, session_surface) in enumerate(rows, start=1):
        values: dict[str, FactValue] = {"result": match.result}
        if match.score:
            values["score"] = match.score
        surface = match.surface or session_surface
        if surface:
            values["surface"] = surface
        if match.retired_by:
            values["retired_by"] = match.retired_by
        if match.self_rating is not None:
            values["self_rating"] = match.self_rating
        facts.append(
            Fact(
                id=match_fact_id(n),
                kind="match",
                date=day,
                label=MATCH_LABEL,
                values=values,
                source=Source.REPORTED,
                ref=str(match.session_id),
            )
        )
    return facts


# --- recovery, analyses, profile --------------------------------------------------------------


def _recovery_fact(metric: RecoveryMetric, summary: RecoverySummary) -> Fact | None:
    if summary.latest_value is None or summary.latest_date is None:
        return None
    unit = RECOVERY_UNIT_KEY[metric]
    values: dict[str, FactValue] = {}
    numbers = {
        f"mean_7d_{unit}": summary.week_mean,
        f"latest_{unit}": summary.latest_value,
        f"median_28d_{unit}": summary.baseline_median,
        f"usual_low_{unit}": summary.usual_low,
        f"usual_high_{unit}": summary.usual_high,
    }
    for key, number in numbers.items():
        if number is None:
            continue
        # Sleep to the nearest 15 minutes, as the screen shows it (LOAD_MODEL.md 11.2); whole
        # bpm / ms otherwise.
        values[key] = (
            presentation_value(metric, number) if metric == "sleep_min" else display(number)
        )
    values["vs_usual"] = DESCRIPTOR_WORDS[summary.descriptor]
    values["values_in_7_days"] = summary.week_n
    values["values_in_28_days"] = summary.n
    if summary.precision == "lower":
        values["precision"] = LOWER_PRECISION_WORDS
    return Fact(
        id=recovery_fact_id(RECOVERY_IDS[metric]),
        kind="recovery",
        date=summary.latest_date,
        label=RECOVERY_LABELS[metric],
        values=values,
        source=summary.source if summary.source is not None else Source.WEARABLE,
        confidence=_confidence(summary.confidence),
    )


def _analysis_fact(result: Association) -> Fact | None:
    if result.status != "shown" or result.strength is None:
        return None
    values: dict[str, FactValue] = {
        # No strength adjective (2026-12-04): the screen says only "tended to", so the model
        # gets the same two words, never "a stronger tendency".
        "pattern": "no clear pattern" if result.strength == "no_clear_pattern" else "a tendency",
        "n": result.n,
    }
    if result.direction is not None:
        values["direction"] = result.direction
    return Fact(
        id=analysis_fact_id(result.analysis_id),
        kind="analysis",
        label=ANALYSIS_LABELS[result.analysis_id],
        values=values,
        source=result.source,
        confidence=_confidence(result.confidence),
    )


def _profile_facts(athlete: Athlete) -> list[Fact]:
    facts = [
        Fact(
            id=profile_fact_id("primary_sport"),
            kind="profile",
            label="Primary sport",
            values={"sport": athlete.primary_sport},
            source=Source.REPORTED,
        )
    ]
    if athlete.handedness is not None:
        facts.append(
            Fact(
                id=profile_fact_id("handedness"),
                kind="profile",
                label="Playing hand",
                values={"handedness": athlete.handedness},
                source=Source.REPORTED,
            )
        )
    return facts


def build_pack(db: Session, athlete: Athlete, kb: KnowledgeBase, now: dt.datetime) -> FactPack:
    today = today_in_timezone(athlete.timezone, now)
    this_monday = today - dt.timedelta(days=today.weekday())
    weeks = [this_monday - dt.timedelta(weeks=offset) for offset in range(WEEKS - 1, -1, -1)]
    facts: list[Fact] = []
    for week in weeks:
        facts.extend(_week_facts(db, athlete, week, kb))
    facts.extend(_session_facts(db, athlete, today, kb))
    facts.extend(_match_facts(db, athlete, weeks[0], today))
    for metric, view in recovery_service.summaries(db, athlete, today).items():
        fact = _recovery_fact(metric, view.summary)
        if fact is not None:
            facts.append(fact)
    for result in insights_service.associations(db, athlete, kb, now).items:
        fact = _analysis_fact(result)
        if fact is not None:
            facts.append(fact)
    facts.extend(_profile_facts(athlete))
    return FactPack(
        athlete_first_name=None,
        generated_at=now,
        today=today,
        facts=facts,
        engine_version=ENGINE_VERSION,
        kb_version=kb.version,
    )
