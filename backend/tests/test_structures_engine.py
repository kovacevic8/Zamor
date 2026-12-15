"""Engine 0.6.0: per-structure estimates (`load_engine/structures.py`, docs/LOAD_MODEL.md
section 13). A region's exposure is shared out between its structures by
`base_share x emphasis`, renormalised over the region; the structures of a region always sum to
the region's total.

The emphasis maths is checked on a small hand-built knowledge base so the expected numbers do
not move when the real one is edited; the conservation invariant runs on the real one.
"""

import datetime as dt
import uuid
from typing import Any

import pytest

from app.knowledge.models import (
    ActivityDefinition,
    Evidence,
    KnowledgeBase,
    MappingConfidence,
    MovementPattern,
    NamedEntry,
    StructureDefinition,
    StructureKind,
)
from app.load_engine import ENGINE_VERSION
from app.load_engine.regional import compute_regional_exposure
from app.load_engine.structures import (
    STRUCTURE_SPLIT_CONFIDENCE,
    activity_emphasis,
    region_amounts,
    session_structures,
    split_region,
    structure_reference,
    structure_shares,
    structure_totals,
    weekly_structures,
)
from app.schemas.common import ActivityKind, Source, Sport
from app.schemas.load import (
    Contribution,
    RegionalLoadResult,
    RegionExposure,
    SessionLoadInput,
    StructureLoad,
)
from app.schemas.parsed_session import ParsedSession
from tests.conftest import make_activity, make_session

MONDAY = dt.date(2026, 10, 5)
NOTE = [Evidence(type="expert_estimate", note="test")]


# --- a hand-built knowledge base ----------------------------------------------------------


def _structure(structure_id: str, region: str, share: float) -> StructureDefinition:
    return StructureDefinition(
        id=structure_id,
        name=structure_id,
        kind=StructureKind.MUSCLE,
        region=region,
        base_share=share,
        share_basis="expert_estimate",
        evidence=NOTE,
    )


def _activity(activity_id: str, patterns: list[str]) -> ActivityDefinition:
    return ActivityDefinition(
        id=activity_id,
        name=activity_id,
        sport=Sport.STRENGTH,
        kind=ActivityKind.STRENGTH,
        base_unit="minutes",
        movement_patterns=patterns,
        regions={"calves": {"muscular": 1.0}},
        mapping_confidence=MappingConfidence.HIGH,
        evidence=NOTE,
    )


def tiny_kb() -> KnowledgeBase:
    """calves: a 0.5, b 0.3, c 0.2; knee: k 1.0. Pattern p1 doubles a; p2 gives a 1.5 and
    halves b; p3 lists nothing. Activity x has p1 and p2, y has p3."""
    patterns = {
        "p1": MovementPattern(
            id="p1", name="p1", structure_emphasis={"a": 2.0}, structure_emphasis_evidence=NOTE
        ),
        "p2": MovementPattern(
            id="p2",
            name="p2",
            structure_emphasis={"a": 1.5, "b": 0.5},
            structure_emphasis_evidence=NOTE,
        ),
        "p3": MovementPattern(id="p3", name="p3"),
    }
    structures = [
        _structure("a", "calves", 0.5),
        _structure("b", "calves", 0.3),
        _structure("c", "calves", 0.2),
        _structure("k", "knee", 1.0),
    ]
    activities = [_activity("x", ["p1", "p2"]), _activity("y", ["p3"])]
    return KnowledgeBase(
        version="9.9.9",
        body_regions={r: NamedEntry(id=r, name=r) for r in ("calves", "knee", "whole_body")},
        load_types={t: NamedEntry(id=t, name=t) for t in ("muscular", "tendon")},
        movement_patterns=patterns,
        activities={a.id: a for a in activities},
        alias_index={},
        structures={s.id: s for s in structures},
    )


