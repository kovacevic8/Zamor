"""Phase 4 T6a edge cases for engine 0.3.0 / KB 0.2.0 (docs/LOAD_MODEL.md 6.9, 7, 8, 9).

Only what `test_surface_side_serves.py` does not already pin down: the surface scope rule read
from the KB entry's sport rather than the session's, every `Surface` value against the section
7.3 table, staleness of 0.1.0 / 0.2.4 rows, the side split under float noise, odd serve units,
the "dropped to zero" window boundaries and the absence of risk-like keys in the weekly JSON.
Expected values are hand-computed in comments. Pure functions only: no DB, clock or network.

Fixture week: Monday 2026-10-05 .. Sunday 2026-10-11; session ids are `UUID(int=n)`.
"""

import datetime as dt
import random
import re
from typing import Any
from uuid import UUID

import pytest

from app.knowledge.loader import load_knowledge_base
from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import is_stale, session_estimate_confidence, weekly_summary
from app.load_engine.regional import compute_regional_exposure, serves_of
from app.load_engine.side import SidePart, side_split, side_split_for_session
from app.safety.language import find_violations
from app.schemas.common import Handedness, Source, Sport, Surface
from app.schemas.load import RegionalLoadResult, SessionLoadInput, WeeklySummary
from app.schemas.parsed_session import ParsedActivity, ParsedSession
from tests.conftest import collect_keys, collect_strings, make_activity, make_session

MONDAY = dt.date(2026, 10, 5)
D = dt.timedelta
# KB 0.5.0 / engine 0.5.1: upper_arm and hand join the upper-limb regions of the side split.
UPPER = ("elbow", "forearm_wrist", "hand", "shoulder", "upper_arm")

# Section 7.3, written out by hand (not read from the engine constant). Engine 0.3.2: clay and
# grass deceleration 1.1 -> 1.0, carpet impact 0.9 -> 1.0 (literature review).
TABLE: dict[str, tuple[float, float]] = {
    # surface: (impact, deceleration)
    "hard": (1.0, 1.0),
    "indoor_hard": (1.0, 1.0),
    "clay": (0.9, 1.0),
    "grass": (0.9, 1.0),
    "carpet": (1.0, 1.0),
    "other": (1.0, 1.0),
}

# All at explicit moderate intensity -> intensity multiplier 1.0.
FOOTWORK = make_activity(
    name_raw="footwork", canonical_id="tennis_footwork_drill", duration_min=10, intensity="moderate"
)  # scaled 10 x 1.2 = 12; ankle_foot impact 0.2 and foot impact 0.4 (KB 0.5.0 split of the old
# ankle_foot 0.6), quadriceps deceleration 0.8, calves tendon 0.8
SERVES_100 = make_activity(
    name_raw="serves",
    canonical_id="tennis_serve_practice",
    duration_min=None,
    count=100,
    count_unit="serves",
    intensity="moderate",
)  # scaled 100 x 0.15 = 15; knee impact 0.4, shoulder 0.8 + 0.8 + 0.6 + 1.0
RALLY = make_activity(
    name_raw="rally",
    canonical_id="tennis_groundstroke_rally",
    duration_min=20,
    intensity="moderate",
    confidence=1.0,
)  # scaled 20; share 0.75
SQUAT = make_activity(
    name_raw="squats",
    canonical_id="back_squat",
    kind="strength",
    duration_min=None,
    sets=3,
    reps=10,
    intensity="moderate",
)  # scaled 30 x 0.3 = 9; knee joint 0.6
OHP = make_activity(
    name_raw="ohp",
    canonical_id="overhead_press",
    kind="strength",
    duration_min=None,
    sets=3,
    reps=10,
    intensity="moderate",
)  # scaled 7.5; shoulder, elbow; no share
BANDS = make_activity(
    name_raw="bands",
    canonical_id="shoulder_band_routine",
    kind="mobility",
    duration_min=10,
    intensity="moderate",
)  # scaled 3; shoulder muscular 0.6; no share
NORDIC = make_activity(
    name_raw="nordics",
    canonical_id="nordic_curl",
    kind="strength",
    duration_min=None,
    sets=2,
    reps=5,
    intensity="moderate",
)  # hamstrings, knee only
PULL_UP = make_activity(
    name_raw="pull ups",
    canonical_id="pull_up",
    kind="strength",
    duration_min=None,
    sets=3,
    reps=8,
    intensity="moderate",
)  # scaled 24 x 0.3 = 7.2; shoulder, elbow, forearm_wrist; no share


