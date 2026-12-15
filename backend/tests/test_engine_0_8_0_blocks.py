"""Engine 0.8.0 / KB 0.7.0: the `sets` base unit, session types and hard days, the weekly
strength dose, the muscle view and the site counts (docs/LOAD_MODEL.md sections 4, 6.17, 6.18,
15 and 16). Expected values are hand-computed in the comments.
"""

import datetime as dt
import shutil
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
import yaml

from app.knowledge.loader import DEFAULT_KB_DIR, KnowledgeBaseError, load_knowledge_base
from app.knowledge.models import KnowledgeBase
from app.load_engine.aggregate import regional_reference
from app.load_engine.ai_profile import UNIT_SCALE, UNIT_SCALE_ORDER
from app.load_engine.logged import HARD_EFFORT_RPE, LoggedSession, is_hard
from app.load_engine.muscle_view import (
    muscle_reference,
    session_muscle_view,
    weekly_muscle_view,
)
from app.load_engine.regional import base_units_for, compute_regional_exposure, stated_base_unit
from app.load_engine.session_types import by_session_type, hard_days, session_type_shares
from app.load_engine.sites import weekly_sites
from app.load_engine.strength_dose import volume_load_kg, weekly_strength
from app.load_engine.structures import session_structures
from app.load_engine.tennis_counts import SERVES_ESTIMATE_NOTE, weekly_tennis_counts
from app.schemas.common import Source, Sport, Surface
from app.schemas.load import (
    Contribution,
    RegionalLoadResult,
    RegionExposure,
    SessionLoadInput,
)
from app.schemas.parsed_session import ParsedActivity, ParsedSession
from tests.conftest import make_session

MONDAY = dt.date(2026, 10, 5)
D = dt.timedelta


def act(**fields: Any) -> ParsedActivity:
    base: dict[str, Any] = {"name_raw": "x", "kind": "sport_drill", "confidence": 0.8}
    base.update(fields)
    return ParsedActivity.model_validate(base)


def lift(canonical_id: str | None, sets: int, reps: int, kg: float | None = None, **f: Any) -> Any:
    return act(
        name_raw=f.pop("name_raw", canonical_id or "lift"),
        canonical_id=canonical_id,
        kind="strength",
        sets=sets,
        reps=reps,
        load_kg=kg,
        **f,
    )


def logged(day: dt.date, activities: list[ParsedActivity], **fields: Any) -> LoggedSession:
    return LoggedSession(
        session_date=day, sport=fields.pop("sport", Sport.TENNIS), activities=activities, **fields
    )


# --- E7: the `sets` base unit -------------------------------------------------------------------


def test_every_strength_entry_is_on_sets_with_ten_times_the_old_scale(kb: KnowledgeBase) -> None:
    old_per_rep = {
        "back_squat": 0.3,
        "trap_bar_deadlift": 0.3,
        "romanian_deadlift": 0.3,
        "bulgarian_split_squat": 0.3,
        "bench_press": 0.25,
        "overhead_press": 0.25,
        "pull_up": 0.3,
        "pallof_press": 0.1,
        "nordic_curl": 0.5,
        "copenhagen_plank": 0.3,
    }
    for activity_id, per_rep in old_per_rep.items():
        entry = kb.activities[activity_id]
        assert entry.base_unit == "sets", activity_id
        assert entry.unit_scale == pytest.approx(per_rep * 10), activity_id
    assert not [a.id for a in kb.activities.values() if a.base_unit == "reps"]


def test_base_units_for_sets_needs_only_the_sets() -> None:
    squat = lift("back_squat", 4, 5, 100.0)
    assert base_units_for(squat, "sets") == 4.0
    assert base_units_for(squat, "reps") == 20.0
    assert base_units_for(act(duration_min=10), "sets") is None
    # An activity outside the table keeps `reps`: `sets` is never chosen for it.
    assert stated_base_unit(squat) == "reps"


