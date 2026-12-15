"""`RegionSummary.by_day` edge cases (engine 0.2.3, docs/LOAD_MODEL.md section 6.12, docs/API.md
"GET /load/weekly"): sessions outside the week never contribute, a region seen only on the last
day, two sessions of one day summing, a region fed only by a stale row, regions fed only by
activities without a `whole_body` weight, randomised weeks (fixed seeds, no hypothesis) where
every region's `by_day` agrees with an independent recomputation and with its other three
views, the 7-entry contract on the JSON path, stored rows never carrying `by_day`, rows written
by engine 0.2.2 aggregating identically, and the OpenAPI schema.

Hand-computed expectations use KB 0.1.0 and are quoted next to each constant. Every date is
injected; nothing depends on the wall clock.
"""

import copy
import datetime as dt
import random
from collections import defaultdict
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import session_estimate_confidence
from app.load_engine.regional import compute_regional_exposure
from app.schemas.common import ActivityKind, Intensity, Source, Sport
from app.schemas.load import RegionalLoadResult, SessionLoadInput, WeeklySummary
from app.schemas.parsed_session import ParsedSession
from tests.conftest import (
    api_create_session,
    api_explain,
    api_weekly,
    collect_keys,
    make_activity,
    make_session,
)
from tests.test_aggregate import MONDAY, _assert_invariants, _input, _region, _summary
from tests.test_load_api import row_for

D = dt.timedelta
WEEK_DATES = [MONDAY + D(days=i) for i in range(7)]
SUNDAY = WEEK_DATES[6]

# conftest drill, 5 min high: scaled = 5 x 1.3 x 1.3 = 8.45; quadriceps 8.45 x (0.8 + 1.0) =
# 15.21; shoulder 8.45 x 0.4 = 3.38
SIDE_TO_SIDE = make_activity()
# 5 min high: scaled = 5 x 1.3 x 1.2 = 7.8; quadriceps 7.8 x (0.6 + 0.8) = 10.92; no shoulder
FOOTWORK = make_activity(name_raw="footwork", canonical_id="tennis_footwork_drill")
# 10 min moderate: scaled = 10 x 1.0 x 0.3 = 3.0; shoulder 3.0 x 0.6 = 1.8; upper_back
# 3.0 x 0.4 = 1.2. The entry has no whole_body weight.
BAND = make_activity(
    name_raw="band routine",
    canonical_id="shoulder_band_routine",
    kind="mobility",
    duration_min=10,
    intensity="moderate",
)
# 3 x 8 at moderate, KB 0.7.0 (sets): scaled = 3 x 1.0 x 5.0 = 15; hamstrings
# 15 x (1.0 + 0.6) = 24; knee 15 x 0.4 = 6. No whole_body weight either.
# (Until KB 0.7.0, in reps: 24 x 1.0 x 0.5 = 12 -> 19.2 and 4.8.)
NORDIC = make_activity(
    name_raw="nordics",
    canonical_id="nordic_curl",
    kind="strength",
    duration_min=None,
    sets=3,
    reps=8,
    intensity="moderate",
)


def iso(day: dt.date) -> str:
    return day.isoformat()


def _json_region(body: dict[str, Any], region_id: str) -> dict[str, Any]:
    matches = [r for r in body["regions"] if r["region_id"] == region_id]
    assert len(matches) == 1, f"expected one summary for {region_id}"
    region: dict[str, Any] = matches[0]
    return region


def _series(region: Any) -> list[float]:
    return [d.total for d in region.by_day]


# --- engine ------------------------------------------------------------------------------------


def test_history_sessions_never_contribute_to_by_day(kb: KnowledgeBase) -> None:
    """History feeds the EWMA and the comparisons only: two heavy side-to-side sessions dated
    the day before `start` and eight days before leave no trace in any region series: the
    shoulder (which only they load) is at most a zero-total "dropped to zero" entry (engine
    0.3.0, LOAD_MODEL.md 6.9) with an all-zero series."""
    heavy = [make_activity(duration_min=120)]
    history = [
        _input(kb, 10, MONDAY - D(days=1), 2000.0, heavy),
        _input(kb, 11, MONDAY - D(days=8), 2000.0, heavy),
    ]
    s = _summary(kb, [_input(kb, 1, MONDAY + D(days=2), 100.0, [FOOTWORK])], history=history)
    _assert_invariants(s)
    assert s.ewma_7 is not None and s.change_vs_previous_week_pct is not None  # history used
    shoulder = _region(s, "shoulder")  # ...but not here: listed only as dropped to zero
    assert shoulder.total == 0 and _series(shoulder) == [0.0] * 7 and shoulder.sessions == 0
    quad = _region(s, "quadriceps")
    assert _series(quad) == pytest.approx([0, 0, 10.92, 0, 0, 0, 0])
    assert quad.total == pytest.approx(10.92) and quad.sessions == 1
    assert [r.session_id for r in s.sessions] == [UUID(int=1)]


