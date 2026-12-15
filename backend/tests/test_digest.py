"""Coach exception digest (LOAD_MODEL.md section 10.3). Expected values are hand-computed.

Summaries are built with the real `weekly_summary` from hand-set session loads and exposures.
Week: Monday 2026-10-05 .. Sunday 2026-10-11; history weeks are the 4 before it.
"""

import datetime as dt
import math
import re
from uuid import UUID

import pytest

from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import session_estimate_confidence, weekly_summary
from app.load_engine.planning import (
    DEFAULT_DIGEST_THRESHOLD_PCT,
    DIGEST_TEMPLATES,
    digest_entries,
    week_observations,
)
from app.safety.language import find_violations
from app.schemas.common import Source, Sport
from app.schemas.load import (
    Contribution,
    RegionalLoadResult,
    RegionExposure,
    SessionLoadInput,
    WeeklySummary,
)

MONDAY = dt.date(2026, 10, 5)
D = dt.timedelta

_counter = iter(range(1, 1_000_000))


def _input(
    day: dt.date,
    load: float | None,
    exposures: dict[str, float] | None = None,
    *,
    stale: bool = False,
) -> SessionLoadInput:
    """A session with hand-set region exposures (load type `muscular`, confidence 0.5)."""
    items = [
        RegionExposure(
            region_id=region,
            load_type="muscular",
            value=value,
            confidence=0.5,
            contributions=[Contribution(activity_index=0, canonical_id="hand_drill", value=value)],
        )
        for region, value in sorted((exposures or {}).items())
    ]
    regional = RegionalLoadResult(
        kb_version="0.3.0", exposures=items, region_totals=dict(exposures or {}), unmapped=[]
    )
    return SessionLoadInput(
        session_id=UUID(int=next(_counter)),
        session_date=day,
        sport=Sport.TENNIS,
        session_rpe_load=load,
        regional=regional,
        confidence=session_estimate_confidence(regional),
        source=Source.REPORTED,
        stale=stale,
    )


def _summary(
    kb: KnowledgeBase, week: list[SessionLoadInput], history: list[SessionLoadInput]
) -> WeeklySummary:
    return weekly_summary(
        week, MONDAY, history=history, kb=kb, kb_version=kb.version, engine_version=ENGINE_VERSION
    )


def _flat_history(load: float = 100.0) -> list[SessionLoadInput]:
    """One session of `load` AU on the Monday of each of the 4 weeks before MONDAY."""
    return [_input(MONDAY - D(days=7 * k), load) for k in range(1, 5)]


def _steady_week(total_per_day: float = 100.0 / 3) -> list[SessionLoadInput]:
    """Three logged days summing to 100 AU (3 x 33.33...), no exposures."""
    return [_input(MONDAY + D(days=d), total_per_day) for d in (0, 2, 4)]


# --- the worked example -----------------------------------------------------------------------


@pytest.fixture()
def example(kb: KnowledgeBase) -> WeeklySummary:
    # history: 4 weeks of 100 AU each -> 4-week average 100
    # previous week (start-7) also has exposures: shoulder 10, knee 10, calves 10
    history = _flat_history()
    history[0] = _input(MONDAY - D(days=7), 100.0, {"shoulder": 10, "knee": 10, "calves": 10})
    # this week: 50 + 50 + 40 = 140 AU on 3 days; shoulder 20, knee 12, elbow 5 (new)
    week = [
        _input(MONDAY, 50.0, {"shoulder": 20, "knee": 12, "elbow": 5}),
        _input(MONDAY + D(days=2), 50.0),
        _input(MONDAY + D(days=4), 40.0),
    ]
    return _summary(kb, week, history)


def test_worked_example(example: WeeklySummary) -> None:
    # total: (140 - 100) / 100 x 100 = +40 -> listed (40 > 30)
    # shoulder (20 - 10) / 10 = +100; calves (0 - 10) / 10 = -100 (dropped to zero);
    # knee (12 - 10) / 10 = +20 (within 30, not listed); elbow new (null, not listed)
    # regions sorted by |pct| desc then id: calves (100), shoulder (100)
    # 3 days logged (not "few"), no stale estimates
    observations = week_observations(example)
    assert [(o.code, o.region_id) for o in observations] == [
        ("total_above_4_week_average", None),
        ("region_below_previous_week", "calves"),
        ("region_above_previous_week", "shoulder"),
    ]
    assert [o.pct for o in observations] == [
        pytest.approx(40.0),
        pytest.approx(-100.0),
        pytest.approx(100.0),
    ]
    assert [o.text for o in observations] == [
        "Estimated weekly total about 40% above their average of the last 4 weeks",
        "Calves: no estimated exposure logged this week, after some the previous week",
        "Shoulder: estimated exposure above the previous week",  # no region percentage
    ]