def _squat_quadriceps(kb: KnowledgeBase, sets: int, reps: int) -> float:
    session = ParsedSession.model_validate(
        make_session(
            [
                {
                    "name_raw": "squats",
                    "canonical_id": "back_squat",
                    "kind": "strength",
                    "sets": sets,
                    "reps": reps,
                    "intensity": "moderate",
                    "confidence": 0.8,
                }
            ],
            sport="strength",
        )
    )
    result = compute_regional_exposure(session, kb)
    (factors,) = result.activity_factors
    assert factors.base_unit == "sets"
    assert factors.base_units == sets
    return next(
        e.value
        for e in result.exposures
        if e.region_id == "quadriceps" and e.load_type == "muscular"
    )


def test_a_set_of_ten_is_unchanged_and_reps_no_longer_scale_the_estimate(
    kb: KnowledgeBase,
) -> None:
    # 3 sets x 3.0 (unit_scale) x 1.0 (moderate) x 1.0 (quadriceps muscular) = 9.0 AU.
    # Before KB 0.7.0: 3 x 10 reps x 0.3 = 9.0 AU: the same.
    assert _squat_quadriceps(kb, 3, 10) == pytest.approx(9.0)
    # 4 sets of 5: 4 x 3.0 = 12.0 AU (it was 20 reps x 0.3 = 6.0 AU).
    assert _squat_quadriceps(kb, 4, 5) == pytest.approx(12.0)
    assert _squat_quadriceps(kb, 4, 20) == pytest.approx(12.0)


def test_estimator_unit_scale_table_has_a_sets_row_ten_times_the_reps_row() -> None:
    assert list(UNIT_SCALE) == ["minutes", "reps", "sets", "count"]
    for name in UNIT_SCALE_ORDER:
        assert UNIT_SCALE["sets"][name] == pytest.approx(UNIT_SCALE["reps"][name] * 10)
    assert UNIT_SCALE["sets"] == {"very_low": 1.0, "low": 2.0, "standard": 3.0, "high": 5.0}


# --- E4: session types and hard days ------------------------------------------------------------


def test_session_type_shares_by_minutes_else_equal_parts() -> None:
    by_minutes = logged(MONDAY, [act(duration_min=40), act(kind="strength", duration_min=20)])
    assert session_type_shares(by_minutes) == pytest.approx({"court": 2 / 3, "gym": 1 / 3})
    # One activity without minutes: equal parts for all of them.
    equal = logged(MONDAY, [act(kind="match"), act(kind="conditioning", duration_min=10)])
    assert session_type_shares(equal) == pytest.approx({"match": 0.5, "conditioning": 0.5})
    assert session_type_shares(logged(MONDAY, [])) == {"other": 1.0}


def test_by_session_type_shares_load_minutes_and_counts() -> None:
    sessions = [
        # A: 300 AU, 60 min; court 40 of 60 min, gym 20 of 60 min.
        logged(
            MONDAY,
            [act(duration_min=40), act(kind="strength", duration_min=20)],
            duration_min=60,
            session_rpe=5,
            session_rpe_load=300.0,
        ),
        # B: 100 AU, 50 min; the match has no minutes -> equal parts.
        logged(
            MONDAY + D(days=1),
            [act(kind="match"), act(kind="conditioning", duration_min=10)],
            duration_min=50,
            session_rpe=2,
            session_rpe_load=100.0,
        ),
        # C: no load and no session duration; its own 15 minutes of mobility count.
        logged(MONDAY + D(days=2), [act(kind="mobility", duration_min=15)]),
        # D: no activities at all -> other.
        logged(MONDAY + D(days=3), [], duration_min=30, session_rpe_load=80.0),
    ]
    rows = {row.type: row for row in by_session_type(sessions)}
    assert list(rows) == ["court", "match", "gym", "conditioning", "other"]
    assert (rows["court"].session_rpe_load, rows["court"].minutes, rows["court"].sessions) == (
        pytest.approx(200.0),  # 300 x 40/60
        pytest.approx(40.0),  # 60 x 40/60
        1,
    )
    assert (rows["gym"].session_rpe_load, rows["gym"].minutes, rows["gym"].sessions) == (
        pytest.approx(100.0),
        pytest.approx(20.0),
        1,
    )
    assert (rows["match"].session_rpe_load, rows["match"].minutes) == (50.0, 25.0)
    assert (rows["conditioning"].session_rpe_load, rows["conditioning"].minutes) == (50.0, 25.0)
    assert (rows["other"].session_rpe_load, rows["other"].minutes, rows["other"].sessions) == (
        80.0,
        45.0,  # 15 (C's own minutes) + 30 (D)
        2,
    )
    assert sum(row.session_rpe_load for row in rows.values()) == pytest.approx(480.0)
    assert [row.sessions for row in by_session_type([])] == [0, 0, 0, 0, 0]