def _regional(
    kb: KnowledgeBase,
    activities: list[dict[str, Any]],
    surface: str | None = None,
    **kw: Any,
) -> RegionalLoadResult:
    session = ParsedSession.model_validate(make_session(activities, surface=surface, **kw))
    return compute_regional_exposure(session, kb)


def _value(result: RegionalLoadResult, region: str, load_type: str) -> float:
    found = [e for e in result.exposures if (e.region_id, e.load_type) == (region, load_type)]
    assert len(found) == 1, (region, load_type)
    return found[0].value


def _input(
    kb: KnowledgeBase,
    n: int,
    day: dt.date,
    activities: list[dict[str, Any]],
    *,
    load: float | None = 100.0,
    surface: str | None = None,
) -> SessionLoadInput:
    regional = _regional(kb, activities, surface)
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


def _week(
    kb: KnowledgeBase,
    week: list[SessionLoadInput],
    history: list[SessionLoadInput] | None = None,
    handedness: Handedness | None = None,
) -> WeeklySummary:
    return weekly_summary(
        week,
        MONDAY,
        history=history or [],
        kb=kb,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
        handedness=handedness,
    )


def _ids(summary: WeeklySummary) -> list[str]:
    return [r.region_id for r in summary.regions]


def _region(summary: WeeklySummary, region_id: str) -> Any:
    (found,) = [r for r in summary.regions if r.region_id == region_id]
    return found


# === section 7.1: the scope is the KB entry's sport, not the session's ========================


@pytest.mark.parametrize("session_sport", ["strength", "running", "other"])
@pytest.mark.parametrize("surface", list(TABLE))
def test_surface_applies_to_a_tennis_entry_in_a_non_tennis_session(
    kb: KnowledgeBase, session_sport: str, surface: str
) -> None:
    impact, decel = TABLE[surface]
    result = _regional(kb, [FOOTWORK], surface, sport=session_sport)
    # footwork scaled 12: ankle_foot impact 12 x m x 0.2, foot impact 12 x m x 0.4 (KB 0.5.0
    # shares the old ankle_foot 0.6 between them), quadriceps deceleration 12 x m x 0.8,
    # calves tendon 12 x 0.8 = 9.6 (never modified)
    assert _value(result, "ankle_foot", "impact") == pytest.approx(12 * impact * 0.2)
    assert _value(result, "foot", "impact") == pytest.approx(12 * impact * 0.4)
    assert _value(result, "quadriceps", "deceleration") == pytest.approx(12 * decel * 0.8)
    assert _value(result, "calves", "tendon") == pytest.approx(9.6)
    factors = result.activity_factors[0]
    assert factors.surface is Surface(surface)
    assert factors.surface_multipliers is not None
    assert factors.surface_multipliers["impact"] == impact
    assert factors.surface_multipliers["deceleration"] == decel
    # scaled_units stays surface-free (section 7.2)
    assert factors.scaled_units == pytest.approx(12.0)


@pytest.mark.parametrize("session_sport", ["tennis", "strength", "other"])
@pytest.mark.parametrize("surface", list(TABLE))
def test_surface_never_applies_to_a_non_tennis_entry(
    kb: KnowledgeBase, session_sport: str, surface: str
) -> None:
    # A running entry (impact on calves, knee, ankle_foot, foot, shin) is not modified on any
    # surface even inside a tennis session: easy run 10 min x 0.8 = 8; KB 0.5.0 shares the old
    # ankle_foot impact 0.6 as ankle_foot 0.2 -> 8 x 0.2 = 1.6 and foot 0.4 -> 8 x 0.4 = 3.2.
    run = make_activity(
        name_raw="jog", canonical_id="easy_run", kind="conditioning", duration_min=10,
        intensity="moderate",
    )  # fmt: skip
    plain = _regional(kb, [run], None, sport=session_sport)
    result = _regional(kb, [run], surface, sport=session_sport)
    assert _value(result, "ankle_foot", "impact") == pytest.approx(1.6)
    assert _value(result, "foot", "impact") == pytest.approx(3.2)
    assert result.exposures == plain.exposures
    factors = result.activity_factors[0]
    assert factors.surface is None and factors.surface_multipliers is None
    assert factors.dominant_side_share is None


