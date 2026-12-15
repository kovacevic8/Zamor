"""Weekly aggregation (load_engine/aggregate.py). Expected values are hand-computed in comments.

Fixture week: Monday 2026-10-05 .. Sunday 2026-10-11. Session ids are fixed (`UUID(int=n)`) so
ordering assertions are deterministic.
"""

import datetime as dt
from collections import defaultdict
from collections.abc import Sequence
from typing import Any
from uuid import UUID

import pytest

from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import (
    SOURCE_CERTAINTY_ORDER,
    change_pct,
    daily_series,
    daily_totals,
    estimate_source,
    is_stale,
    session_estimate_confidence,
    weekly_summary,
)
from app.load_engine.regional import compute_regional_exposure
from app.load_engine.rolling import ewma
from app.schemas.common import Source, Sport
from app.schemas.load import (
    Contribution,
    RegionalLoadResult,
    RegionExposure,
    SessionLoadInput,
    UnmappedActivity,
    WeeklySummary,
)
from app.schemas.parsed_session import ParsedSession
from tests.conftest import make_activity, make_session

MONDAY = dt.date(2026, 10, 5)
SUNDAY = MONDAY + dt.timedelta(days=6)
D = dt.timedelta


def _input(
    kb: KnowledgeBase,
    n: int,
    day: dt.date,
    load: float | None,
    activities: list[dict[str, Any]] | None = None,
    *,
    sport: str = "tennis",
    source: Source = Source.REPORTED,
    stale: bool = False,
) -> SessionLoadInput:
    """A `SessionLoadInput` built the way the API will: regional via the engine, load given."""
    parsed = ParsedSession.model_validate(make_session(activities, sport=sport))
    regional = compute_regional_exposure(parsed, kb)
    return SessionLoadInput(
        session_id=UUID(int=n),
        session_date=day,
        sport=Sport(sport),
        session_rpe_load=load,
        regional=regional,
        confidence=session_estimate_confidence(regional),
        source=source,
        stale=stale,
    )


def _summary(
    kb: KnowledgeBase,
    week: list[SessionLoadInput],
    history: list[SessionLoadInput] | None = None,
    start: dt.date = MONDAY,
) -> WeeklySummary:
    return weekly_summary(
        week,
        start,
        history=history or [],
        kb=kb,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
    )


def _region(summary: WeeklySummary, region_id: str) -> Any:
    matches = [r for r in summary.regions if r.region_id == region_id]
    assert len(matches) == 1, f"expected one summary for {region_id}"
    return matches[0]


def _raw_input(
    n: int,
    day: dt.date,
    regions: dict[str, float],
    *,
    load: float | None = 100.0,
) -> SessionLoadInput:
    """A `SessionLoadInput` with hand-set region exposures, for clean comparison arithmetic.

    One `muscular` exposure per region at confidence 0.5, each with a single contribution from
    the pseudo-activity `hand_drill` (unknown to the KB, so it keeps its id as its name).
    """
    exposures = [
        RegionExposure(
            region_id=region,
            load_type="muscular",
            value=value,
            confidence=0.5,
            contributions=[Contribution(activity_index=0, canonical_id="hand_drill", value=value)],
        )
        for region, value in regions.items()
    ]
    regional = RegionalLoadResult(
        kb_version="0.1.0", exposures=exposures, region_totals=dict(regions), unmapped=[]
    )
    return SessionLoadInput(
        session_id=UUID(int=n),
        session_date=day,
        sport=Sport.TENNIS,
        session_rpe_load=load,
        regional=regional,
        confidence=session_estimate_confidence(regional),
        source=Source.REPORTED,
        stale=False,
    )


def _region_totals_by_hand(
    history: Sequence[SessionLoadInput], week_start: dt.date
) -> dict[str, float] | None:
    """Per-region exposure totals of `week_start..week_start+6` from `history`, summed by hand;
    None when no session is dated in that week (an unlogged week, LOAD_MODEL.md 6.7/6.9)."""
    in_week = [s for s in history if week_start <= s.session_date <= week_start + D(days=6)]
    if not in_week:
        return None
    totals: dict[str, float] = defaultdict(float)
    for session in in_week:
        for exposure in session.regional.exposures:
            totals[exposure.region_id] += exposure.value
    return totals


def _assert_region_baselines(summary: WeeklySummary, history: Sequence[SessionLoadInput]) -> None:
    """The per-region deltas (LOAD_MODEL.md 6.9) recomputed by hand from `history`: a defined
    `change_vs_previous_week_pct` needs a previous-week region total > 0 and equals the 6.7
    formula over it; the 4-week average is over the logged baseline weeks only, a logged week
    without the region counting 0."""
    previous = _region_totals_by_hand(history, summary.start - D(days=7))
    baseline = [
        totals
        for k in range(1, 5)
        if (totals := _region_totals_by_hand(history, summary.start - D(days=7 * k))) is not None
    ]
    for region in summary.regions:
        previous_total = None if previous is None else previous.get(region.region_id, 0.0)
        if region.change_vs_previous_week_pct is None:
            assert previous_total is None or previous_total == 0, region.region_id
        else:
            assert previous_total is not None and previous_total > 0, region.region_id
            assert region.change_vs_previous_week_pct == pytest.approx(
                (region.total - previous_total) / previous_total * 100
            ), region.region_id
        if not baseline:
            assert region.change_vs_4_week_average_pct is None, region.region_id
            continue
        mean = sum(totals.get(region.region_id, 0.0) for totals in baseline) / len(baseline)
        if region.change_vs_4_week_average_pct is None:
            assert mean == 0, region.region_id
        else:
            assert mean > 0, region.region_id
            assert region.change_vs_4_week_average_pct == pytest.approx(
                (region.total - mean) / mean * 100
            ), region.region_id