def test_hard_days_counts_days_with_a_session_rated_seven_or_more() -> None:
    sessions = [
        logged(MONDAY, [], session_rpe=7),
        logged(MONDAY, [], session_rpe=8),  # same day: still one day
        logged(MONDAY + D(days=1), [], session_rpe=6.5),
        logged(MONDAY + D(days=2), []),  # no rating
        logged(MONDAY + D(days=3), [], session_rpe=9),
    ]
    assert HARD_EFFORT_RPE == 7.0
    assert hard_days(sessions) == 2
    assert hard_days([]) == 0


def test_is_hard_uses_the_first_rating_that_exists() -> None:
    assert is_hard(act(intensity="high"), None)
    assert is_hard(act(intensity="very_high"), 2)
    assert not is_hard(act(intensity="moderate"), 9)  # the activity's own rating wins
    assert is_hard(act(rpe=7), 3)
    assert not is_hard(act(rpe=6.5), 9)
    assert is_hard(act(), 7)
    assert not is_hard(act(), 6)
    assert not is_hard(act(), None)


# --- E7: weekly strength dose -------------------------------------------------------------------


def test_weekly_strength_per_lift_with_the_week_before(kb: KnowledgeBase) -> None:
    week = [
        logged(
            MONDAY,
            [
                lift("back_squat", 4, 5, 100.0, rpe=8),  # 2000 kg, hard: 4 sets
                lift(None, 3, 8, name_raw="Landmine press", intensity="high"),  # no kg, hard
                act(kind="strength", canonical_id="pallof_press", duration_min=5),  # no sets
                act(duration_min=30),  # not strength: ignored
            ],
            session_rpe=5,
        ),
        logged(MONDAY + D(days=2), [lift("back_squat", 3, 10, 60.0)], session_rpe=5),  # 1800 kg
    ]
    previous = [
        logged(
            MONDAY - D(days=6),
            [lift("back_squat", 2, 5, 90.0), lift("romanian_deadlift", 3, 8, 70.0)],
            session_rpe=7,  # no own rating: the session's 7 makes both hard
        )
    ]
    assert volume_load_kg(4, 5, 100.0) == 2000.0
    result = weekly_strength(week, previous, kb)
    by_id = {(row.canonical_id or row.name): row for row in result.lifts}

    squat = by_id["back_squat"]
    assert squat.name == "Back squat"
    assert (squat.sets, squat.reps, squat.heaviest_kg) == (7, 50, 100.0)  # 4+3; 20+30
    assert squat.volume_load_kg == pytest.approx(3800.0)  # 4x5x100 + 3x10x60
    assert squat.hard_sets == 4  # the 3x10 has no rating and the session was a 5
    assert (squat.entries, squat.entries_without_volume) == (2, 0)
    assert squat.previous_week is not None
    assert squat.previous_week.model_dump() == {
        "sets": 2,
        "reps": 10,
        "heaviest_kg": 90.0,
        "volume_load_kg": 900.0,
        "hard_sets": 2,
        "entries": 1,
        "entries_without_volume": 0,
    }

    press = by_id["Landmine press"]
    assert press.canonical_id is None
    assert (press.sets, press.reps, press.heaviest_kg, press.volume_load_kg) == (3, 24, None, 0.0)
    assert (press.hard_sets, press.entries_without_volume) == (3, 1)
    assert press.previous_week is not None and press.previous_week.sets == 0

    pallof = by_id["pallof_press"]
    assert (pallof.sets, pallof.reps, pallof.entries, pallof.entries_without_volume) == (0, 0, 1, 1)

    # Logged last week only: listed with zeros this week.
    rdl = by_id["romanian_deadlift"]
    assert (rdl.sets, rdl.volume_load_kg, rdl.entries) == (0, 0.0, 0)
    assert rdl.previous_week is not None
    assert rdl.previous_week.volume_load_kg == pytest.approx(1680.0)  # 3x8x70
    assert rdl.previous_week.hard_sets == 3

    # Order: volume load desc, then sets desc, then name.
    assert [row.canonical_id or row.name for row in result.lifts] == [
        "back_squat",
        "Landmine press",
        "pallof_press",
        "romanian_deadlift",
    ]
    assert (result.sets, result.volume_load_kg, result.hard_sets) == (10, 3800.0, 7)
    assert result.previous_week_logged is True
    assert result.previous_week_sets == 5
    assert result.previous_week_volume_load_kg == pytest.approx(2580.0)
    assert result.previous_week_hard_sets == 5
    assert (result.unit, result.label, result.hard_effort_from) == ("kg", "Reported", 7.0)