def exposure(
    region: str, load_type: str, parts: dict[str, float], confidence: float = 0.8
) -> RegionExposure:
    return RegionExposure(
        region_id=region,
        load_type=load_type,
        value=sum(parts.values()),
        confidence=confidence,
        contributions=[
            Contribution(activity_index=i, canonical_id=cid, value=value)
            for i, (cid, value) in enumerate(parts.items())
        ],
    )


def result(*exposures: RegionExposure) -> RegionalLoadResult:
    totals: dict[str, float] = {}
    for item in exposures:
        totals[item.region_id] = totals.get(item.region_id, 0.0) + item.value
    return RegionalLoadResult(
        kb_version="9.9.9", exposures=list(exposures), region_totals=totals, unmapped=[]
    )


def load_input(
    regional: RegionalLoadResult, day: dt.date, source: Source = Source.REPORTED, n: int = 0
) -> SessionLoadInput:
    return SessionLoadInput(
        session_id=uuid.UUID(int=day.toordinal() * 100 + n),
        session_date=day,
        sport=Sport.TENNIS,
        session_rpe_load=100.0,
        regional=regional,
        confidence=0.8,
        source=source,
        stale=False,
    )


def by_id(rows: list[StructureLoad]) -> dict[str, StructureLoad]:
    return {row.structure_id: row for row in rows}


# --- constants and version ---------------------------------------------------------------


def test_constants_and_engine_version() -> None:
    assert STRUCTURE_SPLIT_CONFIDENCE == 0.5
    assert ENGINE_VERSION == "0.8.0"


# --- emphasis maths, worked by hand ------------------------------------------------------


def test_emphasis_is_the_mean_of_the_patterns_factors() -> None:
    kb = tiny_kb()
    assert activity_emphasis(kb, "x", "a") == pytest.approx((2.0 + 1.5) / 2)
    assert activity_emphasis(kb, "x", "b") == pytest.approx((1.0 + 0.5) / 2)
    assert activity_emphasis(kb, "x", "c") == 1.0
    assert activity_emphasis(kb, "y", "a") == 1.0  # its only pattern lists nothing
    assert activity_emphasis(kb, "not_in_the_kb", "a") == 1.0
    assert activity_emphasis(kb, None, "a") == 1.0


def test_shares_are_base_share_times_emphasis_renormalised() -> None:
    """x: a 0.5 x 1.75 = 0.875, b 0.3 x 0.75 = 0.225, c 0.2 x 1.0 = 0.2; sum 1.3."""
    kb = tiny_kb()
    shares = structure_shares(kb, "calves", "x")
    assert list(shares) == ["a", "b", "c"]
    assert shares["a"] == pytest.approx(0.875 / 1.3)
    assert shares["b"] == pytest.approx(0.225 / 1.3)
    assert shares["c"] == pytest.approx(0.2 / 1.3)
    assert sum(shares.values()) == pytest.approx(1.0)
    assert structure_shares(kb, "calves", "y") == {"a": 0.5, "b": 0.3, "c": 0.2}
    assert structure_shares(kb, "knee", "x") == {"k": 1.0}
    assert structure_shares(kb, "whole_body", "x") == {}
    assert structure_shares(kb, "no_such_region", "x") == {}