def test_region_that_appears_only_on_the_last_day(kb: KnowledgeBase) -> None:
    """Footwork on Monday loads no shoulder; side-to-side on Sunday does: the shoulder series
    is zero until its last entry, whose date is the week end."""
    s = _summary(kb, [_input(kb, 1, MONDAY, 100.0, [FOOTWORK]), _input(kb, 2, SUNDAY, 100.0)])
    _assert_invariants(s)
    shoulder = _region(s, "shoulder")
    assert _series(shoulder) == pytest.approx([0, 0, 0, 0, 0, 0, 3.38])
    assert shoulder.by_day[6].date == SUNDAY == s.end
    assert shoulder.total == pytest.approx(3.38) and shoulder.sessions == 1
    assert [c.canonical_id for c in shoulder.top_contributors] == ["tennis_side_to_side_drill"]
    assert _series(_region(s, "quadriceps")) == pytest.approx([10.92, 0, 0, 0, 0, 0, 15.21])


def test_two_sessions_on_one_day_in_one_region_sum_across_activities(kb: KnowledgeBase) -> None:
    """Two sessions on Wednesday, one per drill: quadriceps Wednesday = 15.21 + 10.92 = 26.13
    with two contributors each seen in one session; the shoulder sees only one of them."""
    wednesday = MONDAY + D(days=2)
    s = _summary(kb, [_input(kb, 1, wednesday, 100.0), _input(kb, 2, wednesday, 50.0, [FOOTWORK])])
    _assert_invariants(s)
    quad = _region(s, "quadriceps")
    assert _series(quad) == pytest.approx([0, 0, 26.13, 0, 0, 0, 0])
    assert quad.total == pytest.approx(26.13)
    assert quad.sessions == 2 and s.days[2].sessions == 2
    assert [(c.canonical_id, c.sessions) for c in quad.top_contributors] == [
        ("tennis_side_to_side_drill", 1),
        ("tennis_footwork_drill", 1),
    ]
    assert [c.value for c in quad.top_contributors] == pytest.approx([15.21, 10.92])
    shoulder = _region(s, "shoulder")
    assert _series(shoulder) == pytest.approx([0, 0, 3.38, 0, 0, 0, 0])
    assert shoulder.sessions == 1


def test_a_region_fed_only_by_a_stale_row_still_contributes(kb: KnowledgeBase) -> None:
    """The stale side-to-side session on Friday is the only thing loading the shoulder: the
    region exists, its series carries Friday's value and the stale count says so (section
    6.12: stale inputs are included exactly as they are in `total`)."""
    s = _summary(
        kb,
        [
            _input(kb, 1, MONDAY, 100.0, [FOOTWORK]),
            _input(kb, 2, MONDAY + D(days=4), 100.0, stale=True),
        ],
    )
    _assert_invariants(s)
    assert s.stale_estimates == 1
    assert [r.stale for r in s.sessions] == [False, True]
    shoulder = _region(s, "shoulder")
    assert _series(shoulder) == pytest.approx([0, 0, 0, 0, 3.38, 0, 0])
    assert shoulder.total == pytest.approx(3.38) and shoulder.sessions == 1
    assert _series(_region(s, "quadriceps")) == pytest.approx([10.92, 0, 0, 0, 15.21, 0, 0])