def test_entry_fields(example: WeeklySummary, kb: KnowledgeBase) -> None:
    [entry] = digest_entries({"athlete-a": example})
    assert entry.athlete_ref == "athlete-a"
    assert (entry.start, entry.end) == (MONDAY, MONDAY + D(days=6))
    assert entry.threshold_pct == DEFAULT_DIGEST_THRESHOLD_PCT == 30.0
    assert (entry.unit, entry.label) == ("AU", "Estimated")
    assert (entry.kb_version, entry.engine_version) == (kb.version, ENGINE_VERSION)
    assert entry.confidence == example.confidence == pytest.approx(0.5)
    assert entry.source is Source.REPORTED
    assert entry.observations == week_observations(example)


# --- weekly total ------------------------------------------------------------------------------


def test_total_below_average(kb: KnowledgeBase) -> None:
    # 20 + 20 + 20 = 60 vs average 100 -> -40
    week = [_input(MONDAY + D(days=d), 20.0) for d in (0, 1, 2)]
    [obs] = week_observations(_summary(kb, week, _flat_history()))
    assert obs.code == "total_below_4_week_average"
    assert obs.pct == pytest.approx(-40.0)
    assert obs.text == "Estimated weekly total about 40% below their average of the last 4 weeks"


def test_rounding_to_whole_percent(kb: KnowledgeBase) -> None:
    # average 90; this week 40 + 40 + 40 = 120 -> (120 - 90) / 90 x 100 = 33.33 -> "about 33%"
    week = [_input(MONDAY + D(days=d), 40.0) for d in (0, 1, 2)]
    [obs] = week_observations(_summary(kb, week, _flat_history(90.0)))
    assert obs.pct == pytest.approx(100 / 3)
    assert obs.text.startswith("Estimated weekly total about 33% above")


def test_threshold_is_strictly_beyond(kb: KnowledgeBase) -> None:
    # 50 + 50 + 50 = 150 vs 100 -> exactly +50.0 (exact in binary floating point)
    week = [_input(MONDAY + D(days=d), 50.0) for d in (0, 1, 2)]
    summary = _summary(kb, week, _flat_history())
    assert summary.change_vs_4_week_average_pct == 50.0
    assert week_observations(summary, threshold_pct=50.0) == []
    assert [o.code for o in week_observations(summary, threshold_pct=49.9)] == [
        "total_above_4_week_average"
    ]


def test_no_baseline_gives_no_total_observation(kb: KnowledgeBase) -> None:
    # no history -> 4-week change null -> nothing to compare; 3 days logged -> no observation
    assert week_observations(_summary(kb, _steady_week(), [])) == []


def test_empty_week_after_history(kb: KnowledgeBase) -> None:
    # nothing logged: total 0 vs 100 -> -100 with the "no load" sentence, plus 0 of 7 days
    observations = week_observations(_summary(kb, [], _flat_history()))
    assert [(o.code, o.pct, o.count) for o in observations] == [
        ("total_below_4_week_average", pytest.approx(-100.0), None),
        ("few_days_logged", None, 0),
    ]
    assert observations[0].text == (
        "No estimated weekly load logged this week, below their average of the last 4 weeks"
    )
    assert observations[1].text == "0 of 7 days logged this week"


# --- regions -----------------------------------------------------------------------------------


def test_at_most_three_regions_by_size_of_change_then_id(kb: KnowledgeBase) -> None:
    previous = {"shoulder": 10, "elbow": 10, "knee": 10, "calves": 10, "lumbar": 10}
    # shoulder +200, elbow -60, knee +60, calves +50, lumbar +40
    current = {"shoulder": 30, "elbow": 4, "knee": 16, "calves": 15, "lumbar": 14}
    history = _flat_history()
    history[0] = _input(MONDAY - D(days=7), 100.0, previous)
    week = [_input(MONDAY, 100.0 / 3, current), *_steady_week()[1:]]
    regions = [o for o in week_observations(_summary(kb, week, history)) if o.region_id]
    # |pct| desc: shoulder 200, then elbow 60 and knee 60 (tie -> id order), calves cut
    assert [(o.region_id, o.pct) for o in regions] == [
        ("shoulder", pytest.approx(200.0)),
        ("elbow", pytest.approx(-60.0)),
        ("knee", pytest.approx(60.0)),
    ]
    # owner decision 2026-12-04: direction only, no percentage, for regions
    assert [o.text for o in regions] == [
        "Shoulder: estimated exposure above the previous week",
        "Elbow: estimated exposure below the previous week",
        "Knee (incl. patellar tendon): estimated exposure above the previous week",
    ]
    assert all("%" not in o.text for o in regions)


def test_region_without_previous_week_is_not_listed(kb: KnowledgeBase) -> None:
    # previous week unlogged -> every region delta null
    history = [_input(MONDAY - D(days=7 * k), 100.0) for k in (2, 3, 4)]
    week = [_input(MONDAY, 100.0 / 3, {"shoulder": 50}), *_steady_week()[1:]]
    summary = _summary(kb, week, history)
    assert all(o.region_id is None for o in week_observations(summary))