def test_hand_worked_session() -> None:
    """calves gets 10 from x (muscular 6 + tendon 4) and 5 from y (muscular); load types are
    summed before the split.
      a = 10 x 0.875/1.3 + 5 x 0.5 = 6.730769 + 2.5 = 9.230769
      b = 10 x 0.225/1.3 + 5 x 0.3 = 1.730769 + 1.5 = 3.230769
      c = 10 x 0.2/1.3   + 5 x 0.2 = 1.538462 + 1.0 = 2.538462      (sum 15)
    Region confidence = (11 x 0.8 + 4 x 0.6) / 15 = 0.746667; structures get half of it."""
    kb = tiny_kb()
    regional = result(
        exposure("calves", "muscular", {"x": 6.0, "y": 5.0}, confidence=0.8),
        exposure("calves", "tendon", {"x": 4.0}, confidence=0.6),
    )
    assert region_amounts([regional]) == {"calves": {"x": 10.0, "y": 5.0}}
    rows = session_structures(regional, kb, source=Source.AI_ESTIMATED)
    assert [row.structure_id for row in rows] == ["a", "b", "c"]  # largest first
    got = by_id(rows)
    assert got["a"].value == pytest.approx(9.230769, abs=1e-6)
    assert got["b"].value == pytest.approx(3.230769, abs=1e-6)
    assert got["c"].value == pytest.approx(2.538462, abs=1e-6)
    assert sum(row.value for row in rows) == pytest.approx(15.0)
    assert got["a"].share_of_region == pytest.approx(9.230769 / 15, abs=1e-6)
    assert sum(row.share_of_region for row in rows) == pytest.approx(1.0)
    for row in rows:
        assert row.region_id == "calves"
        assert row.confidence == pytest.approx((11 * 0.8 + 4 * 0.6) / 15 * 0.5)
        assert row.source is Source.AI_ESTIMATED


def test_unmapped_or_unknown_activity_uses_base_shares() -> None:
    """A contribution whose activity the knowledge base no longer has, and an exposure stored
    without contributions, are both shared out by the base shares."""
    kb = tiny_kb()
    gone = result(exposure("calves", "muscular", {"removed_from_kb": 10.0}))
    assert {
        r.structure_id: r.value for r in session_structures(gone, kb, source=Source.REPORTED)
    } == {
        "a": pytest.approx(5.0),
        "b": pytest.approx(3.0),
        "c": pytest.approx(2.0),
    }
    bare = result(
        RegionExposure(
            region_id="calves", load_type="muscular", value=10.0, confidence=0.5, contributions=[]
        )
    )
    assert region_amounts([bare]) == {"calves": {None: 10.0}}
    assert split_region(kb, "calves", {None: 10.0}) == {
        "a": pytest.approx(5.0),
        "b": pytest.approx(3.0),
        "c": pytest.approx(2.0),
    }


def test_contributions_are_scaled_to_the_stored_exposure_value() -> None:
    """A stored row whose contributions do not add up to the exposure still conserves it."""
    kb = tiny_kb()
    odd = RegionExposure(
        region_id="calves",
        load_type="muscular",
        value=12.0,
        confidence=0.5,
        contributions=[Contribution(activity_index=0, canonical_id="y", value=6.0)],
    )
    rows = session_structures(result(odd), kb, source=Source.REPORTED)
    assert sum(row.value for row in rows) == pytest.approx(12.0)


def test_zero_region_and_regions_without_structures_give_no_rows() -> None:
    kb = tiny_kb()
    assert session_structures(result(), kb, source=Source.REPORTED) == []
    zero = result(exposure("calves", "muscular", {"x": 0.0}))
    assert session_structures(zero, kb, source=Source.REPORTED) == []
    systemic = result(exposure("whole_body", "muscular", {"x": 7.0}))
    assert session_structures(systemic, kb, source=Source.REPORTED) == []
    assert structure_totals(kb, [systemic]) == {}
    assert weekly_structures([], kb) == []


def test_single_structure_region_carries_the_whole_region() -> None:
    kb = tiny_kb()
    (row,) = session_structures(
        result(exposure("knee", "tendon", {"x": 4.0}, confidence=0.9)), kb, source=Source.WEARABLE
    )
    assert (row.structure_id, row.value, row.share_of_region) == ("k", 4.0, 1.0)
    assert row.confidence == pytest.approx(0.45)
    assert row.source is Source.WEARABLE