def _assert_invariants(
    summary: WeeklySummary, history: Sequence[SessionLoadInput] | None = None
) -> None:
    """Properties every summary must satisfy regardless of its inputs.

    Pass the `history` the summary was built from to also recompute the per-region baselines
    by hand (`_assert_region_baselines`)."""
    assert len(summary.days) == 7
    assert [d.date for d in summary.days] == [summary.start + D(days=i) for i in range(7)]
    assert summary.end == summary.start + D(days=6)
    assert summary.total_session_rpe_load == pytest.approx(
        sum(d.session_rpe_load for d in summary.days)
    )
    assert summary.days_logged == sum(1 for d in summary.days if d.logged)
    assert summary.completeness == pytest.approx(summary.days_logged / 7)
    assert all(d.session_rpe_load >= 0 for d in summary.days)
    assert all(d.logged == (d.sessions > 0) for d in summary.days)
    if summary.sport_mix:
        assert sum(s.pct for s in summary.sport_mix) == pytest.approx(100.0, abs=0.1)
        assert sum(s.session_rpe_load for s in summary.sport_mix) == pytest.approx(
            summary.total_session_rpe_load
        )
    previous_by_hand = (
        None if history is None else _region_totals_by_hand(history, summary.start - D(days=7))
    )
    for region in summary.regions:
        if region.total == 0:
            # a region that dropped to zero (engine 0.3.0, LOAD_MODEL.md 6.9): empty views,
            # -100 % deltas, listed only because the previous week loaded it
            assert region.by_load_type == {} and region.top_contributors == []
            assert region.sessions == 0 and region.confidence is None
            assert region.side_split is None
            assert [d.total for d in region.by_day] == [0.0] * 7
            assert region.change_vs_previous_week_pct == -100.0
            assert region.change_vs_4_week_average_pct == -100.0
            if previous_by_hand is not None:
                assert previous_by_hand.get(region.region_id, 0.0) > 0
            continue
        assert region.total > 0
        assert region.sessions >= 1
        if region.side_split is not None:
            split = region.side_split
            assert split.dominant + split.non_dominant + split.unsplit == pytest.approx(
                region.total
            )
            assert region.region_id in {"shoulder", "elbow", "forearm_wrist"}
        assert sum(region.by_load_type.values()) == pytest.approx(region.total)
        assert sum(c.value for c in region.top_contributors) == pytest.approx(region.total)
        # by_day (LOAD_MODEL.md 6.12): aligned with `days`, non-negative, sums to the total
        assert [d.date for d in region.by_day] == [d.date for d in summary.days]
        assert all(d.total >= 0 for d in region.by_day)
        assert sum(d.total for d in region.by_day) == pytest.approx(region.total, abs=1e-6)
        for day, region_day in zip(summary.days, region.by_day, strict=True):
            assert day.sessions > 0 or region_day.total == 0
        assert sum(c.pct for c in region.top_contributors) == pytest.approx(100.0, abs=0.1)
        assert all(c.value >= 0 and c.sessions >= 1 for c in region.top_contributors)
        values = [(-c.value, c.canonical_id) for c in region.top_contributors]
        assert values == sorted(values)
        # per-region comparisons (LOAD_MODEL.md 6.9): a defined delta needs a positive baseline,
        # and with total > 0 and previous > 0 the change is always above -100 %
        for delta in (region.change_vs_previous_week_pct, region.change_vs_4_week_average_pct):
            assert delta is None or (isinstance(delta, float) and delta > -100.0)
    keys = [(-r.total, r.region_id) for r in summary.regions]
    assert keys == sorted(keys)
    if history is not None:
        _assert_region_baselines(summary, history)
    # session references (LOAD_MODEL.md 6.11): one per session, ordered, counts agree
    assert len(summary.sessions) == sum(d.sessions for d in summary.days)
    order = [(r.session_date, r.session_id) for r in summary.sessions]
    assert order == sorted(order)
    assert len(set(order)) == len(order)
    # source (LOAD_MODEL.md 6.3): every reference carries one; the week's is the least certain
    assert all(isinstance(r.source, Source) for r in summary.sessions)
    if summary.sessions:
        assert summary.source is max(
            (r.source for r in summary.sessions), key=SOURCE_CERTAINTY_ORDER.index
        )
    else:
        assert summary.source is None
    for day in summary.days:
        assert sum(1 for r in summary.sessions if r.session_date == day.date) == day.sessions
    assert sum(r.session_rpe_load or 0.0 for r in summary.sessions) == pytest.approx(
        summary.total_session_rpe_load
    )
    assert sum(r.unmapped for r in summary.sessions) == len(summary.unmapped)
    assert sum(1 for r in summary.sessions if r.stale) == summary.stale_estimates
    assert {u.session_id for u in summary.unmapped} <= {r.session_id for r in summary.sessions}
    assert all(r.unmapped >= 0 for r in summary.sessions)
    assert summary.unit == "AU"
    assert summary.label == "Estimated"
    # serve totals (engine 0.3.0, LOAD_MODEL.md 9.2): a count aligned with `days`
    serves = summary.serves
    assert [d.date for d in serves.by_day] == [d.date for d in summary.days]
    assert sum(d.total for d in serves.by_day) == serves.total
    assert serves.unit == "serves"
    if serves.total == 0:
        assert serves.confidence is None and serves.source is None and serves.sessions == 0


# --- the hand-computed week ------------------------------------------------------------------


def test_week_with_monday_and_thursday_sessions_hand_computed(kb: KnowledgeBase) -> None:
    week = [
        _input(kb, 1, MONDAY, 960.0),  # 120 min x RPE 8
        _input(kb, 2, MONDAY + D(days=3), 300.0),  # 60 min x RPE 5
    ]
    s = _summary(kb, week)
    _assert_invariants(s)

    assert s.start == MONDAY and s.end == SUNDAY
    assert [d.session_rpe_load for d in s.days] == [960, 0, 0, 300, 0, 0, 0]
    assert [d.sessions for d in s.days] == [1, 0, 0, 1, 0, 0, 0]
    assert [d.logged for d in s.days] == [True, False, False, True, False, False, False]
    assert s.total_session_rpe_load == 1260
    assert s.days_logged == 2
    assert s.completeness == pytest.approx(2 / 7)

    # loads [960, 0, 0, 300, 0, 0, 0]: mean = 1260 / 7 = 180
    # population variance = ((960-180)^2 + 5 x 180^2 + (300-180)^2) / 7
    #                     = (608400 + 162000 + 14400) / 7 = 784800 / 7 = 112114.2857
    # sd = sqrt(112114.2857) = 334.83471 -> monotony = 180 / 334.83471 = 0.5375787
    assert s.monotony == pytest.approx(0.5375787, rel=1e-6)
    # strain = 1260 x 0.5375787 = 677.3491
    assert s.strain == pytest.approx(677.3491, rel=1e-6)

    # EWMA over the week alone (no history). Engine 0.8.0: only the two logged days are fed;
    # the five not-logged days are skipped, not read as 0 (LOAD_MODEL.md section 6.6).
    # lambda_7 = 2/8 = 0.25: 960 -> 0.25x300 + 0.75x960 = 795
    # lambda_28 = 2/29: 300 x 2/29 + 960 x 27/29 = 26520/29 = 914.4828
    # (until 0.8.0, zeros for the empty days: 960 -> 720 -> 540 -> 480 -> 360 -> 270 -> 202.5)
    assert s.ewma_7 == pytest.approx(795.0)
    assert s.ewma_28 == pytest.approx(26520 / 29)
    assert s.ewma_28 == pytest.approx(ewma([960, 300], 28)[-1])
    assert s.ewma_days_fed == 2

    # no history: no previous week, no 4-week baseline
    assert s.change_vs_previous_week_pct is None
    assert s.change_vs_4_week_average_pct is None

    assert len(s.sport_mix) == 1
    assert s.sport_mix[0].sport is Sport.TENNIS
    assert s.sport_mix[0].session_rpe_load == 1260
    assert s.sport_mix[0].pct == 100.0

    assert s.stale_estimates == 0
    assert s.unmapped == []
    assert s.kb_version == kb.version
    assert s.engine_version == "0.8.0"

    # one reference per session, in date order; confidence = 0.8 x 0.75 = 0.6 for the default drill
    assert [
        (r.session_id, r.session_date, r.sport, r.session_rpe_load, r.stale, r.unmapped)
        for r in s.sessions
    ] == [
        (UUID(int=1), MONDAY, Sport.TENNIS, 960.0, False, 0),
        (UUID(int=2), MONDAY + D(days=3), Sport.TENNIS, 300.0, False, 0),
    ]
    assert [r.confidence for r in s.sessions] == pytest.approx([0.6, 0.6])
    # reported inputs: every reference and the week itself are `reported`
    assert [r.source for r in s.sessions] == [Source.REPORTED, Source.REPORTED]
    assert s.source is Source.REPORTED


