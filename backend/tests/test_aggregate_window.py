"""`window_load` (docs/LOAD_MODEL.md section 6.13): session-RPE load over an arbitrary window.

Expected values are hand-computed in comments. Window: Monday 2026-10-05 .. Sunday 2026-10-11;
session ids are `UUID(int=n)`.
"""

import datetime as dt
from collections.abc import Sequence
from uuid import UUID

import pytest

from app.load_engine.aggregate import daily_series, session_estimate_confidence, window_load
from app.schemas.common import Source, Sport
from app.schemas.load import (
    Contribution,
    RegionalLoadResult,
    RegionExposure,
    SessionLoadInput,
    WindowLoad,
)

MONDAY = dt.date(2026, 10, 5)
SUNDAY = MONDAY + dt.timedelta(days=6)
D = dt.timedelta


def _session(
    n: int,
    day: dt.date,
    load: float | None,
    exposures: Sequence[tuple[float, float]] = (),
    *,
    source: Source = Source.REPORTED,
) -> SessionLoadInput:
    """One `quadriceps/muscular` exposure per (value, confidence) pair."""
    regional = RegionalLoadResult(
        kb_version="0.2.0",
        exposures=[
            RegionExposure(
                region_id="quadriceps",
                load_type="muscular",
                value=value,
                confidence=confidence,
                contributions=[
                    Contribution(activity_index=i, canonical_id="hand_drill", value=value)
                ],
            )
            for i, (value, confidence) in enumerate(exposures)
        ],
        region_totals={"quadriceps": sum(v for v, _ in exposures)} if exposures else {},
        unmapped=[],
    )
    return SessionLoadInput(
        session_id=UUID(int=n),
        session_date=day,
        sport=Sport.TENNIS,
        session_rpe_load=load,
        regional=regional,
        confidence=session_estimate_confidence(regional),
        source=source,
        stale=False,
    )


def _mixed() -> list[SessionLoadInput]:
    return [
        _session(1, MONDAY, 100.0, [(40.0, 0.5)]),
        _session(2, MONDAY + D(days=2), None, [(20.0, 0.8)], source=Source.AI_ESTIMATED),
        _session(3, MONDAY + D(days=4), 250.0, source=Source.WEARABLE),  # nothing mapped
        _session(4, MONDAY - D(days=1), 999.0, [(500.0, 0.1)], source=Source.VIDEO),  # before
        _session(5, SUNDAY + D(days=1), 777.0, [(500.0, 0.1)], source=Source.VIDEO),  # after
    ]


def test_window_load_hand_computed() -> None:
    w = window_load(_mixed(), MONDAY, SUNDAY)
    assert isinstance(w, WindowLoad)
    assert (w.start, w.end) == (MONDAY, SUNDAY)
    # 100 + 0 (missing load) + 250 = 350; sessions 4 and 5 are outside the window
    assert w.total_session_rpe_load == pytest.approx(350.0)
    assert w.sessions == 3
    assert w.sessions_with_load == 2
    # value-weighted: (40 x 0.5 + 20 x 0.8) / (40 + 20) = (20 + 16) / 60 = 0.6
    assert w.confidence == pytest.approx(0.6)
    # reported < wearable < ai_estimated -> ai_estimated; video (outside) does not count
    assert w.source is Source.AI_ESTIMATED
    assert (w.unit, w.label) == ("AU", "Estimated")


def test_window_load_empty_input() -> None:
    w = window_load([], MONDAY, SUNDAY)
    assert w.total_session_rpe_load == 0.0
    assert (w.sessions, w.sessions_with_load) == (0, 0)
    assert w.confidence is None and w.source is None


def test_window_load_with_only_sessions_outside_the_window_is_empty() -> None:
    w = window_load(_mixed()[3:], MONDAY, SUNDAY)
    assert (w.total_session_rpe_load, w.sessions, w.confidence, w.source) == (0.0, 0, None, None)


def test_window_load_without_mapped_exposure_has_null_confidence() -> None:
    # only session 3: 250 AU, no exposures -> nothing to weight the confidence by
    w = window_load([_session(3, MONDAY, 250.0, source=Source.WEARABLE)], MONDAY, SUNDAY)
    assert w.total_session_rpe_load == pytest.approx(250.0)
    assert w.confidence is None
    assert w.source is Source.WEARABLE


def test_window_load_only_missing_loads_totals_zero() -> None:
    w = window_load([_session(1, MONDAY, None, [(10.0, 0.7)])], MONDAY, SUNDAY)
    assert w.total_session_rpe_load == 0.0
    assert (w.sessions, w.sessions_with_load) == (1, 0)
    assert w.confidence == pytest.approx(0.7)


def test_window_load_single_day_window_includes_both_bounds() -> None:
    # first == last == Wednesday: only session 2 (load missing -> 0 AU)
    wednesday = MONDAY + D(days=2)
    w = window_load(_mixed(), wednesday, wednesday)
    assert (w.sessions, w.sessions_with_load, w.total_session_rpe_load) == (1, 0, 0.0)
    # inclusive bounds: Monday..Monday and Sunday+1..Sunday+1
    assert window_load(_mixed(), MONDAY, MONDAY).total_session_rpe_load == pytest.approx(100.0)
    after = SUNDAY + D(days=1)
    assert window_load(_mixed(), after, after).total_session_rpe_load == pytest.approx(777.0)


def test_window_load_rejects_an_inverted_window() -> None:
    with pytest.raises(ValueError, match="first <= last"):
        window_load([], SUNDAY, MONDAY)


def test_window_load_rejects_duplicate_session_ids() -> None:
    session = _session(1, MONDAY, 100.0)
    with pytest.raises(ValueError, match="more than once"):
        window_load([session, session], MONDAY, SUNDAY)


def test_window_load_is_order_independent_and_deterministic() -> None:
    inputs = _mixed()
    a = window_load(inputs, MONDAY, SUNDAY)
    b = window_load(list(reversed(inputs)), MONDAY, SUNDAY)
    assert a.model_dump_json() == b.model_dump_json()


def test_window_load_matches_the_daily_series_and_merged_confidence() -> None:
    """The numbers the tournament brief computed by hand before 0.3.1 are unchanged."""
    inputs = _mixed()
    for first, last in [(MONDAY, SUNDAY), (MONDAY - D(days=3), SUNDAY + D(days=3))]:
        w = window_load(inputs, first, last)
        inside = [i for i in inputs if first <= i.session_date <= last]
        assert w.total_session_rpe_load == sum(daily_series(inside, first, last))
        merged = RegionalLoadResult(
            kb_version="0.2.0",
            exposures=[e for i in inside for e in i.regional.exposures],
            region_totals={},
            unmapped=[],
        )
        assert w.confidence == pytest.approx(session_estimate_confidence(merged))
        assert w.total_session_rpe_load >= 0.0


def test_window_load_is_additive_over_adjacent_windows() -> None:
    # Monday..Wednesday (100) + Thursday..Sunday (250) = the whole week (350)
    inputs = _mixed()
    wednesday = MONDAY + D(days=2)
    left = window_load(inputs, MONDAY, wednesday)
    right = window_load(inputs, wednesday + D(days=1), SUNDAY)
    whole = window_load(inputs, MONDAY, SUNDAY)
    assert left.total_session_rpe_load + right.total_session_rpe_load == pytest.approx(
        whole.total_session_rpe_load
    )
    assert left.sessions + right.sessions == whole.sessions