@pytest.mark.parametrize("surface", list(TABLE))
def test_every_surface_value_against_the_table_for_every_load_type(
    kb: KnowledgeBase, surface: str
) -> None:
    """For each exposure of a footwork + serve + squat session, value(surface) equals
    value(no surface) x the hand-written multiplier of its load type for the tennis
    contributions, and is unchanged for the strength contribution."""
    impact, decel = TABLE[surface]
    expected_multiplier = {"impact": impact, "deceleration": decel}
    base = _regional(kb, [FOOTWORK, SERVES_100, SQUAT])
    moved = _regional(kb, [FOOTWORK, SERVES_100, SQUAT], surface)
    assert [(e.region_id, e.load_type) for e in moved.exposures] == [
        (e.region_id, e.load_type) for e in base.exposures
    ]
    for before, after in zip(base.exposures, moved.exposures, strict=True):
        for c_before, c_after in zip(before.contributions, after.contributions, strict=True):
            assert c_before.activity_index == c_after.activity_index
            tennis = c_before.canonical_id != "back_squat"
            m = expected_multiplier.get(before.load_type, 1.0) if tennis else 1.0
            assert c_after.value == pytest.approx(c_before.value * m)
        assert after.confidence == pytest.approx(before.confidence)  # 7.4: unchanged
    # the serve's knee impact is lower-limb ground contact: 15 x 0.4 x m
    assert _value(moved, "knee", "impact") == pytest.approx(15 * 0.4 * impact)
    # upper limb is untouched on every surface
    for region in UPPER:
        assert moved.region_totals[region] == base.region_totals[region]
    assert moved.serve_count == base.serve_count == 100


def test_regional_output_is_identical_across_fresh_kb_loads(kb: KnowledgeBase) -> None:
    """Same input + same KB + same engine = byte-identical JSON (AC4.1), also when the KB is
    loaded again from disk."""
    fresh = load_knowledge_base()
    # the shipped version is whatever knowledge_base/version.yaml says (reloaded from disk here),
    # not a literal that breaks on every KB bump; it must still be a well-formed semver
    assert fresh.version == kb.version
    assert re.fullmatch(r"\d+\.\d+\.\d+", kb.version), kb.version
    for surface in [None, *TABLE]:
        a = _regional(kb, [FOOTWORK, SERVES_100, RALLY, SQUAT], surface)
        b = _regional(fresh, [FOOTWORK, SERVES_100, RALLY, SQUAT], surface)
        assert a.model_dump_json() == b.model_dump_json()
        assert a.kb_version == kb.version


# === section 6.1: rows from KB 0.1.0 / engine 0.2.4 are stale ================================