def test_single_session_week_monotony_is_one_over_sqrt_six(kb: KnowledgeBase) -> None:
    """Missing days count as 0 AU: one loaded day among seven gives monotony 1/sqrt(6)."""
    s = _summary(kb, [_input(kb, 1, MONDAY, 960.0)])
    # loads [960,0,0,0,0,0,0]: mean = 960/7; var = ((960 - 960/7)^2 + 6 (960/7)^2) / 7
    # = (960/7)^2 x (36 + 6) / 7 = (960/7)^2 x 6 -> sd = (960/7) sqrt(6) -> monotony = 1/sqrt(6)
    assert s.monotony == pytest.approx(1 / 6**0.5)
    # strain = 960 / sqrt(6) = 391.918
    assert s.strain == pytest.approx(960 / 6**0.5)
    assert s.days_logged == 1
    assert s.completeness == pytest.approx(1 / 7)


def test_all_equal_week_has_undefined_monotony(kb: KnowledgeBase) -> None:
    week = [_input(kb, n, MONDAY + D(days=n), 100.0) for n in range(7)]
    s = _summary(kb, week)
    _assert_invariants(s)
    assert s.days_logged == 7
    assert s.completeness == 1.0
    assert s.total_session_rpe_load == 700
    assert s.monotony is None  # SD = 0
    assert s.strain is None


def test_empty_week(kb: KnowledgeBase) -> None:
    s = _summary(kb, [])
    _assert_invariants(s)
    assert [d.session_rpe_load for d in s.days] == [0.0] * 7
    assert all(not d.logged and d.sessions == 0 for d in s.days)
    assert s.total_session_rpe_load == 0
    assert s.days_logged == 0
    assert s.completeness == 0
    assert s.monotony is None
    assert s.strain is None
    assert s.ewma_7 is None
    assert s.ewma_28 is None
    assert s.change_vs_previous_week_pct is None
    assert s.change_vs_4_week_average_pct is None
    assert s.sport_mix == []
    assert s.regions == []
    assert s.sessions == []
    assert s.unmapped == []
    assert s.stale_estimates == 0
    assert s.confidence is None
    assert s.source is None
    assert s.kb_version == kb.version
    assert s.engine_version == ENGINE_VERSION


def test_sessions_without_a_session_rpe_load_are_logged_but_count_zero(kb: KnowledgeBase) -> None:
    s = _summary(kb, [_input(kb, 1, MONDAY, None), _input(kb, 2, MONDAY + D(days=1), 400.0)])
    _assert_invariants(s)
    assert s.days[0].session_rpe_load == 0 and s.days[0].logged and s.days[0].sessions == 1
    assert s.days_logged == 2
    assert s.total_session_rpe_load == 400
    # regional exposure is still aggregated for the RPE-less session
    assert _region(s, "quadriceps").sessions == 2


# --- regions and contributors ----------------------------------------------------------------


def test_same_drill_in_two_sessions_is_one_contributor_with_two_sessions(
    kb: KnowledgeBase,
) -> None:
    week = [_input(kb, 1, MONDAY, 100.0), _input(kb, 2, MONDAY + D(days=2), 100.0)]
    s = _summary(kb, week)
    _assert_invariants(s)
    quad = _region(s, "quadriceps")
    # per session: 5 min x 1.3 x 1.3 = 8.45 scaled; quadriceps muscular 0.8 + deceleration 1.0
    # = 8.45 x 1.8 = 15.21; two sessions -> 30.42
    assert quad.total == pytest.approx(30.42)
    assert quad.name == "Quadriceps"
    assert quad.sessions == 2
    assert quad.by_load_type == pytest.approx({"muscular": 13.52, "deceleration": 16.9})
    assert len(quad.top_contributors) == 1
    c = quad.top_contributors[0]
    assert c.canonical_id == "tennis_side_to_side_drill"
    assert c.name == "Side-to-side groundstroke drill"
    assert c.value == pytest.approx(30.42)
    assert c.pct == pytest.approx(100.0)
    assert c.sessions == 2
    # confidence: every exposure has 0.8 x 0.75 = 0.6, so the weighted mean is 0.6
    assert quad.confidence == pytest.approx(0.6)
    assert s.confidence == pytest.approx(0.6)


def test_two_drills_in_one_region_split_percentages(kb: KnowledgeBase) -> None:
    week = [
        _input(
            kb,
            1,
            MONDAY,
            500.0,
            [
                make_activity(),
                make_activity(name_raw="footwork", canonical_id="tennis_footwork_drill"),
            ],
        )
    ]
    s = _summary(kb, week)
    _assert_invariants(s)
    quad = _region(s, "quadriceps")
    # side-to-side: 5 x 1.3 x 1.3 = 8.45 scaled; quadriceps muscular 0.8 (6.76) + decel 1.0 (8.45)
    #   = 15.21
    # footwork:     5 x 1.3 x 1.2 = 7.80 scaled; quadriceps muscular 0.6 (4.68) + decel 0.8 (6.24)
    #   = 10.92
    # total 26.13; side 15.21/26.13 = 58.2090 %; footwork 10.92/26.13 = 41.7910 %
    assert quad.total == pytest.approx(26.13)
    assert quad.by_load_type == pytest.approx({"muscular": 11.44, "deceleration": 14.69})
    assert [c.canonical_id for c in quad.top_contributors] == [
        "tennis_side_to_side_drill",
        "tennis_footwork_drill",
    ]
    side, foot = quad.top_contributors
    assert side.value == pytest.approx(15.21)
    assert side.pct == pytest.approx(58.2090, rel=1e-5)
    assert foot.value == pytest.approx(10.92)
    assert foot.pct == pytest.approx(41.7910, rel=1e-5)
    assert side.sessions == 1 and foot.sessions == 1
    assert quad.sessions == 1
    assert side.pct + foot.pct == pytest.approx(100.0, abs=0.1)
    # calves: side 8.45 x (0.6 + 0.6) = 10.14; footwork 7.8 x (0.8 + 0.8) = 12.48 -> footwork first
    calves = _region(s, "calves")
    assert calves.total == pytest.approx(22.62)
    assert [c.canonical_id for c in calves.top_contributors] == [
        "tennis_footwork_drill",
        "tennis_side_to_side_drill",
    ]


def test_regions_sorted_by_total_desc_then_region_id(kb: KnowledgeBase) -> None:
    s = _summary(kb, [_input(kb, 1, MONDAY, 100.0)])
    # side-to-side alone, scaled 8.45: quadriceps 1.8 -> 15.21; hip_glutes, hip_adductors and
    # whole_body all 1.6 -> 13.52 (tie broken by id); knee 1.4 -> 11.83
    assert [r.region_id for r in s.regions[:5]] == [
        "quadriceps",
        "hip_adductors",
        "hip_glutes",
        "whole_body",
        "knee",
    ]
    assert [r.total for r in s.regions[:5]] == pytest.approx([15.21, 13.52, 13.52, 13.52, 11.83])
    assert s.regions[3].name == "Whole body (systemic)"
    # 12 regions until KB 0.4.0; KB 0.5.0 adds upper_arm, hand, shin and foot to the drill
    assert len(s.regions) == 16