def test_weekly_strength_without_a_logged_previous_week(kb: KnowledgeBase) -> None:
    result = weekly_strength([logged(MONDAY, [lift("bench_press", 3, 8, 50.0)])], None, kb)
    (row,) = result.lifts
    assert row.previous_week is None
    assert result.previous_week_logged is False
    assert result.previous_week_sets is None
    assert result.previous_week_volume_load_kg is None
    assert row.volume_load_kg == pytest.approx(1200.0)
    empty = weekly_strength([], None, kb)
    assert (empty.lifts, empty.sets, empty.volume_load_kg) == ([], 0, 0.0)


def test_unknown_lifts_are_grouped_by_their_normalised_name(kb: KnowledgeBase) -> None:
    week = [
        logged(
            MONDAY,
            [
                lift(None, 2, 10, 20.0, name_raw="Cable Row"),
                lift(None, 1, 10, 25.0, name_raw="cable row!"),
            ],
        )
    ]
    (row,) = weekly_strength(week, None, kb).lifts
    assert (row.name, row.sets, row.heaviest_kg) == ("Cable Row", 3, 25.0)
    assert row.volume_load_kg == pytest.approx(650.0)  # 2x10x20 + 1x10x25


# --- E5: muscle view ----------------------------------------------------------------------------


def _exposure(region: str, load_type: str, value: float, confidence: float) -> RegionExposure:
    return RegionExposure(
        region_id=region,
        load_type=load_type,
        value=value,
        confidence=confidence,
        contributions=[Contribution(activity_index=0, canonical_id="hand_drill", value=value)],
    )


def _raw(n: int, day: dt.date, exposures: list[RegionExposure], **fields: Any) -> SessionLoadInput:
    totals: dict[str, float] = {}
    for exposure in exposures:
        totals[exposure.region_id] = totals.get(exposure.region_id, 0.0) + exposure.value
    return SessionLoadInput(
        session_id=UUID(int=n),
        session_date=day,
        sport=Sport.TENNIS,
        session_rpe_load=100.0,
        regional=RegionalLoadResult(
            kb_version="t", exposures=exposures, region_totals=totals, unmapped=[]
        ),
        confidence=0.5,
        source=fields.get("source", Source.REPORTED),
        stale=False,
    )


def test_weekly_muscle_view_reads_muscular_exposure_only(kb: KnowledgeBase) -> None:
    week = [
        _raw(
            1,
            MONDAY,
            [
                _exposure("quadriceps", "muscular", 10.0, 0.5),
                _exposure("quadriceps", "joint", 30.0, 0.5),  # not muscular: left out
                _exposure("knee", "tendon", 50.0, 0.5),  # no muscular exposure: not listed
                _exposure("whole_body", "muscular", 5.0, 0.5),  # never part of the view
                _exposure("calves", "muscular", 4.0, 0.8),
            ],
        ),
        _raw(
            2,
            MONDAY + D(days=2),
            [_exposure("quadriceps", "muscular", 6.0, 1.0)],
            source=Source.AI_ESTIMATED,
        ),
    ]
    history = [
        _raw(
            3,
            MONDAY - D(days=7),
            [
                _exposure("hamstrings", "muscular", 25.0, 0.5),
                _exposure("knee", "tendon", 100.0, 0.5),
            ],
        ),
        _raw(4, MONDAY - D(days=42), [_exposure("calves", "muscular", 99.0, 0.5)]),  # too old
    ]
    view = weekly_muscle_view(week, history, MONDAY, kb)
    assert view.load_type == "muscular"
    assert [(r.region_id, r.value) for r in view.regions] == [("quadriceps", 16.0), ("calves", 4.0)]
    quads = view.regions[0]
    assert quads.name == kb.body_regions["quadriceps"].name
    assert quads.confidence == pytest.approx(0.6875)  # (10 x 0.5 + 6 x 1.0) / 16
    assert quads.sessions == 2
    assert [day.total for day in quads.by_day] == [10.0, 0.0, 6.0, 0.0, 0.0, 0.0, 0.0]
    assert quads.by_day[0].date == MONDAY
    assert view.confidence == pytest.approx(0.71)  # (16 x 0.6875 + 4 x 0.8) / 20
    assert view.source is Source.AI_ESTIMATED  # the least certain of the week's sessions
    assert (view.unit, view.label) == ("AU", "Estimated")

    # Its own reference: the largest muscular region value of the shown week and the logged
    # weeks among the 4 before. Last week's hamstrings 25 sets it; the tendon 100 does not.
    assert view.reference is not None
    assert view.reference.model_dump() == {"weeks": 1, "region": 25.0, "region_day": 25.0}
    assert muscle_reference(week, history, MONDAY) == view.reference
    assert regional_reference(week, history, MONDAY).region == 100.0  # the all-types one differs