@pytest.mark.parametrize(
    ("kb_version", "engine_version", "stale"),
    [
        ("0.1.0", "0.3.0", True),  # KB 0.1.0 -> 0.2.0
        ("0.2.0", "0.2.4", True),  # engine 0.2.4 -> 0.3.0
        ("0.1.0", "0.2.4", True),
        ("0.2.0", "0.3.0", True),  # engine 0.3.0 -> 0.3.1 (surface_adjusted, output shape)
        ("0.2.0", "0.3.1", True),  # engine 0.3.1 -> 0.3.2 (baseline rule, new fields)
        ("0.2.0", "0.3.2", True),  # KB 0.2.0 -> 0.3.0 (dominant_side_share values)
        ("0.3.0", "0.3.2", True),  # engine 0.3.2 -> 0.4.0 (Phase 6 outputs, version policy)
        ("0.3.0", "0.4.0", True),  # engine 0.4.0 -> 0.5.0 (WHOOP/Garmin additions, policy)
        ("0.3.0", "0.5.0", True),  # KB 0.3.0 -> 0.4.0 (Phase 7 multi-sport entries, patterns)
        ("0.4.0", "0.5.0", True),  # KB 0.4.0 -> 0.5.0 (region coverage) and engine -> 0.5.1
        ("0.4.0", "0.5.1", True),  # KB 0.4.0 -> 0.5.0 alone
        ("0.5.0", "0.5.0", True),  # engine 0.5.0 -> 0.5.1 alone (upper_arm, hand in the split)
        ("0.5.0", "0.5.1", True),  # KB 0.5.0 -> 0.6.0 (structures) and engine -> 0.6.0
        ("0.5.0", "0.6.0", True),  # KB 0.5.0 -> 0.6.0 alone
        ("0.6.0", "0.5.1", True),  # engine 0.5.1 -> 0.6.0 alone (per-structure estimates)
        ("0.6.0", "0.6.0", True),  # engine 0.6.0 -> 0.7.0 (AI-estimate fields, output shape)
        ("0.6.0", "0.7.0", True),  # KB 0.6.0 -> 0.7.0 (sets, sites) and engine -> 0.8.0
        ("0.7.0", "0.7.0", True),  # engine 0.7.0 -> 0.8.0 alone (skip rule, new blocks)
        ("0.6.0", "0.8.0", True),  # KB 0.6.0 -> 0.7.0 alone (strength entries in sets)
        ("0.7.0", "0.8.0", False),
    ],
)
def test_rows_from_before_kb_0_2_0_or_engine_0_3_0_are_stale(
    kb: KnowledgeBase, kb_version: str, engine_version: str, stale: bool
) -> None:
    assert (kb.version, ENGINE_VERSION) == ("0.7.0", "0.8.0")
    assert is_stale(kb_version, engine_version, kb.version, ENGINE_VERSION) is stale


def test_row_stamped_with_the_shipped_versions_is_never_stale(kb: KnowledgeBase) -> None:
    """Bump-proof companion to the table above: whatever version.yaml and ENGINE_VERSION say,
    a row written by exactly those is fresh, and a row from any strictly older KB is stale."""
    assert is_stale(kb.version, ENGINE_VERSION, kb.version, ENGINE_VERSION) is False
    assert is_stale("0.3.0", ENGINE_VERSION, kb.version, ENGINE_VERSION) is True


# === section 8: side split under float noise ===================================================


def test_side_split_identity_and_bounds_hold_over_many_noisy_contributions() -> None:
    rng = random.Random(20261010)
    shares = (0.5, 0.7, 0.75, 0.8, 0.85, 0.9, 1.0, None)
    parts = [
        SidePart(
            value=rng.uniform(1e-6, 50.0),
            share=rng.choice(shares),
            confidence=rng.choice((0.3, 0.6, 0.75, 1.0)),
        )
        for _ in range(2000)
    ]
    split = side_split(parts, Handedness.LEFT)
    assert split is not None
    total = sum(p.value for p in parts)
    assert split.dominant + split.non_dominant + split.unsplit == pytest.approx(total, rel=1e-12)
    assert split.unsplit == pytest.approx(sum(p.value for p in parts if p.share is None))
    assert 50.0 <= split.dominant_pct <= 100.0
    assert 0.0 <= split.confidence <= 1.0
    assert split.dominant_side is Handedness.LEFT


def test_share_one_and_confidence_one_never_exceed_100_pct_or_1_0() -> None:
    """Section 8.3 clamp: many tiny contributions with s = 1.0 and confidence 1.0 must give
    exactly 100 % and confidence <= 1.0 (float noise only), and non_dominant exactly 0."""
    rng = random.Random(5)
    parts = [SidePart(rng.uniform(0.01, 0.3), 1.0, 1.0) for _ in range(997)]
    split = side_split(parts, Handedness.RIGHT)
    assert split is not None
    assert split.non_dominant == 0.0
    assert split.dominant_pct == 100.0
    assert split.confidence <= 1.0 and split.confidence == pytest.approx(1.0)
    # s = 0.7 with confidence 1.0 everywhere: confidence still <= 1.0
    noisy = [SidePart(0.1, 0.7, 1.0) for _ in range(1000)]
    split = side_split(noisy, Handedness.RIGHT)
    assert split is not None
    assert split.confidence <= 1.0
    assert split.dominant_pct == pytest.approx(70.0)