def test_regions_loaded_only_by_activities_without_a_whole_body_weight(
    kb: KnowledgeBase,
) -> None:
    """Band work on Tuesday and nordics on Saturday: neither KB entry has a `whole_body`
    weight, so the week has no whole_body region and every series comes from those two
    activities alone (one of them without a session-RPE load)."""
    assert "whole_body" not in kb.activities["shoulder_band_routine"].regions
    assert "whole_body" not in kb.activities["nordic_curl"].regions
    s = _summary(
        kb,
        [
            _input(kb, 1, MONDAY + D(days=1), None, [BAND]),
            _input(kb, 2, MONDAY + D(days=5), 200.0, [NORDIC], sport="strength"),
        ],
    )
    _assert_invariants(s)
    # by total desc then id: 24, 6, 1.8, 1.2
    assert [r.region_id for r in s.regions] == ["hamstrings", "knee", "shoulder", "upper_back"]
    expected: dict[str, tuple[list[float], dict[str, float]]] = {
        "shoulder": ([0, 1.8, 0, 0, 0, 0, 0], {"muscular": 1.8}),
        "upper_back": ([0, 1.2, 0, 0, 0, 0, 0], {"muscular": 1.2}),
        "hamstrings": ([0, 0, 0, 0, 0, 24.0, 0], {"muscular": 15.0, "tendon": 9.0}),
        "knee": ([0, 0, 0, 0, 0, 6.0, 0], {"joint": 6.0}),
    }
    for region_id, (series, by_type) in expected.items():
        region = _region(s, region_id)
        assert _series(region) == pytest.approx(series), region_id
        assert region.by_load_type == pytest.approx(by_type), region_id
        assert region.total == pytest.approx(sum(series)), region_id
        assert region.sessions == 1
        # activity confidence 0.8 x mapping moderate 0.75 = 0.6; intensity given, no penalty
        assert region.confidence == pytest.approx(0.6)
    assert s.days[1].session_rpe_load == 0 and s.days[1].logged


# --- randomised weeks (fixed seeds) -------------------------------------------------------------


def _random_activity(rng: random.Random, kb: KnowledgeBase, index: int) -> dict[str, Any]:
    """A valid `ParsedActivity` payload: usually a mapped KB activity with the quantity its base
    unit needs, sometimes unmapped (no id, unknown id) or missing its quantity."""
    roll = rng.random()
    if roll < 0.08:
        return {
            "name_raw": f"mystery {index}",
            "canonical_id": None,
            "kind": "sport_drill",
            "duration_min": 10,
            "confidence": 0.5,
        }
    if roll < 0.14:
        return {
            "name_raw": f"ghost {index}",
            "canonical_id": "no_such_drill_xyz",
            "kind": "conditioning",
            "duration_min": 10,
            "confidence": 0.5,
        }
    definition = rng.choice(sorted(kb.activities.values(), key=lambda d: d.id))
    activity: dict[str, Any] = {
        "name_raw": f"{definition.name} {index}",
        "canonical_id": definition.id,
        "kind": definition.kind.value,
        "confidence": rng.choice([0.3, 0.55, 0.8, 1.0]),
        "source": rng.choice([s.value for s in Source]),
        "intensity": rng.choice([None, *(i.value for i in Intensity)]),
        "rpe": rng.choice([None, 2, 5.5, 9]),
    }
    missing = rng.random() < 0.1  # a mapped id without the quantity its base unit needs
    if definition.base_unit == "minutes":
        activity["duration_min"] = None if missing else rng.choice([5, 12.5, 30, 60, 90])
    elif definition.base_unit == "reps":
        if missing:
            activity["duration_min"] = rng.choice([10, 20])
        else:
            activity["sets"], activity["reps"] = rng.randint(1, 6), rng.randint(1, 15)
    else:
        if not missing:
            activity["count"], activity["count_unit"] = rng.randint(1, 80), "reps"
        activity["duration_min"] = rng.choice([None, 15])
    if (
        definition.kind is ActivityKind.STRENGTH
        and "sets" not in activity
        and activity.get("duration_min") is None
    ):
        activity["duration_min"] = 15  # strength activities need sets+reps or a duration
    return activity


def _random_session(
    rng: random.Random, kb: KnowledgeBase, n: int, day: dt.date
) -> SessionLoadInput:
    activities = [_random_activity(rng, kb, i) for i in range(rng.randint(1, 4))]
    session_rpe = rng.choice([None, 4, 8])
    duration = rng.choice([None, 60, 95.5])
    sport = rng.choice([s.value for s in Sport])
    parsed = ParsedSession.model_validate(
        make_session(activities, sport=sport, session_rpe=session_rpe, duration_min=duration)
    )
    regional = compute_regional_exposure(parsed, kb)
    load = None if session_rpe is None or duration is None else float(duration * session_rpe)
    return SessionLoadInput(
        session_id=UUID(int=n),
        session_date=day,
        sport=Sport(sport),
        session_rpe_load=load,
        regional=regional,
        confidence=session_estimate_confidence(regional),
        source=rng.choice(list(Source)),
        stale=rng.random() < 0.2,
    )