def test_muscle_reference_of_the_shown_week_alone_and_of_nothing(kb: KnowledgeBase) -> None:
    week = [
        _raw(1, MONDAY, [_exposure("calves", "muscular", 4.0, 0.8)]),
        _raw(2, MONDAY, [_exposure("calves", "muscular", 3.0, 0.8)]),
        _raw(3, MONDAY + D(days=1), [_exposure("calves", "muscular", 2.0, 0.8)]),
    ]
    reference = muscle_reference(week, [], MONDAY)
    assert reference.model_dump() == {"weeks": 0, "region": 9.0, "region_day": 7.0}
    empty = weekly_muscle_view([], [], MONDAY, kb)
    assert empty.regions == []
    assert empty.confidence is None
    assert empty.source is None
    assert empty.reference is not None and empty.reference.region == 0.0


def test_session_muscle_view_and_structures_marked_for_group_display(kb: KnowledgeBase) -> None:
    session = ParsedSession.model_validate(make_session())  # 5 min side to side, high
    regional = compute_regional_exposure(session, kb)
    reference = muscle_reference([], [], MONDAY)
    view = session_muscle_view(regional, kb, source=Source.REPORTED, reference=reference)
    expected = {
        e.region_id: e.value
        for e in regional.exposures
        if e.load_type == "muscular" and e.region_id != "whole_body"
    }
    assert expected, "the conftest activity has muscular exposure"
    assert {r.region_id: r.value for r in view.regions} == pytest.approx(expected)
    # scaled = 5 x 1.3 x 1.3 = 8.45; quadriceps muscular weight 0.8 -> 6.76 AU.
    assert expected["quadriceps"] == pytest.approx(6.76)
    assert all(r.sessions == 1 and "by_day" not in r.model_dump() for r in view.regions)
    assert view.reference == reference
    assert view.source is Source.REPORTED

    rows = session_structures(regional, kb, source=Source.REPORTED)
    assert rows and all(row.display == "group" for row in rows)
    assert all(row.region_id == kb.structures[row.structure_id].region for row in rows)


# --- E5: sites ----------------------------------------------------------------------------------