def test_contributor_ties_break_on_canonical_id_and_unknown_ids_keep_their_id_as_name(
    kb: KnowledgeBase,
) -> None:
    """Hand-built regional result: two contributors with equal values in one region."""
    regional = RegionalLoadResult(
        kb_version="0.0.9",
        exposures=[
            RegionExposure(
                region_id="quadriceps",
                load_type="muscular",
                value=10.0,
                confidence=0.5,
                contributions=[
                    Contribution(activity_index=0, canonical_id="zz_old_drill", value=5.0),
                    Contribution(activity_index=1, canonical_id="aa_old_drill", value=5.0),
                ],
            )
        ],
        region_totals={"quadriceps": 10.0},
        unmapped=[],
    )
    s = _summary(
        kb,
        [
            SessionLoadInput(
                session_id=UUID(int=1),
                session_date=MONDAY,
                sport=Sport.TENNIS,
                session_rpe_load=10.0,
                regional=regional,
                confidence=0.5,
                source=Source.REPORTED,
                stale=True,
            )
        ],
    )
    _assert_invariants(s)
    quad = _region(s, "quadriceps")
    assert [c.canonical_id for c in quad.top_contributors] == ["aa_old_drill", "zz_old_drill"]
    assert [c.name for c in quad.top_contributors] == ["aa_old_drill", "zz_old_drill"]
    assert [c.pct for c in quad.top_contributors] == pytest.approx([50.0, 50.0])
    assert s.stale_estimates == 1


def test_region_confidence_is_value_weighted_over_the_week(kb: KnowledgeBase) -> None:
    week = [
        _input(kb, 1, MONDAY, 100.0, [make_activity(confidence=0.8)]),
        _input(kb, 2, MONDAY + D(days=1), 100.0, [make_activity(duration_min=10, confidence=0.4)]),
    ]
    quad = _region(_summary(kb, week), "quadriceps")
    # session 1: quadriceps 15.21 at confidence 0.8 x 0.75 = 0.6
    # session 2: 10 min -> 30.42 at confidence 0.4 x 0.75 = 0.3
    # weighted = (15.21 x 0.6 + 30.42 x 0.3) / 45.63 = (9.126 + 9.126) / 45.63 = 0.4
    assert quad.total == pytest.approx(45.63)
    assert quad.confidence == pytest.approx(0.4)


# --- comparisons -----------------------------------------------------------------------------


def test_change_vs_previous_week_plus_fifty_percent(kb: KnowledgeBase) -> None:
    week = [_input(kb, 1, MONDAY, 960.0), _input(kb, 2, MONDAY + D(days=3), 300.0)]
    history = [_input(kb, 3, MONDAY - D(days=7), 840.0)]
    s = _summary(kb, week, history)
    # (1260 - 840) / 840 x 100 = 50
    assert s.change_vs_previous_week_pct == pytest.approx(50.0)
    # only one earlier week is logged, so the 4-week average is that week: also +50 %
    assert s.change_vs_4_week_average_pct == pytest.approx(50.0)


def test_change_vs_previous_week_minus_twenty_five_percent(kb: KnowledgeBase) -> None:
    week = [_input(kb, 1, MONDAY, 1260.0)]
    history = [
        _input(kb, 2, MONDAY - D(days=1), 1000.0),  # Sunday of the previous week
        _input(kb, 3, MONDAY - D(days=7), 680.0),  # Monday of the previous week
    ]
    s = _summary(kb, week, history)
    # previous week total = 1680; (1260 - 1680) / 1680 x 100 = -25
    assert s.change_vs_previous_week_pct == pytest.approx(-25.0)


def test_change_vs_previous_week_is_none_without_a_logged_previous_week(kb: KnowledgeBase) -> None:
    week = [_input(kb, 1, MONDAY, 1260.0)]
    # a session two weeks back is not "the previous week"
    s = _summary(kb, week, [_input(kb, 2, MONDAY - D(days=8), 500.0)])
    assert s.change_vs_previous_week_pct is None
    assert s.change_vs_4_week_average_pct == pytest.approx((1260 - 500) / 500 * 100)
    # a previous-week session without a session-RPE load gives a 0 baseline: still undefined
    s = _summary(kb, week, [_input(kb, 2, MONDAY - D(days=2), None)])
    assert s.change_vs_previous_week_pct is None
    assert s.change_vs_4_week_average_pct is None


def test_change_vs_4_week_average_excludes_unlogged_weeks(kb: KnowledgeBase) -> None:
    week = [_input(kb, 1, MONDAY, 960.0), _input(kb, 2, MONDAY + D(days=3), 300.0)]
    history = [
        _input(kb, 3, MONDAY - D(days=7), 840.0),  # week -1 (Mon)
        # week -2: nothing logged -> excluded from the mean
        _input(kb, 4, MONDAY - D(days=21), 700.0),  # week -3 (Mon)
        _input(kb, 5, MONDAY - D(days=15), 500.0),  # week -3 (Sun)
        _input(kb, 6, MONDAY - D(days=22), 1440.0),  # week -4 (Sun)
        _input(kb, 7, MONDAY - D(days=29), 9999.0),  # week -5: outside the 4-week baseline
    ]
    s = _summary(kb, week, history)
    # logged weeks: 840, 1200 (700 + 500), 1440 -> mean = 3480 / 3 = 1160
    # (1260 - 1160) / 1160 x 100 = 8.6207
    assert s.change_vs_4_week_average_pct == pytest.approx(8.6207, rel=1e-5)
    assert s.change_vs_previous_week_pct == pytest.approx(50.0)


def test_change_pct_edge_cases() -> None:
    assert change_pct(100.0, None) is None
    assert change_pct(100.0, 0.0) is None
    assert change_pct(150.0, 100.0) == pytest.approx(50.0)
    assert change_pct(75.0, 100.0) == pytest.approx(-25.0)
    assert change_pct(0.0, 100.0) == pytest.approx(-100.0)
    assert change_pct(100.0, 100.0) == 0.0


# --- per-region comparisons (engine 0.2.4, LOAD_MODEL.md 6.9) ----------------------------------


def test_engine_version_is_0_5_1_and_older_rows_are_stale() -> None:
    """The per-region deltas were an output-shape change (0.2.4); the surface modifier of 0.3.0
    is a formula change; 0.3.1 adds `surface_adjusted` (output shape); 0.3.2 changes the
    week-level 4-week baseline rule and adds per-load-type deltas and the session-RPE
    confidence; 0.4.0 adds the Phase 6 outputs (section 11); 0.5.0 adds `hrv_rmssd`, WHOOP and
    Garmin workout types and recovery source selection; 0.5.1 extends the side split to
    upper_arm and hand (with KB 0.5.0); 0.6.0 adds the per-structure estimates (section 13,
    with KB 0.6.0); 0.7.0 adds the AI-estimate fields (output shape, no formula changed);
    0.8.0 measures strength entries in sets (with KB 0.7.0), skips not-logged days in the
    rolling averages and adds the muscle view, session types, strength dose and site counts.
    Every older row is stale."""
    assert ENGINE_VERSION == "0.8.0"
    assert is_stale("0.1.0", "0.7.0", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.6.0", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.5.1", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.5.0", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.4.0", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.3.2", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.3.1", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.3.0", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.2.3", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.2.4", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", ENGINE_VERSION, "0.1.0", ENGINE_VERSION) is False


def test_region_change_vs_previous_week_plus_twenty_five_percent(kb: KnowledgeBase) -> None:
    week = [_raw_input(1, MONDAY, {"quadriceps": 100.0})]
    history = [_raw_input(2, MONDAY - D(days=7), {"quadriceps": 80.0})]
    s = _summary(kb, week, history)
    _assert_invariants(s, history)
    quad = _region(s, "quadriceps")
    # (100 - 80) / 80 x 100 = 25
    assert quad.change_vs_previous_week_pct == pytest.approx(25.0)
    # only one earlier week is logged, so the 4-week average is that week's 80: also +25 %
    assert quad.change_vs_4_week_average_pct == pytest.approx(25.0)
    # the week-level descriptors are their own thing: both sessions carry 100 AU -> 0 %
    assert s.change_vs_previous_week_pct == 0.0
    assert s.change_vs_4_week_average_pct == 0.0