@pytest.mark.parametrize("seed", range(12))
def test_randomised_week_by_day_agrees_with_an_independent_recomputation(
    kb: KnowledgeBase, seed: int
) -> None:
    """For a random week (1-10 sessions over random days, random KB activities, intensities,
    quantities, unmapped items, stale flags and some history) every region's `by_day` equals
    the per-date sum of that region's exposures recomputed straight from the inputs, sums to
    `total`, carries exactly the week's dates, is zero on days without sessions, and the whole
    summary is byte-identical whatever the input order."""
    rng = random.Random(seed)
    week_size = rng.randint(1, 10)
    week = [_random_session(rng, kb, n, rng.choice(WEEK_DATES)) for n in range(1, week_size + 1)]
    history_size = rng.randint(0, 4)
    history = [
        _random_session(rng, kb, 100 + n, MONDAY - D(days=rng.randint(1, 35)))
        for n in range(history_size)
    ]
    s = _summary(kb, week, history=history)
    _assert_invariants(s)

    expected: dict[str, dict[dt.date, float]] = defaultdict(lambda: defaultdict(float))
    for session in week:
        for exposure in session.regional.exposures:
            expected[exposure.region_id][session.session_date] += exposure.value
    loaded = {region for region, by_date in expected.items() if sum(by_date.values()) > 0}
    # engine 0.3.0 (LOAD_MODEL.md 6.9): regions loaded in the previous week only are listed too,
    # with total 0
    previous_week: dict[str, float] = defaultdict(float)
    for session in history:
        if MONDAY - D(days=7) <= session.session_date <= MONDAY - D(days=1):
            for exposure in session.regional.exposures:
                previous_week[exposure.region_id] += exposure.value
    dropped = {region for region, total in previous_week.items() if total > 0} - loaded
    assert {r.region_id for r in s.regions} == loaded | dropped
    assert all(r.total == 0 for r in s.regions if r.region_id in dropped)
    for region in s.regions:
        assert [d.date for d in region.by_day] == WEEK_DATES == [d.date for d in s.days]
        assert _series(region) == pytest.approx(
            [expected[region.region_id][day] for day in WEEK_DATES], abs=1e-9
        )
        assert sum(_series(region)) == pytest.approx(region.total, abs=1e-9)
        assert sum(region.by_load_type.values()) == pytest.approx(region.total, abs=1e-9)
        assert sum(c.value for c in region.top_contributors) == pytest.approx(
            region.total, abs=1e-9
        )
        assert all(d.total >= 0 for d in region.by_day)
        assert sum(1 for d in region.by_day if d.total > 0) <= region.sessions
        for day, region_day in zip(s.days, region.by_day, strict=True):
            assert day.sessions > 0 or region_day.total == 0
    shuffled = list(week)
    rng.shuffle(shuffled)
    again = _summary(kb, shuffled, history=list(reversed(history)))
    assert again.model_dump_json() == s.model_dump_json()


# --- schema (JSON path, as the frontend sees it) ---------------------------------------------


def test_weekly_summary_json_rejects_a_region_with_six_or_eight_days(kb: KnowledgeBase) -> None:
    s = _summary(kb, [_input(kb, 1, MONDAY, 100.0)])
    data = s.model_dump(mode="json")
    assert WeeklySummary.model_validate(data) == s  # the real JSON round-trips
    assert all(len(r["by_day"]) == 7 for r in data["regions"])

    six = copy.deepcopy(data)
    six["regions"][0]["by_day"] = six["regions"][0]["by_day"][:6]
    with pytest.raises(ValidationError, match="exactly 7"):
        WeeklySummary.model_validate(six)

    eight = copy.deepcopy(data)
    eight["regions"][0]["by_day"].append({"date": iso(SUNDAY + D(days=1)), "total": 0.0})
    with pytest.raises(ValidationError, match="exactly 7"):
        WeeklySummary.model_validate(eight)

    gone = copy.deepcopy(data)
    del gone["regions"][0]["by_day"]
    with pytest.raises(ValidationError, match="by_day"):
        WeeklySummary.model_validate(gone)