def _site_week() -> tuple[list[LoggedSession], list[LoggedSession]]:
    week = [
        logged(
            MONDAY,
            [
                act(
                    canonical_id="tennis_serve_practice",
                    count=80,
                    count_unit="serves",
                    duration_min=20,
                ),
                act(canonical_id="tennis_side_to_side_drill", duration_min=30),
                act(canonical_id="tennis_match", kind="match", duration_min=90),
            ],
            surface=Surface.CLAY,
            session_rpe=6,
            match_scores=["6-4 6-3"],  # 2 sets, no stated match serves -> 80 estimated
        ),
        logged(
            MONDAY + D(days=1),
            [
                lift("back_squat", 4, 5, 100.0),  # hard through the session's 8
                lift("bench_press", 3, 8, 50.0),  # hard, but not a squat or hinge lift
                lift("romanian_deadlift", 3, 8, 70.0, intensity="low"),  # hinge, not hard
            ],
            sport=Sport.STRENGTH,
            session_rpe=8,
        ),
        logged(
            MONDAY + D(days=2),
            [
                act(canonical_id="easy_run", kind="conditioning", duration_min=40),
                act(name_raw="hill bounding", kind="conditioning", duration_min=10),
            ],
            sport=Sport.RUNNING,
            distances_m=[8000.0, 500.0],
        ),
        logged(MONDAY + D(days=3), [act(canonical_id="tennis_footwork_drill", duration_min=15)]),
    ]
    previous = [
        logged(
            MONDAY - D(days=5),
            [
                act(
                    canonical_id="tennis_match",
                    kind="match",
                    duration_min=60,
                    count=50,
                    count_unit="serves",
                )
            ],
            surface=Surface.HARD,
            match_scores=["6-2 6-2"],  # serves stated: no estimate for this session
        )
    ]
    return week, previous


def _facts(sites: list[Any], site_id: str) -> dict[str, tuple[Any, Any, Any, Any]]:
    (site,) = [s for s in sites if s.id == site_id]
    return {f.key: (f.value, f.previous_week_value, f.unit, f.basis) for f in site.facts}


def test_weekly_sites_counts_this_week_and_last(kb: KnowledgeBase) -> None:
    week, previous = _site_week()
    sites = weekly_sites(
        week, previous, kb, profile={"handedness": "right", "backhand": "two_handed"}
    )
    assert [s.id for s in sites] == [
        "shoulder_elbow",
        "wrist",
        "lower_back",
        "hip_groin",
        "knee",
        "shin_foot",
        "achilles_calf",
    ]
    assert sites[0].name == "Shoulder and elbow (racket arm)"
    assert _facts(sites, "shoulder_elbow") == {
        "serves_counted": (80.0, 50.0, "serves", "stated"),
        "match_serves_estimated": (80.0, 0.0, "serves", "estimated"),  # 2 sets x 40
        "serve_overhead_minutes": (20.0, 0.0, "min", "logged"),
    }
    assert _facts(sites, "wrist") == {
        "court_minutes": (155.0, 60.0, "min", "logged"),  # 20 + 30 + 90 + 15
        "backhand": ("two_handed", None, None, "stated"),
        "playing_hand": ("right", None, None, "stated"),
    }
    assert _facts(sites, "lower_back") == {
        "serves_counted": (80.0, 50.0, "serves", "stated"),
        "match_serves_estimated": (80.0, 0.0, "serves", "estimated"),
        "sets_played": (2.0, 2.0, "sets", "stated"),
        "hard_back_strength_sets": (4.0, 0.0, "sets", "logged"),  # the squat's 4 sets only
    }
    assert _facts(sites, "hip_groin") == {
        "match_and_movement_minutes": (135.0, 60.0, "min", "logged"),  # 90 + 30 + 15
    }
    assert _facts(sites, "knee") == {
        "jump_landing_minutes": (20.0, 0.0, "min", "logged"),  # serve practice
        "running_distance": (8500.0, 0.0, "m", "logged"),  # the run + the unknown running item
        "hard_lower_body_strength_sets": (4.0, 0.0, "sets", "logged"),
    }
    assert _facts(sites, "shin_foot") == {
        "running_distance": (8500.0, 0.0, "m", "logged"),
        "court_minutes_hard": (0.0, 60.0, "min", "logged"),  # last week only
        "court_minutes_clay": (140.0, 0.0, "min", "logged"),
        "court_minutes_surface_not_stated": (15.0, 0.0, "min", "logged"),
    }
    (shin,) = [s for s in sites if s.id == "shin_foot"]
    assert [f.label for f in shin.facts][1:] == [
        "Court minutes on hard court",
        "Court minutes on clay",
        "Court minutes (surface not stated)",
    ]
    assert _facts(sites, "achilles_calf") == {
        "running_distance": (8500.0, 0.0, "m", "logged"),
        "footwork_sprint_jump_minutes": (35.0, 0.0, "min", "logged"),  # 20 + 15, once each
    }
    # Plain facts only: nothing but key, label, value, unit, basis and last week's value.
    assert set(sites[0].facts[0].model_dump()) == {
        "key",
        "label",
        "value",
        "unit",
        "basis",
        "previous_week_value",
    }