def test_region_change_from_kb_exposures_differs_from_the_week_level_change(
    kb: KnowledgeBase,
) -> None:
    week = [_input(kb, 1, MONDAY, 100.0)]
    history = [_input(kb, 2, MONDAY - D(days=7), 150.0), _input(kb, 3, MONDAY - D(days=5), 150.0)]
    s = _summary(kb, week, history)
    _assert_invariants(s, history)
    # quadriceps: 15.21 this week vs 2 x 15.21 = 30.42 last week -> (15.21 - 30.42) / 30.42 = -50 %
    quad = _region(s, "quadriceps")
    assert quad.total == pytest.approx(15.21)
    assert quad.change_vs_previous_week_pct == pytest.approx(-50.0)
    assert quad.change_vs_4_week_average_pct == pytest.approx(-50.0)
    # the same drill halved everywhere, so every region reads -50 % ...
    assert all(r.change_vs_previous_week_pct == pytest.approx(-50.0) for r in s.regions)
    # ... while the session-RPE load went 300 -> 100: (100 - 300) / 300 = -66.67 %
    assert s.change_vs_previous_week_pct == pytest.approx(-200 / 3)


def test_region_change_is_none_when_the_previous_week_region_total_is_zero(
    kb: KnowledgeBase,
) -> None:
    week = [_raw_input(1, MONDAY, {"quadriceps": 100.0, "calves": 60.0})]
    # an explicit 0-AU exposure last week (the schema allows value 0): no baseline
    history = [_raw_input(2, MONDAY - D(days=7), {"quadriceps": 0.0, "calves": 50.0})]
    s = _summary(kb, week, history)
    _assert_invariants(s, history)
    assert _region(s, "quadriceps").change_vs_previous_week_pct is None
    assert _region(s, "quadriceps").change_vs_4_week_average_pct is None  # mean of [0] = 0
    # calves: (60 - 50) / 50 x 100 = 20
    assert _region(s, "calves").change_vs_previous_week_pct == pytest.approx(20.0)
    assert _region(s, "calves").change_vs_4_week_average_pct == pytest.approx(20.0)


def test_region_absent_last_week_but_present_this_week_has_no_previous_baseline(
    kb: KnowledgeBase,
) -> None:
    week = [_raw_input(1, MONDAY, {"quadriceps": 100.0, "calves": 60.0})]
    history = [_raw_input(2, MONDAY - D(days=1), {"calves": 50.0})]  # Sunday of the previous week
    s = _summary(kb, week, history)
    _assert_invariants(s, history)
    quad = _region(s, "quadriceps")
    # the previous week is logged but has no quadriceps exposure: previous total 0 -> None
    assert quad.change_vs_previous_week_pct is None
    assert quad.change_vs_4_week_average_pct is None
    assert _region(s, "calves").change_vs_previous_week_pct == pytest.approx(20.0)
    # the week-level descriptors do have a baseline (100 vs 100)
    assert s.change_vs_previous_week_pct == 0.0


def test_region_change_is_none_without_a_logged_previous_week(kb: KnowledgeBase) -> None:
    week = [_raw_input(1, MONDAY, {"quadriceps": 100.0})]
    # a session eight days back is in week -2, not "the previous week"
    history = [_raw_input(2, MONDAY - D(days=8), {"quadriceps": 50.0})]
    s = _summary(kb, week, history)
    _assert_invariants(s, history)
    quad = _region(s, "quadriceps")
    assert quad.change_vs_previous_week_pct is None
    # week -2 is the only logged baseline week: (100 - 50) / 50 x 100 = 100
    assert quad.change_vs_4_week_average_pct == pytest.approx(100.0)
    # no history at all: no baseline of either kind
    alone = _summary(kb, week)
    _assert_invariants(alone, [])
    assert _region(alone, "quadriceps").change_vs_previous_week_pct is None
    assert _region(alone, "quadriceps").change_vs_4_week_average_pct is None


def test_region_change_vs_4_week_average_counts_logged_zero_weeks_and_excludes_unlogged(
    kb: KnowledgeBase,
) -> None:
    week = [_raw_input(1, MONDAY, {"quadriceps": 100.0, "calves": 45.0})]
    history = [
        _raw_input(2, MONDAY - D(days=7), {"quadriceps": 80.0}),  # week -1 (Mon)
        _raw_input(3, MONDAY - D(days=10), {"quadriceps": 120.0}),  # week -2 (Fri)
        _raw_input(4, MONDAY - D(days=21), {"calves": 30.0}),  # week -3 (Mon): logged, quad 0
        _raw_input(5, MONDAY - D(days=22), {"quadriceps": 40.0}),  # week -4 (Sun)
        _raw_input(6, MONDAY - D(days=29), {"quadriceps": 9999.0}),  # week -5: outside
    ]
    s = _summary(kb, week, history)
    _assert_invariants(s, history)
    quad = _region(s, "quadriceps")
    # four logged weeks; week -3 is logged without quadriceps and counts 0 (6.7 semantics):
    # mean = (80 + 120 + 0 + 40) / 4 = 60 -> (100 - 60) / 60 x 100 = 66.667
    assert quad.change_vs_4_week_average_pct == pytest.approx(200 / 3)
    assert quad.change_vs_previous_week_pct == pytest.approx(25.0)  # (100 - 80) / 80
    calves = _region(s, "calves")
    # calves: mean = (0 + 0 + 30 + 0) / 4 = 7.5 -> (45 - 7.5) / 7.5 x 100 = 500; no previous
    assert calves.change_vs_4_week_average_pct == pytest.approx(500.0)
    assert calves.change_vs_previous_week_pct is None

    # with week -3 not logged at all it is excluded, not counted as 0:
    # quadriceps mean = (80 + 120 + 40) / 3 = 80 -> +25 %; calves mean = 0 -> None
    without = [h for h in history if h.session_id != UUID(int=4)]
    s2 = _summary(kb, week, without)
    _assert_invariants(s2, without)
    assert _region(s2, "quadriceps").change_vs_4_week_average_pct == pytest.approx(25.0)
    assert _region(s2, "calves").change_vs_4_week_average_pct is None


def test_rpe_less_baseline_week_gives_a_region_baseline_but_no_week_level_one(
    kb: KnowledgeBase,
) -> None:
    """A logged week of sessions without session-RPE load is a 0 term at the week level (6.7),
    yet its exposures still make a region baseline (6.9, 6.12)."""
    week = [_raw_input(1, MONDAY, {"quadriceps": 100.0})]
    history = [_raw_input(2, MONDAY - D(days=7), {"quadriceps": 80.0}, load=None)]
    s = _summary(kb, week, history)
    _assert_invariants(s, history)
    assert s.change_vs_previous_week_pct is None  # previous week total 0
    assert s.change_vs_4_week_average_pct is None  # mean of [0]
    quad = _region(s, "quadriceps")
    assert quad.change_vs_previous_week_pct == pytest.approx(25.0)
    assert quad.change_vs_4_week_average_pct == pytest.approx(25.0)