# --- stored rows (API) -------------------------------------------------------------------------


def test_stored_rows_never_carry_by_day_and_the_row_schema_would_reject_it(
    auth_client: TestClient, db_session: Session
) -> None:
    """`by_day` is a weekly aggregate, never part of a per-session row: the stored `regional`
    JSON has no such key, `RegionalLoadResult` refuses one, the explanation endpoint never
    shows one and the weekly endpoint does."""
    created = api_create_session(auth_client, session_date=iso(MONDAY))
    row = row_for(db_session, created["id"])
    stored: set[str] = set()
    collect_keys(row.regional, stored)
    assert "exposures" in stored and "by_day" not in stored
    with pytest.raises(ValidationError, match="by_day"):
        RegionalLoadResult.model_validate({**row.regional, "by_day": []})

    explained: set[str] = set()
    collect_keys(api_explain(auth_client, created["id"]).json(), explained)
    assert "by_day" not in explained
    weekly: set[str] = set()
    collect_keys(api_weekly(auth_client, MONDAY).json(), weekly)
    assert "by_day" in weekly


def test_rows_stored_by_engine_0_2_2_aggregate_identically_to_fresh_rows(
    auth_client: TestClient, db_session: Session
) -> None:
    """A 0.2.2 row's `regional` JSON is exactly what 0.2.4 stored (section 6.1: the bump only
    changed the weekly output shape, and per-session rows never hold `by_day`). Marking every
    row as 0.2.2 changes the stale flags and nothing else in the summary, `by_day` included."""
    monday = api_create_session(
        auth_client,
        session_date=iso(MONDAY),
        duration_min=120,
        session_rpe=8,
        activities=[make_activity(), make_activity(name_raw="mystery drill", canonical_id=None)],
    )
    thursday = api_create_session(
        auth_client,
        session_date=iso(MONDAY + D(days=3)),
        duration_min=60,
        session_rpe=5,
        activities=[make_activity(), FOOTWORK],
    )
    fresh = api_weekly(auth_client, MONDAY).json()
    assert fresh["stale_estimates"] == 0

    # fetch both first: `row_for` expires the session, which would drop an unflushed edit
    stored_rows = [row_for(db_session, created["id"]) for created in (monday, thursday)]
    for row in stored_rows:
        assert row.engine_version == ENGINE_VERSION == "0.8.0"
        keys: set[str] = set()
        collect_keys(row.regional, keys)
        assert "by_day" not in keys
        row.engine_version = "0.2.2"
    db_session.commit()

    stale = api_weekly(auth_client, MONDAY).json()
    assert stale["stale_estimates"] == 2
    assert [r["stale"] for r in stale["sessions"]] == [True, True]
    assert stale["engine_version"] == "0.8.0"  # the current engine, not the rows'

    def without_stale_flags(body: dict[str, Any]) -> dict[str, Any]:
        return {
            **body,
            "stale_estimates": None,
            "sessions": [{**r, "stale": None} for r in body["sessions"]],
        }

    assert without_stale_flags(stale) == without_stale_flags(fresh)
    assert stale["regions"] == fresh["regions"]
    quad = _json_region(stale, "quadriceps")
    # Monday 15.21 (the mystery drill is unmapped); Thursday 15.21 + 10.92 = 26.13
    assert [d["total"] for d in quad["by_day"]] == pytest.approx([15.21, 0, 0, 26.13, 0, 0, 0])
    assert [d["date"] for d in quad["by_day"]] == [d["date"] for d in stale["days"]]


def test_row_stale_by_kb_version_feeds_by_day_as_stored(
    auth_client: TestClient, db_session: Session, kb: KnowledgeBase
) -> None:
    created = api_create_session(auth_client, session_date=iso(SUNDAY))
    row = row_for(db_session, created["id"])
    row.kb_version = "0.0.9"
    db_session.commit()
    body = api_weekly(auth_client, MONDAY).json()
    assert body["stale_estimates"] == 1 and body["kb_version"] == kb.version
    assert [r["stale"] for r in body["sessions"]] == [True]
    quad = _json_region(body, "quadriceps")
    assert [d["total"] for d in quad["by_day"]] == pytest.approx([0, 0, 0, 0, 0, 0, 15.21])
    assert quad["total"] == pytest.approx(15.21)