def test_week_sums_sessions_and_takes_the_least_certain_source() -> None:
    kb = tiny_kb()
    monday = load_input(result(exposure("calves", "muscular", {"x": 10.0}, 0.8)), MONDAY)
    tuesday = load_input(
        result(exposure("calves", "muscular", {"y": 5.0}, 0.4)),
        MONDAY + dt.timedelta(days=1),
        source=Source.AI_ESTIMATED,
    )
    rows = weekly_structures([tuesday, monday], kb)
    got = by_id(rows)
    assert got["a"].value == pytest.approx(10 * 0.875 / 1.3 + 2.5)
    assert sum(row.value for row in rows) == pytest.approx(15.0)
    for row in rows:
        assert row.confidence == pytest.approx((10 * 0.8 + 5 * 0.4) / 15 * 0.5)
        assert row.source is Source.AI_ESTIMATED
    # the order of the inputs does not matter
    assert weekly_structures([monday, tuesday], kb) == rows


def test_reference_is_the_largest_structure_of_the_shown_and_logged_earlier_weeks() -> None:
    kb = tiny_kb()
    week = [load_input(result(exposure("calves", "muscular", {"y": 10.0})), MONDAY)]  # a = 5
    history = [
        # last week: two sessions, a = 2 x 10 = 20
        load_input(result(exposure("calves", "muscular", {"y": 20.0})), MONDAY - dt.timedelta(7)),
        load_input(
            result(exposure("calves", "muscular", {"y": 20.0})), MONDAY - dt.timedelta(6), n=1
        ),
        # three weeks back: logged, without exposure
        load_input(result(), MONDAY - dt.timedelta(21)),
        # five weeks back: too old to count
        load_input(result(exposure("knee", "tendon", {"y": 500.0})), MONDAY - dt.timedelta(35)),
    ]
    reference = structure_reference(week, history, MONDAY, kb)
    assert reference.weeks == 2
    assert reference.structure == pytest.approx(20.0)
    alone = structure_reference(week, [], MONDAY, kb)
    assert (alone.weeks, alone.structure) == (0, pytest.approx(5.0))
    empty = structure_reference([], [], MONDAY, kb)
    assert (empty.weeks, empty.structure) == (0, 0.0)


# --- the real knowledge base: conservation and determinism --------------------------------


def _parsed(activities: list[dict[str, Any]], sport: str = "tennis") -> ParsedSession:
    return ParsedSession.model_validate(make_session(activities, sport=sport))


def _real_sessions(kb: KnowledgeBase) -> list[RegionalLoadResult]:
    """Sessions that between them use every activity of the knowledge base, five at a time."""
    ids = sorted(kb.activities)
    sessions: list[RegionalLoadResult] = []
    for offset in range(0, len(ids), 5):
        activities = [
            make_activity(
                name_raw=activity_id,
                canonical_id=activity_id,
                kind=kb.activities[activity_id].kind.value,
                duration_min=20 + index,
                sets=3,
                reps=8,
                count=40,
                count_unit="balls",
                intensity=("low", "moderate", "high")[index % 3],
            )
            for index, activity_id in enumerate(ids[offset : offset + 5])
        ]
        activities.append(make_activity(name_raw="something unknown", canonical_id=None))
        sessions.append(compute_regional_exposure(_parsed(activities), kb))
    return sessions


def assert_conserved(
    rows: list[StructureLoad], region_totals: dict[str, float], kb: KnowledgeBase
) -> None:
    by_region: dict[str, float] = {}
    for row in rows:
        assert row.value > 0 and 0 < row.share_of_region <= 1
        assert kb.structures[row.structure_id].region == row.region_id
        by_region[row.region_id] = by_region.get(row.region_id, 0.0) + row.value
    expected = {r: t for r, t in region_totals.items() if r != "whole_body" and t > 0}
    assert set(by_region) == set(expected)
    for region_id, total in expected.items():
        assert by_region[region_id] == pytest.approx(total, rel=1e-9), region_id
        shares = sum(row.share_of_region for row in rows if row.region_id == region_id)
        assert shares == pytest.approx(1.0, rel=1e-9), region_id


