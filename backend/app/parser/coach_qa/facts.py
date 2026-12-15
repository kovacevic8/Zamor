"""Fact id helpers and a fixture fact-pack builder (docs/COACH_QA.md "Fact ids").

The backend (T4) builds the real pack from engine outputs; it should use these id helpers so
the conventions enforced by `app.schemas.coach_qa.Fact` hold. `sample_fact_pack()` is a small,
realistic pack for tests and for the stub path.
"""

import datetime as dt
from collections.abc import Sequence

from app.schemas.coach_qa import Fact, FactPack
from app.schemas.common import Source

__all__ = [
    "analysis_fact_id",
    "build_fact_pack",
    "match_fact_id",
    "profile_fact_id",
    "recovery_fact_id",
    "sample_fact_pack",
    "session_fact_id",
    "week_fact_id",
]

SAMPLE_GENERATED_AT = dt.datetime(2026, 10, 11, 18, 0, tzinfo=dt.UTC)
SAMPLE_TODAY = dt.date(2026, 10, 11)


def week_fact_id(week_start: dt.date, facet: str) -> str:
    """`w{iso_year}-{iso_week:02}.{facet}`, e.g. `w2026-41.load` (facet: load, regions,
    sports, wellness, soreness, ...)."""
    iso = week_start.isocalendar()
    return f"w{iso.year}-{iso.week:02}.{facet}"


def session_fact_id(n: int) -> str:
    """`s{n}`: 1-based position of the session in the pack, oldest first."""
    return f"s{n}"


def match_fact_id(n: int) -> str:
    """`m{n}`: 1-based position of the match in the pack, oldest first."""
    return f"m{n}"


def recovery_fact_id(metric: str) -> str:
    """`r.{metric}`: resting_hr, hrv_sdnn, hrv_rmssd, sleep_duration.

    `hrv_sdnn` (SDNN, Apple Health) and `hrv_rmssd` (RMSSD, WHOOP / Garmin / Health Connect) are
    different statistics: each gets its own fact and the two are never mixed or compared.
    """
    return f"r.{metric}"


def analysis_fact_id(analysis: str) -> str:
    """`a.{analysis}`: the engine's analysis catalogue id."""
    return f"a.{analysis}"


def profile_fact_id(key: str) -> str:
    """`p.{key}`: primary_sport, handedness, ..."""
    return f"p.{key}"


def build_fact_pack(
    facts: Sequence[Fact],
    *,
    today: dt.date = SAMPLE_TODAY,
    generated_at: dt.datetime = SAMPLE_GENERATED_AT,
    engine_version: str = "0.3.2",
    kb_version: str = "0.4.0",
) -> FactPack:
    return FactPack(
        generated_at=generated_at,
        today=today,
        facts=list(facts),
        engine_version=engine_version,
        kb_version=kb_version,
    )


def sample_fact_pack() -> FactPack:
    """Two weeks of a tennis player's log: week summaries, sessions, a match, wellness,
    soreness, recovery, one analysis and the profile."""
    this_week = dt.date(2026, 10, 5)
    last_week = dt.date(2026, 9, 28)
    reported = Source.REPORTED
    facts = [
        Fact(
            id=week_fact_id(this_week, "load"),
            kind="week_summary",
            week_start=this_week,
            label="Weekly estimated load (session RPE x minutes)",
            values={
                "total_load_au": 1860,
                "sessions": 4,
                "days_logged": 4,
                "change_vs_previous_week_pct": 20.0,
                "change_vs_4_week_average_pct": -5.0,
            },
            source=reported,
            confidence=0.8,
        ),
        Fact(
            id=week_fact_id(last_week, "load"),
            kind="week_summary",
            week_start=last_week,
            label="Weekly estimated load (session RPE x minutes)",
            values={"total_load_au": 1550, "sessions": 3, "days_logged": 3},
            source=reported,
            confidence=0.8,
        ),
        Fact(
            id=week_fact_id(this_week, "regions"),
            kind="week_summary",
            week_start=this_week,
            label="Most loaded body regions this week (estimated exposure, AU)",
            values={"shoulder": 410.5, "forearm_wrist": 322.0, "calves": 280.0},
            source=Source.AI_ESTIMATED,
            confidence=0.6,
        ),
        Fact(
            id=session_fact_id(1),
            kind="session",
            date=dt.date(2026, 10, 6),
            label="Tennis session",
            values={
                "sport": "tennis",
                "duration_min": 90,
                "session_rpe": 7,
                "load_au": 630,
                "surface": "clay",
            },
            source=reported,
            confidence=0.85,
        ),
        Fact(
            id=session_fact_id(2),
            kind="session",
            date=dt.date(2026, 10, 8),
            label="Strength session",
            values={"sport": "strength", "duration_min": 45, "session_rpe": 6, "load_au": 270},
            source=reported,
            confidence=0.8,
        ),
        Fact(
            id=match_fact_id(1),
            kind="match",
            date=dt.date(2026, 10, 10),
            label="Tennis match",
            values={
                "result": "won",
                "score": "6-4 3-6 7-5",
                "surface": "hard",
                "duration_min": 135,
            },
            source=reported,
            confidence=0.9,
        ),
        Fact(
            id=week_fact_id(this_week, "wellness"),
            kind="wellness_week",
            week_start=this_week,
            label="Wellness check-ins (1-7 scales)",
            values={
                "days_logged": 5,
                "sleep_quality_mean": 5.2,
                "sleep_quality_vs_usual": "below your usual",
                "fatigue_mean": 4.1,
                "fatigue_vs_usual": "about your usual",
            },
            source=reported,
            confidence=None,
        ),
        Fact(
            id=week_fact_id(this_week, "soreness"),
            kind="soreness_week",
            week_start=this_week,
            label="Soreness ratings logged (0-10)",
            values={"entries": 2, "most_logged_region": "Shoulder", "highest_rating": 3},
            source=reported,
        ),
        Fact(
            id=recovery_fact_id("resting_hr"),
            kind="recovery",
            date=dt.date(2026, 10, 11),
            label=(
                "Resting heart rate (bpm), 7-day average vs the range most of your last 28 "
                "days fell in"
            ),
            values={
                "mean_7d_bpm": 52,
                "latest_bpm": 52,
                "median_28d_bpm": 54,
                "vs_usual": "within the range most of your last 28 days fell in",
            },
            source=Source.WEARABLE,
            confidence=0.7,
        ),
        Fact(
            id=analysis_fact_id("sleep_vs_next_day_rpe"),
            kind="analysis",
            label="Sleep quality and next-day session RPE",
            values={
                "direction": "lower sleep quality tended to come before higher session RPE",
                "n": 24,
                "rho": -0.42,
            },
            source=reported,
            confidence=0.5,
        ),
        Fact(
            id=profile_fact_id("primary_sport"),
            kind="profile",
            label="Primary sport",
            values={"sport": "tennis"},
            source=reported,
        ),
    ]
    return build_fact_pack(facts)