def test_session_split_from_many_short_rally_activities_keeps_the_identity(
    kb: KnowledgeBase,
) -> None:
    # 39 rally bursts of 0.1 min plus overhead presses (unsplit): 40 activities, the maximum.
    bursts = [{**RALLY, "duration_min": 0.1} for _ in range(39)]
    regional = _regional(kb, [*bursts, OHP])
    splits = side_split_for_session(regional, Handedness.RIGHT)
    assert sorted(splits) == list(UPPER)
    for region, split in splits.items():
        assert split.dominant + split.non_dominant + split.unsplit == pytest.approx(
            regional.region_totals[region], rel=1e-12
        )
        assert split.dominant_pct == pytest.approx(75.0)  # rally share 0.75 only
        assert split.dominant_pct <= 100.0 and split.confidence <= 1.0
    # shoulder: rally 39 x 0.1 x (0.4 + 0.6) = 3.9 (0.75 / 0.25); ohp 7.5 x 1.8 = 13.5 unsplit
    assert splits["shoulder"].unsplit == pytest.approx(13.5)
    assert splits["shoulder"].dominant == pytest.approx(2.925)
    assert splits["shoulder"].non_dominant == pytest.approx(0.975)


def test_weekly_regions_with_only_unsplit_contributions_have_a_null_split(
    kb: KnowledgeBase,
) -> None:
    """Strength and band work load every upper-limb region but carry no share: with
    handedness given, every split is null and the explain map is empty (section 8.3)."""
    week = [_input(kb, 1, MONDAY, [OHP, BANDS, PULL_UP]), _input(kb, 2, MONDAY, [FOOTWORK])]
    summary = _week(kb, week, handedness=Handedness.RIGHT)
    for region in UPPER:
        r = _region(summary, region)
        assert r.total > 0 and r.side_split is None
    assert all(r.side_split is None for r in summary.regions)
    assert side_split_for_session(week[0].regional, Handedness.RIGHT) == {}


def test_weekly_split_mixes_a_split_region_and_an_unsplit_only_region(kb: KnowledgeBase) -> None:
    # Serves (s 0.9) load shoulder/elbow/forearm; bands load only the shoulder (unsplit).
    summary = _week(kb, [_input(kb, 1, MONDAY, [SERVES_100, BANDS])], handedness=Handedness.LEFT)
    shoulder = _region(summary, "shoulder").side_split
    # shoulder: serve 48 (dominant 43.2, non 4.8) + bands 3 x 0.6 = 1.8 unsplit
    assert shoulder is not None
    assert (shoulder.dominant, shoulder.non_dominant, shoulder.unsplit) == (
        pytest.approx(43.2),
        pytest.approx(4.8),
        pytest.approx(1.8),
    )
    assert shoulder.dominant_pct == pytest.approx(90.0)
    # upper_back (bands) is not an upper-limb region: never split
    assert _region(summary, "upper_back").side_split is None


# === section 9: serve counts with odd units =====================================================


def _match(count: int | None, unit: str | None, **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"duration_min": 60, **kw}
    return make_activity(
        name_raw="match", canonical_id="tennis_match", kind="match", count=count,
        count_unit=unit, **base,
    )  # fmt: skip


@pytest.mark.parametrize(
    ("unit", "counted"),
    [
        ("SERVES", True),
        (" serve ", True),
        ("Serves.", True),  # punctuation is stripped by normalize_alias
        ("serve(s)", False),  # normalises to "serve s"
        ("first serves", False),  # not exactly serve/serves
        ("games", False),
        ("points", False),
    ],
)
def test_match_count_unit_is_normalised_before_counting(
    kb: KnowledgeBase, unit: str, counted: bool
) -> None:
    assert _regional(kb, [_match(37, unit)]).serve_count == (37 if counted else 0)