def test_weekly_sites_omits_what_was_not_logged(kb: KnowledgeBase) -> None:
    week, _previous = _site_week()
    sites = weekly_sites(week, None, kb)  # last week not logged, no profile
    assert all(f.previous_week_value is None for s in sites for f in s.facts)
    assert "court_minutes_hard" not in _facts(sites, "shin_foot")
    assert set(_facts(sites, "wrist")) == {"court_minutes"}  # no profile answers: no text

    # A profile answer alone never makes a site appear.
    only_gym = [logged(MONDAY, [lift("bench_press", 3, 8, 50.0)], sport=Sport.STRENGTH)]
    assert weekly_sites(only_gym, None, kb, profile={"handedness": "left"}) == []
    assert weekly_sites([], None, kb) == []
    # A week with nothing, after a logged week: the facts of last week are still listed.
    after = weekly_sites([], week, kb)
    assert _facts(after, "hip_groin") == {
        "match_and_movement_minutes": (0.0, 135.0, "min", "logged")
    }


def test_site_definitions_are_expert_set_and_validated(kb: KnowledgeBase, tmp_path: Path) -> None:
    raw = yaml.safe_load((DEFAULT_KB_DIR / "sites.yaml").read_text(encoding="utf-8"))
    assert raw["evidence"][0]["type"] == "expert_estimate"
    assert set(kb.sites) == {
        "shoulder_elbow",
        "wrist",
        "lower_back",
        "hip_groin",
        "knee",
        "shin_foot",
        "achilles_calf",
    }

    def broken(change: Any) -> str:
        target = tmp_path / f"kb{len(list(tmp_path.iterdir()))}"
        shutil.copytree(DEFAULT_KB_DIR, target)
        data = yaml.safe_load((target / "sites.yaml").read_text(encoding="utf-8"))
        change(data)
        (target / "sites.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
        with pytest.raises((KnowledgeBaseError, ValueError)) as raised:
            load_knowledge_base(target)
        return str(raised.value)

    def unknown_activity(data: Any) -> None:
        data["sites"][0]["facts"][2]["feeds"][0]["activity_ids"] = ["no_such_activity"]

    def unknown_pattern(data: Any) -> None:
        data["sites"][4]["facts"][0]["feeds"][0]["movement_patterns"] = ["no_such_pattern"]

    def duplicate_site(data: Any) -> None:
        data["sites"].append(data["sites"][0])

    def missing_feeds(data: Any) -> None:
        del data["sites"][0]["facts"][2]["feeds"]

    def feeds_on_a_count(data: Any) -> None:
        data["sites"][0]["facts"][0]["feeds"] = [{"kinds": ["match"]}]

    def empty_selector(data: Any) -> None:
        data["sites"][0]["facts"][2]["feeds"] = [{}]

    def bad_profile_field(data: Any) -> None:
        data["sites"][1]["facts"][1]["profile_field"] = "date_of_birth"

    def bad_basis(data: Any) -> None:
        data["sites"][0]["facts"][0]["basis"] = "measured"

    def no_evidence(data: Any) -> None:
        data["evidence"] = []

    assert "unknown activity 'no_such_activity'" in broken(unknown_activity)
    assert "unknown movement pattern 'no_such_pattern'" in broken(unknown_pattern)
    assert "duplicate site id" in broken(duplicate_site)
    assert "needs feeds" in broken(missing_feeds)
    assert "takes no feeds" in broken(feeds_on_a_count)
    assert "empty selector" in broken(empty_selector)
    assert "profile_field must be one of" in broken(bad_profile_field)
    assert "basis" in broken(bad_basis)
    assert "evidence" in broken(no_evidence)


# --- E8: the serve estimate's wording -----------------------------------------------------------


def test_serve_estimate_keeps_forty_per_set_and_says_what_that_hides() -> None:
    assert SERVES_ESTIMATE_NOTE == (
        "Assumes about 40 serves per set. Counts per set vary a lot between players and are "
        "usually lower in women's matches."
    )
    counts = weekly_tennis_counts([], None)
    assert counts.serves_per_set_assumed == 40
    assert counts.serves_estimate_note == SERVES_ESTIMATE_NOTE