def test_regions_only_in_older_history_are_not_listed_but_previous_week_ones_are(
    kb: KnowledgeBase,
) -> None:
    """Engine 0.3.0 (LOAD_MODEL.md 6.9): a region loaded in the previous week and not this week
    is listed with total 0 (calves); one loaded only 2-4 weeks ago is not (hamstrings)."""
    week = [_raw_input(1, MONDAY, {"quadriceps": 100.0})]
    history = [
        _raw_input(2, MONDAY - D(days=7), {"quadriceps": 80.0, "calves": 50.0}),
        _raw_input(3, MONDAY - D(days=14), {"hamstrings": 40.0}),
    ]
    s = _summary(kb, week, history)
    _assert_invariants(s, history)
    assert [r.region_id for r in s.regions] == ["quadriceps", "calves"]


def test_region_previous_week_baseline_is_that_region_total_in_the_previous_week_summary(
    kb: KnowledgeBase,
) -> None:
    """Cross-check with KB-built exposures: the baseline of a region is exactly its `total` in
    the baseline week's own summary (0 when the region is absent there)."""
    footwork = make_activity(name_raw="footwork", canonical_id="tennis_footwork_drill")
    previous_week = [
        _input(kb, 2, MONDAY - D(days=7), 100.0),
        _input(kb, 3, MONDAY - D(days=4), 100.0, [footwork]),
    ]
    week_minus_3 = [_input(kb, 4, MONDAY - D(days=20), 100.0)]
    history = [*previous_week, *week_minus_3]
    week = [_input(kb, 1, MONDAY, 100.0, [make_activity(), footwork])]
    s = _summary(kb, week, history)
    _assert_invariants(s, history)

    previous = _summary(kb, previous_week, start=MONDAY - D(days=7))
    older = _summary(kb, week_minus_3, start=MONDAY - D(days=21))
    previous_totals = {r.region_id: r.total for r in previous.regions}
    older_totals = {r.region_id: r.total for r in older.regions}
    assert len(s.regions) > 0
    for region in s.regions:
        prev = previous_totals.get(region.region_id, 0.0)
        assert region.change_vs_previous_week_pct == change_pct(region.total, prev)
        # logged baseline weeks: -1 and -3 (weeks -2 and -4 have no session)
        mean = (prev + older_totals.get(region.region_id, 0.0)) / 2
        assert region.change_vs_4_week_average_pct == change_pct(region.total, mean)
    # quadriceps: this week 15.21 + 10.92 = 26.13; previous 15.21 + 10.92 = 26.13 -> 0 %;
    # mean = (26.13 + 15.21) / 2 = 20.67 -> (26.13 - 20.67) / 20.67 x 100 = 26.415
    quad = _region(s, "quadriceps")
    assert quad.change_vs_previous_week_pct == pytest.approx(0.0, abs=1e-9)
    assert quad.change_vs_4_week_average_pct == pytest.approx(5.46 / 20.67 * 100, rel=1e-9)


def test_region_deltas_survive_json_round_trip_and_are_required(kb: KnowledgeBase) -> None:
    week = [_raw_input(1, MONDAY, {"quadriceps": 100.0})]
    history = [_raw_input(2, MONDAY - D(days=7), {"quadriceps": 80.0})]
    s = _summary(kb, week, history)
    data = s.model_dump(mode="json")
    region = data["regions"][0]
    assert region["change_vs_previous_week_pct"] == pytest.approx(25.0)
    assert region["change_vs_4_week_average_pct"] == pytest.approx(25.0)
    assert WeeklySummary.model_validate(data) == s
    for name in ("change_vs_previous_week_pct", "change_vs_4_week_average_pct"):
        missing = {**region}
        del missing[name]
        with pytest.raises(ValueError, match=name):
            WeeklySummary.model_validate({**data, "regions": [missing]})


# --- EWMA ------------------------------------------------------------------------------------


def test_ewma_at_week_end_matches_rolling_over_the_hand_built_series(kb: KnowledgeBase) -> None:
    week = [_input(kb, 1, MONDAY, 960.0), _input(kb, 2, MONDAY + D(days=3), 300.0)]
    history = [_input(kb, 3, MONDAY - D(days=3), 400.0)]
    s = _summary(kb, week, history)
    # the gap-free daily series from the earliest history day (start-3) to the week end
    # (start+6) is still what `daily_series` gives (it feeds `window_load`): 10 days
    series = [400, 0, 0, 960, 0, 0, 300, 0, 0, 0]
    assert daily_series([*history, *week], MONDAY - D(days=3), SUNDAY) == series
    # Engine 0.8.0: the averages are fed the three logged days only; the seven days without a
    # session are not logged (no rest mark) and are skipped (LOAD_MODEL.md section 6.6).
    fed = [400, 960, 300]
    assert s.ewma_7 == pytest.approx(ewma(fed, 7)[-1])
    assert s.ewma_28 == pytest.approx(ewma(fed, 28)[-1])
    # lambda_7 = 0.25: 400 -> 0.25x960 + 0.75x400 = 540 -> 0.25x300 + 0.75x540 = 480
    # (until 0.8.0, with zeros for the empty days, this was 104.38934326171875)
    assert s.ewma_7 == pytest.approx(480.0)
    assert s.ewma_days_fed == 3
    # With every empty day marked as rest the old arithmetic comes back exactly.
    rest = {MONDAY + D(days=k) for k in (-2, -1, 1, 2, 4, 5, 6)}
    rested = weekly_summary(
        week,
        MONDAY,
        history=history,
        kb=kb,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
        rest_dates=rest,
    )
    assert rested.ewma_7 == pytest.approx(104.38934326171875)
    assert rested.ewma_7 == pytest.approx(ewma(series, 7)[-1])
    assert rested.ewma_28 == pytest.approx(ewma(series, 28)[-1])


def test_ewma_is_computed_from_history_alone_when_the_week_is_empty(kb: KnowledgeBase) -> None:
    s = _summary(kb, [], [_input(kb, 1, MONDAY - D(days=1), 800.0)])
    # Engine 0.8.0: the one logged day is the only fed day, and the empty week after it is
    # not logged, so the average stays at 800 (it was 800 x 0.75^7 = 106.787109375 while empty
    # days counted as 0). Marked as rest, the seven days bring the decay back.
    assert s.ewma_7 == pytest.approx(800.0)
    rested = weekly_summary(
        [],
        MONDAY,
        history=[_input(kb, 1, MONDAY - D(days=1), 800.0)],
        kb=kb,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
        rest_dates={MONDAY + D(days=k) for k in range(7)},
    )
    assert rested.ewma_7 == pytest.approx(800 * 0.75**7)
    assert s.total_session_rpe_load == 0
    assert s.change_vs_previous_week_pct == pytest.approx(-100.0)


# --- sport mix -------------------------------------------------------------------------------


def test_sport_mix_sorted_by_load_desc_then_sport(kb: KnowledgeBase) -> None:
    gym = [
        make_activity(
            name_raw="trap bar",
            canonical_id="trap_bar_deadlift",
            kind="strength",
            duration_min=None,
            sets=4,
            reps=5,
        )
    ]
    week = [
        _input(kb, 1, MONDAY, 300.0),
        _input(kb, 2, MONDAY + D(days=1), 300.0, gym, sport="strength"),
        _input(kb, 3, MONDAY + D(days=2), 400.0, gym, sport="running"),
        _input(kb, 4, MONDAY + D(days=3), None, gym, sport="other"),
    ]
    s = _summary(kb, week)
    _assert_invariants(s)
    # running 400 (40 %), then the 300-AU tie in sport order: strength, tennis (30 % each),
    # then other with no load (0 %)
    assert [(m.sport, m.session_rpe_load) for m in s.sport_mix] == [
        (Sport.RUNNING, 400.0),
        (Sport.STRENGTH, 300.0),
        (Sport.TENNIS, 300.0),
        (Sport.OTHER, 0.0),
    ]
    assert [m.pct for m in s.sport_mix] == pytest.approx([40.0, 30.0, 30.0, 0.0])