def test_structures_of_a_region_sum_to_the_region_for_every_session(kb: KnowledgeBase) -> None:
    sessions = _real_sessions(kb)
    assert len(sessions) >= 10
    seen_regions: set[str] = set()
    for regional in sessions:
        assert regional.exposures
        rows = session_structures(regional, kb, source=Source.AI_ESTIMATED)
        assert_conserved(rows, regional.region_totals, kb)
        seen_regions.update(row.region_id for row in rows)
        for row in rows:
            assert 0 < row.confidence <= 0.5
            assert row.source is Source.AI_ESTIMATED
    assert seen_regions == set(kb.body_regions) - {"whole_body"}


def test_structures_of_a_region_sum_to_the_region_for_a_week(kb: KnowledgeBase) -> None:
    from app.load_engine.aggregate import weekly_summary

    sessions = _real_sessions(kb)[:7]
    week = [
        load_input(regional, MONDAY + dt.timedelta(days=index % 7), n=index)
        for index, regional in enumerate(sessions)
    ]
    summary = weekly_summary(
        week, MONDAY, kb=kb, kb_version=kb.version, engine_version=ENGINE_VERSION
    )
    rows = weekly_structures(week, kb)
    assert_conserved(rows, {r.region_id: r.total for r in summary.regions}, kb)
    # confidence is the region's weekly confidence x the constant
    region_confidence = {r.region_id: r.confidence for r in summary.regions}
    for row in rows:
        expected = region_confidence[row.region_id]
        assert expected is not None
        assert row.confidence == pytest.approx(expected * STRUCTURE_SPLIT_CONFIDENCE)
        assert row.source == summary.source
    assert [(-row.value, row.structure_id) for row in rows] == sorted(
        (-row.value, row.structure_id) for row in rows
    )
    # no structure of the shown week exceeds the reference
    reference = structure_reference(week, [], MONDAY, kb)
    assert reference.structure == pytest.approx(max(row.value for row in rows))


def test_real_kb_emphasis_moves_estimate_within_the_region(kb: KnowledgeBase) -> None:
    """A back squat (pattern `squat`: vasti 1.5, rectus femoris 0.5) gives rectus femoris less
    than its base share of the quadriceps and each vastus more; the region is unchanged."""
    assert kb.activities["back_squat"].movement_patterns == ["squat"]
    regional = compute_regional_exposure(
        _parsed(
            [
                make_activity(
                    name_raw="squats",
                    canonical_id="back_squat",
                    kind="strength",
                    duration_min=None,
                    sets=5,
                    reps=5,
                )
            ],
            sport="strength",
        ),
        kb,
    )
    got = by_id(session_structures(regional, kb, source=Source.REPORTED))
    base = {s.id: s.base_share for s in kb.structures_of("quadriceps")}
    norm = sum(share * (0.5 if sid == "rectus_femoris" else 1.5) for sid, share in base.items())
    assert got["rectus_femoris"].share_of_region == pytest.approx(
        base["rectus_femoris"] * 0.5 / norm
    )
    assert got["rectus_femoris"].share_of_region < base["rectus_femoris"]
    for vastus in ("vastus_lateralis", "vastus_medialis", "vastus_intermedius"):
        assert got[vastus].share_of_region == pytest.approx(base[vastus] * 1.5 / norm)
        assert got[vastus].share_of_region > base[vastus]
    quadriceps = sum(got[sid].value for sid in base)
    assert quadriceps == pytest.approx(regional.region_totals["quadriceps"])


def test_deterministic(kb: KnowledgeBase) -> None:
    sessions = _real_sessions(kb)
    week = [load_input(regional, MONDAY, n=index) for index, regional in enumerate(sessions)]
    first = weekly_structures(week, kb)
    again = weekly_structures(list(reversed(week)), kb)
    assert [row.model_dump_json() for row in first] == [row.model_dump_json() for row in again]
    assert structure_reference(week, [], MONDAY, kb) == structure_reference(
        list(reversed(week)), [], MONDAY, kb
    )
    one = session_structures(sessions[0], kb, source=Source.REPORTED)
    assert one == session_structures(sessions[0].model_copy(deep=True), kb, source=Source.REPORTED)