@pytest.mark.parametrize("unit", ["SERVES", "balls", "reps", "x", "games"])
def test_serve_practice_counts_whatever_the_unit(kb: KnowledgeBase, unit: str) -> None:
    assert _regional(kb, [{**SERVES_100, "count": 12, "count_unit": unit}]).serve_count == 12


def test_count_none_counts_nothing(kb: KnowledgeBase) -> None:
    result = _regional(kb, [_match(None, None), {**SERVES_100, "count": None, "count_unit": None}])
    assert result.serve_count == 0
    assert result.serve_confidence is None and result.serve_source is None


@pytest.mark.parametrize(
    "canonical_id",
    [
        "tennis_overhead_drill",
        "tennis_mini_tennis",
        "tennis_point_play",
        "tennis_return_drill",
        "tennis_volley_drill",
        "tennis_groundstroke_rally",
        None,  # unmapped "serves" text: no canonical id, never counted
    ],
)
def test_only_serve_practice_and_match_count_serves(
    kb: KnowledgeBase, canonical_id: str | None
) -> None:
    activity = make_activity(
        name_raw="serves", canonical_id=canonical_id, count=50, count_unit="serves"
    )
    assert serves_of(ParsedActivity.model_validate(activity)) == 0
    assert _regional(kb, [activity]).serve_count == 0


def test_serves_count_in_a_non_tennis_session_and_with_an_unknown_kb_id(kb: KnowledgeBase) -> None:
    # Serve practice logged in an "other" session still counts (the id decides, section 9.1).
    assert _regional(kb, [SERVES_100], sport="other").serve_count == 100
    # Counted even when unmapped (missing_quantity) and regardless of the surface.
    match = _match(40, "serves", duration_min=None)
    result = _regional(kb, [match], "grass")
    assert result.serve_count == 40
    assert [u.reason_code for u in result.unmapped] == ["missing_quantity"]


# === section 6.9: regions that dropped to zero ===================================================


def test_previous_week_boundaries_decide_which_regions_drop_to_zero(kb: KnowledgeBase) -> None:
    """Only a positive total in `start-7 .. start-1` lists a zero region: a serve session on
    Sunday start-1 does, the same session on start-8 (two weeks back) does not."""
    current = [_input(kb, 1, MONDAY, [FOOTWORK])]
    on_sunday = _week(kb, current, [_input(kb, 2, MONDAY - D(days=1), [SERVES_100])])
    assert {"elbow", "forearm_wrist", "shoulder"} <= set(_ids(on_sunday))
    assert _region(on_sunday, "shoulder").total == 0.0

    on_start_minus_7 = _week(kb, current, [_input(kb, 2, MONDAY - D(days=7), [SERVES_100])])
    assert "shoulder" in _ids(on_start_minus_7)

    # start-8 is in the week before the previous one; the previous week is still logged (a
    # footwork session on start-3) but has no upper-limb load.
    history = [
        _input(kb, 2, MONDAY - D(days=8), [SERVES_100]),
        _input(kb, 3, MONDAY - D(days=3), [FOOTWORK]),
    ]
    two_weeks = _week(kb, current, history)
    assert not set(UPPER) & set(_ids(two_weeks))
    assert all(r.total > 0 for r in two_weeks.regions)


def test_regions_only_older_than_the_previous_week_are_never_listed(kb: KnowledgeBase) -> None:
    # weeks -2, -3, -4 carry overhead press (upper_back, trunk_obliques); the previous week
    # carries footwork only; this week is empty.
    history = [
        _input(kb, 2, MONDAY - D(days=7), [FOOTWORK]),
        _input(kb, 3, MONDAY - D(days=14), [OHP]),
        _input(kb, 4, MONDAY - D(days=21), [OHP]),
        _input(kb, 5, MONDAY - D(days=28), [OHP]),
    ]
    summary = _week(kb, [], history, Handedness.RIGHT)
    footwork_regions = sorted(_regional(kb, [FOOTWORK]).region_totals)
    assert _ids(summary) == footwork_regions
    assert "upper_back" not in _ids(summary) and "shoulder" not in _ids(summary)