# --- unmapped, stale, determinism, validation ------------------------------------------------


def test_unmapped_activities_pass_through_with_session_reference(kb: KnowledgeBase) -> None:
    week = [
        _input(
            kb,
            7,
            MONDAY + D(days=2),
            100.0,
            [make_activity(), make_activity(name_raw="mystery drill", canonical_id=None)],
        ),
        _input(kb, 3, MONDAY, 100.0, [make_activity(name_raw="ghost", canonical_id="nope")]),
    ]
    s = _summary(kb, week)
    assert [
        (u.session_id, u.session_date, u.activity_position, u.name_raw) for u in s.unmapped
    ] == [
        (UUID(int=3), MONDAY, 0, "ghost"),
        (UUID(int=7), MONDAY + D(days=2), 1, "mystery drill"),
    ]
    assert s.unmapped[0].reason == "unknown canonical_id 'nope'"
    assert s.unmapped[1].reason == "no confident knowledge-base match"
    assert [u.reason_code for u in s.unmapped] == ["unknown_id", "no_match"]
    # the ghost-only session produced no exposure, so it is logged but contributes no region
    assert s.days_logged == 2
    assert _region(s, "quadriceps").sessions == 1
    # ... and the session references carry the per-session unmapped counts
    assert [(r.session_id, r.unmapped, r.confidence) for r in s.sessions] == [
        (UUID(int=3), 1, None),
        (UUID(int=7), 1, pytest.approx(0.6)),
    ]


def test_every_reason_code_passes_through_to_the_week_unchanged(kb: KnowledgeBase) -> None:
    """The weekly refs carry the engine's `reason_code` verbatim (no re-derivation from text)."""
    week = [
        _input(
            kb,
            1,
            MONDAY,
            100.0,
            [
                make_activity(name_raw="mystery", canonical_id=None),
                make_activity(name_raw="ghost", canonical_id="nope"),
                make_activity(
                    name_raw="serves", canonical_id="tennis_serve_practice", duration_min=10
                ),
            ],
        )
    ]
    s = _summary(kb, week)
    _assert_invariants(s)
    assert [(u.activity_position, u.reason_code, u.reason) for u in s.unmapped] == [
        (0, "no_match", "no confident knowledge-base match"),
        (1, "unknown_id", "unknown canonical_id 'nope'"),
        (2, "missing_quantity", "missing quantity for base unit 'count'"),
    ]
    assert s.sessions[0].unmapped == 3
    assert s.sessions[0].confidence is None  # nothing mapped
    assert s.regions == []


def test_session_references_are_ordered_by_date_then_id_with_counts(kb: KnowledgeBase) -> None:
    week = [
        _input(
            kb,
            9,
            MONDAY + D(days=3),
            300.0,
            [
                make_activity(),
                make_activity(name_raw="mystery", canonical_id=None),
                make_activity(name_raw="ghost", canonical_id="nope"),
            ],
            stale=True,
        ),
        _input(kb, 2, MONDAY, None, sport="strength"),  # same day as id 1 -> id order
        _input(kb, 1, MONDAY, 960.0),
    ]
    s = _summary(kb, week)
    _assert_invariants(s)
    assert [
        (r.session_id, r.session_date, r.sport, r.session_rpe_load, r.stale, r.unmapped)
        for r in s.sessions
    ] == [
        (UUID(int=1), MONDAY, Sport.TENNIS, 960.0, False, 0),
        (UUID(int=2), MONDAY, Sport.STRENGTH, None, False, 0),
        (UUID(int=9), MONDAY + D(days=3), Sport.TENNIS, 300.0, True, 2),
    ]
    # every session maps the default drill, so each has the 0.8 x 0.75 = 0.6 confidence
    assert [r.confidence for r in s.sessions] == pytest.approx([0.6, 0.6, 0.6])
    assert s.stale_estimates == 1
    assert len(s.unmapped) == 2 and {u.session_id for u in s.unmapped} == {UUID(int=9)}
    assert [d.sessions for d in s.days] == [2, 0, 0, 1, 0, 0, 0]
    assert s.total_session_rpe_load == 1260


def test_stale_estimates_are_counted(kb: KnowledgeBase) -> None:
    week = [
        _input(kb, 1, MONDAY, 100.0, stale=True),
        _input(kb, 2, MONDAY + D(days=1), 100.0),
        _input(kb, 3, MONDAY + D(days=2), 100.0, stale=True),
    ]
    assert _summary(kb, week).stale_estimates == 2


def test_is_stale() -> None:
    assert is_stale("0.1.0", "0.2.0", "0.1.0", "0.2.0") is False
    assert is_stale("0.1.0", "0.2.0", "0.2.0", "0.2.0") is True
    assert is_stale("0.1.0", "0.1.0", "0.1.0", "0.2.0") is True


def test_same_inputs_give_identical_output_regardless_of_input_order(kb: KnowledgeBase) -> None:
    week = [
        _input(kb, 1, MONDAY, 960.0, stale=True),
        _input(
            kb,
            2,
            MONDAY + D(days=3),
            300.0,
            [
                make_activity(name_raw="footwork", canonical_id="tennis_footwork_drill"),
                make_activity(name_raw="mystery", canonical_id=None),
            ],
        ),
    ]
    history = [_input(kb, 3, MONDAY - D(days=7), 840.0), _input(kb, 4, MONDAY - D(days=9), 10.0)]
    first = _summary(kb, week, history).model_dump()
    second = _summary(kb, week, history).model_dump()
    shuffled = _summary(kb, list(reversed(week)), list(reversed(history))).model_dump()
    assert first == second
    assert first == shuffled


def test_weekly_summary_rejects_inputs_outside_their_windows(kb: KnowledgeBase) -> None:
    with pytest.raises(ValueError, match="outside the week"):
        _summary(kb, [_input(kb, 1, MONDAY + D(days=7), 1.0)])
    with pytest.raises(ValueError, match="outside the week"):
        _summary(kb, [_input(kb, 1, MONDAY - D(days=1), 1.0)])
    with pytest.raises(ValueError, match="not before the week start"):
        _summary(kb, [], [_input(kb, 1, MONDAY, 1.0)])
    with pytest.raises(ValueError, match="more than once"):
        _summary(kb, [_input(kb, 1, MONDAY, 1.0)], [_input(kb, 1, MONDAY - D(days=1), 1.0)])


# --- building blocks -------------------------------------------------------------------------


def test_daily_totals_ignores_sessions_outside_the_window(kb: KnowledgeBase) -> None:
    sessions = [
        _input(kb, 1, MONDAY - D(days=1), 50.0),
        _input(kb, 2, MONDAY, 100.0),
        _input(kb, 3, MONDAY, 25.0),
        _input(kb, 4, SUNDAY, None),
        _input(kb, 5, SUNDAY + D(days=1), 75.0),
    ]
    days = daily_totals(sessions, MONDAY)
    assert [d.session_rpe_load for d in days] == [125, 0, 0, 0, 0, 0, 0]
    assert [d.sessions for d in days] == [2, 0, 0, 0, 0, 0, 1]
    assert days[6].logged is True and days[6].session_rpe_load == 0