def test_sessions_dated_just_outside_the_week_never_appear_in_by_day(
    auth_client: TestClient,
) -> None:
    """`start-1` and `start+7` are the neighbours' edge days: the requested week shows neither
    (only footwork on Sunday, so the shoulder is at most a zero-total "dropped to zero" entry,
    engine 0.3.0, LOAD_MODEL.md 6.9), while the neighbouring weeks show each on its own edge."""
    before = api_create_session(auth_client, session_date=iso(MONDAY - D(days=1)))
    after = api_create_session(auth_client, session_date=iso(MONDAY + D(days=7)))
    inside = api_create_session(auth_client, session_date=iso(SUNDAY), activities=[FOOTWORK])

    body = api_weekly(auth_client, MONDAY).json()
    assert [r["session_id"] for r in body["sessions"]] == [inside["id"]]
    shoulder = _json_region(body, "shoulder")
    assert shoulder["total"] == 0 and [d["total"] for d in shoulder["by_day"]] == [0.0] * 7
    quad = _json_region(body, "quadriceps")
    assert [d["total"] for d in quad["by_day"]] == pytest.approx([0, 0, 0, 0, 0, 0, 10.92])
    assert quad["total"] == pytest.approx(10.92) and quad["sessions"] == 1
    # The earlier session is history only. None of the three sessions states a duration and an
    # effort, so none has a session-RPE load; engine 0.8.0 skips such days in the rolling
    # averages (LOAD_MODEL.md 6.6), so nothing is fed and the average is null. Until 0.8.0
    # these days were read as 0 and the average was 0.
    assert body["ewma_7"] is None and body["ewma_days_fed"] == 0

    previous = api_weekly(auth_client, MONDAY - D(days=7)).json()
    assert [r["session_id"] for r in previous["sessions"]] == [before["id"]]
    assert [d["total"] for d in _json_region(previous, "quadriceps")["by_day"]] == pytest.approx(
        [0, 0, 0, 0, 0, 0, 15.21]
    )
    following = api_weekly(auth_client, MONDAY + D(days=7)).json()
    assert [r["session_id"] for r in following["sessions"]] == [after["id"]]
    assert [d["total"] for d in _json_region(following, "quadriceps")["by_day"]] == pytest.approx(
        [15.21, 0, 0, 0, 0, 0, 0]
    )


# --- OpenAPI -------------------------------------------------------------------------------------


def test_openapi_requires_by_day_on_region_summary_and_nowhere_else(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    schemas = spec["components"]["schemas"]
    region = schemas["RegionSummary"]
    assert "by_day" in region["required"]
    by_day = region["properties"]["by_day"]
    assert by_day["type"] == "array"
    assert by_day["items"]["$ref"].endswith("/RegionDay")
    assert "7 entries" in by_day["description"]
    assert region["additionalProperties"] is False

    day = schemas["RegionDay"]
    assert set(day["properties"]) == {"date", "total"}
    assert set(day["required"]) == {"date", "total"}
    assert day["properties"]["date"]["format"] == "date"
    assert day["properties"]["total"]["minimum"] == 0.0
    assert day["additionalProperties"] is False

    weekly = schemas["WeeklySummary"]["properties"]
    assert weekly["regions"]["items"]["$ref"].endswith("/RegionSummary")
    for name in ("RegionalLoadResult", "LoadEstimate", "RegionExposure", "SessionLoadPreview"):
        assert "by_day" not in schemas[name]["properties"], name


def test_weekly_summary_json_rejects_non_consecutive_by_day_dates(kb: KnowledgeBase) -> None:
    """Seven entries are not enough: the dates must be consecutive and in order (a malformed
    producer fails loudly instead of being drawn on the wrong day)."""
    s = _summary(kb, [_input(kb, 1, MONDAY, 100.0)])
    data = s.model_dump(mode="json")

    swapped = copy.deepcopy(data)
    days = swapped["regions"][0]["by_day"]
    days[1], days[2] = days[2], days[1]
    with pytest.raises(ValidationError, match="consecutive"):
        WeeklySummary.model_validate(swapped)

    duplicated = copy.deepcopy(data)
    duplicated["regions"][0]["by_day"][6]["date"] = duplicated["regions"][0]["by_day"][5]["date"]
    with pytest.raises(ValidationError, match="consecutive"):
        WeeklySummary.model_validate(duplicated)