def test_a_previous_week_without_session_rpe_load_still_lists_dropped_regions(
    kb: KnowledgeBase,
) -> None:
    """The previous week's region totals come from exposures, not the session-RPE load."""
    history = [_input(kb, 2, MONDAY - D(days=4), [SERVES_100], load=None)]
    summary = _week(kb, [_input(kb, 1, MONDAY, [FOOTWORK])], history)
    shoulder = _region(summary, "shoulder")
    assert shoulder.total == 0.0
    assert shoulder.change_vs_previous_week_pct == -100.0
    assert shoulder.change_vs_4_week_average_pct == -100.0
    # the week-level delta has a 0 baseline (no RPE load): null, not -100
    assert summary.change_vs_previous_week_pct is None


def test_a_region_loaded_this_week_and_last_week_is_listed_once(kb: KnowledgeBase) -> None:
    history = [_input(kb, 2, MONDAY - D(days=7), [FOOTWORK, SERVES_100])]
    summary = _week(kb, [_input(kb, 1, MONDAY, [FOOTWORK])], history)
    ids = _ids(summary)
    assert len(ids) == len(set(ids))
    # quadriceps comes from footwork in both weeks: positive, not a zero entry
    assert _region(summary, "quadriceps").total > 0
    # knee: footwork deceleration 12 x 0.6 = 7.2 now; previously 7.2 + serve 15 x (0.4 + 0.4)
    # = 7.2 + 12 = 19.2 -> (7.2 - 19.2) / 19.2 x 100 = -62.5
    assert _region(summary, "knee").change_vs_previous_week_pct == pytest.approx(-62.5)


def test_dropped_region_four_week_delta_uses_all_logged_baseline_weeks(kb: KnowledgeBase) -> None:
    # shoulder from serves: 48 in the previous week, 48 in week -3; weeks -2 and -4 logged
    # without shoulder load -> 4-week mean (48 + 0 + 48 + 0) / 4 = 24 -> 0 vs 24 = -100.
    history = [
        _input(kb, 2, MONDAY - D(days=7), [SERVES_100]),
        _input(kb, 3, MONDAY - D(days=14), [FOOTWORK]),
        _input(kb, 4, MONDAY - D(days=21), [SERVES_100]),
        _input(kb, 5, MONDAY - D(days=28), [FOOTWORK]),
    ]
    shoulder = _region(_week(kb, [], history), "shoulder")
    assert shoulder.total == 0.0
    assert shoulder.change_vs_4_week_average_pct == -100.0
    assert shoulder.by_load_type == {} and shoulder.top_contributors == []


# === no risk-like keys or wording in the 0.3.0 weekly JSON ========================================

FORBIDDEN_KEY = re.compile(
    r"(?:^|_)(?:risk\w*|acwr|ratio|imbalance\w*|overload\w*|asymmetr\w*|injur\w*|"
    r"predict\w*|danger\w*|safe\w*|unsafe|warning\w*)(?:_|$)",
    re.IGNORECASE,
)


def test_weekly_summary_json_has_no_risk_acwr_imbalance_or_overload_keys(
    kb: KnowledgeBase,
) -> None:
    week = [
        _input(kb, 1, MONDAY, [SERVES_100, RALLY, OHP], surface="clay"),
        _input(kb, 2, MONDAY + D(days=2), [_match(30, "serves"), FOOTWORK], surface="grass"),
    ]
    history = [
        _input(kb, 3, MONDAY - D(days=7), [SERVES_100, PULL_UP, SQUAT, NORDIC]),
        _input(kb, 4, MONDAY - D(days=20), [SERVES_100]),
    ]
    summary = _week(kb, week, history, Handedness.RIGHT)
    body = summary.model_dump(mode="json")
    # the 0.3.0 shapes are all present in this fixture
    assert body["serves"]["total"] == 130
    assert any(r["side_split"] is not None for r in body["regions"])
    assert [r["region_id"] for r in body["regions"] if r["total"] == 0.0] == ["hamstrings"]
    keys: set[str] = set()
    collect_keys(body, keys)
    assert {k for k in keys if FORBIDDEN_KEY.search(k)} == set()
    strings: list[tuple[str, str]] = []
    collect_strings(body, strings)
    for path, value in strings:
        assert find_violations(value) == [], (path, value)