def test_daily_series_is_gap_free_and_validates_the_range(kb: KnowledgeBase) -> None:
    sessions = [_input(kb, 1, MONDAY, 100.0), _input(kb, 2, MONDAY + D(days=2), 40.0)]
    assert daily_series(sessions, MONDAY - D(days=1), MONDAY + D(days=3)) == [0, 100, 0, 40, 0]
    assert daily_series(sessions, MONDAY, MONDAY) == [100]
    with pytest.raises(ValueError):
        daily_series(sessions, MONDAY, MONDAY - D(days=1))


def test_session_estimate_confidence(kb: KnowledgeBase) -> None:
    nothing = RegionalLoadResult(kb_version="x", exposures=[], region_totals={}, unmapped=[])
    assert session_estimate_confidence(nothing) is None

    parsed = ParsedSession.model_validate(
        make_session(
            [
                make_activity(confidence=0.8),
                make_activity(
                    name_raw="footwork", canonical_id="tennis_footwork_drill", confidence=0.5
                ),
            ]
        )
    )
    regional = compute_regional_exposure(parsed, kb)
    # KB 0.5.0 weight sums: side-to-side 12.8 + upper_arm 0.2 + hand 0.2 + 0.4 + shin 0.4
    # + foot 0.4 = 14.4; footwork 9.0 - 0.4 (ankle_foot impact 0.6 -> 0.2) + foot 0.4 + 0.4
    # + shin 0.4 + 0.4 = 10.2
    # side-to-side: scaled 8.45 x sum of its KB weights 14.4 = 121.68 AU at 0.8 x 0.75 = 0.6
    # footwork:     scaled 7.80 x sum of its KB weights 10.2 =  79.56 AU at 0.5 x 0.75 = 0.375
    # weighted = (121.68 x 0.6 + 79.56 x 0.375) / 201.24 = (73.008 + 29.835) / 201.24 = 0.511047
    assert sum(e.value for e in regional.exposures) == pytest.approx(201.24)
    assert session_estimate_confidence(regional) == pytest.approx(102.843 / 201.24)
    assert session_estimate_confidence(regional) == pytest.approx(0.511047, rel=1e-5)
    # the weekly confidence over one session is the same value-weighted mean
    week = [
        SessionLoadInput(
            session_id=UUID(int=1),
            session_date=MONDAY,
            sport=Sport.TENNIS,
            session_rpe_load=100.0,
            regional=regional,
            confidence=session_estimate_confidence(regional),
            source=Source.REPORTED,
            stale=False,
        )
    ]
    assert _summary(kb, week).confidence == pytest.approx(102.843 / 201.24)


def test_unmapped_only_session_has_no_confidence(kb: KnowledgeBase) -> None:
    parsed = ParsedSession.model_validate(
        make_session([make_activity(name_raw="mystery", canonical_id=None)])
    )
    regional = compute_regional_exposure(parsed, kb)
    assert regional.unmapped == [
        UnmappedActivity(
            activity_index=0,
            name_raw="mystery",
            reason="no confident knowledge-base match",
            reason_code="no_match",
        )
    ]
    assert session_estimate_confidence(regional) is None


# --- estimate source: the least certain input (reported < wearable < video < ai_estimated) ----

REPORTED, WEARABLE, VIDEO, AI_ESTIMATED = (
    Source.REPORTED,
    Source.WEARABLE,
    Source.VIDEO,
    Source.AI_ESTIMATED,
)


@pytest.mark.parametrize(
    ("activity_sources", "session_source", "expected"),
    [
        ([REPORTED, REPORTED], REPORTED, REPORTED),
        ([REPORTED, AI_ESTIMATED, REPORTED], REPORTED, AI_ESTIMATED),
        ([WEARABLE, VIDEO], REPORTED, VIDEO),
        ([VIDEO, WEARABLE], REPORTED, VIDEO),  # order-independent
        ([], REPORTED, REPORTED),  # no activities: the session's own source
        ([], WEARABLE, WEARABLE),
        ([REPORTED], AI_ESTIMATED, AI_ESTIMATED),  # the session itself can be the least certain
        ([WEARABLE], VIDEO, VIDEO),
    ],
)
def test_estimate_source_is_the_least_certain_input(
    activity_sources: list[Source], session_source: Source, expected: Source
) -> None:
    assert estimate_source(activity_sources, session_source) is expected


def test_estimate_source_accepts_plain_strings_as_the_orm_stores_them() -> None:
    assert estimate_source([Source("reported"), Source("video")], Source("wearable")) is VIDEO


# --- weekly source: the least certain session estimate of the week (LOAD_MODEL.md 6.3) ---------


def test_all_reported_week_has_source_reported(kb: KnowledgeBase) -> None:
    week = [_input(kb, 1, MONDAY, 960.0), _input(kb, 2, MONDAY + D(days=3), 300.0)]
    s = _summary(kb, week)
    _assert_invariants(s)
    assert s.source is REPORTED
    assert [r.source for r in s.sessions] == [REPORTED, REPORTED]


def test_one_ai_estimated_session_makes_the_week_ai_estimated(kb: KnowledgeBase) -> None:
    """max over [reported, ai_estimated, reported] by certainty order = ai_estimated."""
    week = [
        _input(kb, 1, MONDAY, 960.0),
        _input(kb, 2, MONDAY + D(days=2), 300.0, source=AI_ESTIMATED),
        _input(kb, 3, MONDAY + D(days=4), 200.0),
    ]
    s = _summary(kb, week)
    _assert_invariants(s)
    assert s.source is AI_ESTIMATED
    # the reference of that session carries it; the others keep their own
    assert [(r.session_id, r.source) for r in s.sessions] == [
        (UUID(int=1), REPORTED),
        (UUID(int=2), AI_ESTIMATED),
        (UUID(int=3), REPORTED),
    ]


def test_wearable_and_video_week_has_source_video(kb: KnowledgeBase) -> None:
    """max over [wearable, video] = video, whichever order the sessions come in."""
    week = [
        _input(kb, 1, MONDAY, 100.0, source=WEARABLE),
        _input(kb, 2, MONDAY + D(days=1), 100.0, source=VIDEO),
    ]
    s = _summary(kb, week)
    _assert_invariants(s)
    assert s.source is VIDEO
    assert [r.source for r in s.sessions] == [WEARABLE, VIDEO]
    assert _summary(kb, list(reversed(week))).source is VIDEO


def test_empty_week_has_no_source(kb: KnowledgeBase) -> None:
    s = _summary(kb, [])
    _assert_invariants(s)
    assert s.source is None


def test_history_does_not_influence_the_weekly_source(kb: KnowledgeBase) -> None:
    """History feeds only the EWMA and comparison descriptors (6.6, 6.7, 6.9), never the source."""
    history = [_input(kb, 9, MONDAY - D(days=3), 500.0, source=AI_ESTIMATED)]
    s = _summary(kb, [_input(kb, 1, MONDAY, 100.0)], history)
    _assert_invariants(s, history)
    assert s.source is REPORTED
    assert s.ewma_7 is not None  # the history was used for the EWMA ...
    assert _summary(kb, [], history).source is None  # ... but an empty week has no source


def test_session_input_and_references_require_a_source(kb: KnowledgeBase) -> None:
    """`source` is required (CLAUDE.md rule 3): an input without one is rejected, not defaulted."""
    data = _input(kb, 1, MONDAY, 100.0).model_dump()
    del data["source"]
    with pytest.raises(ValueError, match="source"):
        SessionLoadInput.model_validate(data)
    # a plain string, as the ORM stores it, is accepted and becomes the enum member
    data["source"] = "wearable"
    assert SessionLoadInput.model_validate(data).source is WEARABLE