# --- counts ------------------------------------------------------------------------------------


def test_few_days_logged(kb: KnowledgeBase) -> None:
    # 2 days of 50 AU = 100 = the average -> no total observation; 2 < 3 -> few days
    week = [_input(MONDAY, 50.0), _input(MONDAY + D(days=3), 50.0)]
    [obs] = week_observations(_summary(kb, week, _flat_history()))
    assert (obs.code, obs.count, obs.pct) == ("few_days_logged", 2, None)
    assert obs.text == "2 of 7 days logged this week"


def test_three_days_is_not_few(kb: KnowledgeBase) -> None:
    assert week_observations(_summary(kb, _steady_week(), _flat_history())) == []


def test_stale_estimates(kb: KnowledgeBase) -> None:
    week = _steady_week()
    week[0] = week[0].model_copy(update={"stale": True})
    week[1] = week[1].model_copy(update={"stale": True})
    [obs] = week_observations(_summary(kb, week, _flat_history()))
    assert (obs.code, obs.count) == ("stale_estimates", 2)
    assert obs.text == "2 of this week's estimates use an older model version"


def test_observation_order_is_fixed(kb: KnowledgeBase) -> None:
    # one day of 200 AU (+100 vs 100), shoulder +100, 1 day logged, stale
    history = _flat_history()
    history[0] = _input(MONDAY - D(days=7), 100.0, {"shoulder": 10})
    week = [_input(MONDAY, 200.0, {"shoulder": 20}, stale=True)]
    codes = [o.code for o in week_observations(_summary(kb, week, history))]
    assert codes == [
        "total_above_4_week_average",
        "region_above_previous_week",
        "few_days_logged",
        "stale_estimates",
    ]


# --- entries -----------------------------------------------------------------------------------


def test_entries_sorted_by_ref_and_quiet_athletes_omitted(
    kb: KnowledgeBase, example: WeeklySummary
) -> None:
    quiet = _summary(kb, _steady_week(), _flat_history())
    entries = digest_entries({"zoe": example, "mia": quiet, "ana": example})
    assert [e.athlete_ref for e in entries] == ["ana", "zoe"]


def test_empty_mapping(kb: KnowledgeBase) -> None:
    assert digest_entries({}) == []


def test_deterministic(example: WeeklySummary) -> None:
    first = [e.model_dump_json() for e in digest_entries({"b": example, "a": example})]
    second = [e.model_dump_json() for e in digest_entries({"a": example, "b": example})]
    assert first == second


@pytest.mark.parametrize("bad", [0.0, -5.0, math.nan])
def test_threshold_must_be_positive(example: WeeklySummary, bad: float) -> None:
    with pytest.raises(ValueError):
        digest_entries({"a": example}, threshold_pct=bad)
    with pytest.raises(ValueError):
        week_observations(example, threshold_pct=bad)


def test_custom_threshold_propagates(example: WeeklySummary) -> None:
    # threshold 10: knee +20 is now listed too (3 regions: calves, shoulder, knee)
    [entry] = digest_entries({"a": example}, threshold_pct=10.0)
    assert entry.threshold_pct == 10.0
    assert [o.region_id for o in entry.observations if o.region_id] == [
        "calves",
        "shoulder",
        "knee",
    ]


# --- language ----------------------------------------------------------------------------------

FORBIDDEN = re.compile(
    r"\b(risk\w*|injur\w*|danger\w*|overload\w*|overtrain\w*|warning|alert|should|"
    r"too (much|many|high)|safe|unsafe|concern\w*|problem\w*|spike\w*)\b",
    re.IGNORECASE,
)
"""Risk, alarm and advice words beyond the checker's rules (word-bounded: "Shoulder" is fine)."""


def _all_renderings(kb: KnowledgeBase) -> list[str]:
    texts = []
    for template in DIGEST_TEMPLATES.values():
        for region in kb.body_regions.values():
            for n in (0, 1, 33, 100, 250):
                texts.append(template.format(region=region.name, n=n, count=n))
    return texts


def test_every_template_rendering_passes_the_safety_checker(kb: KnowledgeBase) -> None:
    for text in _all_renderings(kb):
        assert find_violations(text) == [], text
        assert not FORBIDDEN.search(text), text


def test_generated_digest_text_passes_the_safety_checker(
    kb: KnowledgeBase, example: WeeklySummary
) -> None:
    empty = _summary(kb, [], _flat_history())
    for entry in digest_entries({"a": example, "b": empty}, threshold_pct=5.0):
        for obs in entry.observations:
            assert find_violations(obs.text) == []
            assert not FORBIDDEN.search(obs.text)
            assert "Estimated" in obs.text or "estimated" in obs.text or obs.count is not None
