"""Engine 0.3.0 through the API (docs/API.md "Load endpoints", docs/LOAD_MODEL.md sections 6.9,
8 and 9) and `PATCH /auth/profile` (handedness after signup).

Hand-computed expectations (KB 0.2.0, every activity at moderate intensity -> multiplier 1.0):
- serve practice, count 100: scaled = 100 x 0.15 = 15 AU; shoulder = 15 x (0.8 + 0.8 + 0.6 +
  1.0) = 48, elbow = 15 x (0.6 + 0.6 + 0.8) = 30, forearm_wrist = 15 x (0.4 + 0.6) = 15.
  dominant_side_share 0.9 -> dominant 43.2 / 4.8, 27 / 3, 13.5 / 1.5, dominant_pct 90.
  Split confidence = activity confidence 0.8 x mapping `moderate` 0.75 = 0.6.
- side-to-side drill (conftest default, 5 min high): scaled 5 x 1.3 x 1.3 = 8.45 AU;
  hamstrings = 8.45 x 0.4 = 3.38 (the serve and match entries have no hamstrings weight).
"""

from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import api_create_session, make_activity

WEEKLY_URL = "/api/v1/load/weekly"
EXPLAIN_URL = "/api/v1/load/sessions"
PROFILE_URL = "/api/v1/auth/profile"
ME_URL = "/api/v1/auth/me"

MONDAY = date(2026, 10, 5)
D = timedelta
# KB 0.5.0 / engine 0.5.1: upper_arm and hand join the upper-limb regions of the side split.
UPPER = ["elbow", "forearm_wrist", "hand", "shoulder", "upper_arm"]


def serves(count: int, *, confidence: float = 0.8) -> dict[str, Any]:
    return make_activity(
        name_raw="serves",
        canonical_id="tennis_serve_practice",
        duration_min=None,
        count=count,
        count_unit="serves",
        intensity="moderate",
        confidence=confidence,
    )


def match(count: int, unit: str, *, confidence: float) -> dict[str, Any]:
    # No duration: `missing_quantity` for exposure, yet a serve count is still reported (9.1).
    return make_activity(
        name_raw="match",
        canonical_id="tennis_match",
        kind="match",
        duration_min=None,
        count=count,
        count_unit=unit,
        intensity="moderate",
        confidence=confidence,
    )


def create_on(client: TestClient, day: date, activities: list[dict[str, Any]]) -> str:
    return str(
        api_create_session(client, session_date=day.isoformat(), activities=activities)["id"]
    )


def seed(client: TestClient) -> dict[str, str]:
    """The fixture weeks; returns the session ids by label.

    - MONDAY-21 (logged, no serves): side-to-side drill.
    - MONDAY-7 (previous week): 70 serves + side-to-side drill (hamstrings 3.38).
    - MONDAY (this week): 100 serves; MONDAY+2: a match with 40 "Serves" (counted) and a match
      count of 6 games (not counted).
    """
    create_on(client, MONDAY - D(days=21), [make_activity()])
    create_on(client, MONDAY - D(days=7), [serves(70), make_activity()])
    return {
        "serves": create_on(client, MONDAY, [serves(100)]),
        "match": create_on(
            client,
            MONDAY + D(days=2),
            [match(40, "Serves", confidence=0.5), match(6, "games", confidence=0.9)],
        ),
    }


def weekly(client: TestClient) -> dict[str, Any]:
    res = client.get(WEEKLY_URL, params={"start": MONDAY.isoformat()})
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def regions_by_id(body: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["region_id"]: r for r in body["regions"]}


def set_handedness(client: TestClient, value: str | None) -> dict[str, Any]:
    res = client.patch(PROFILE_URL, json={"handedness": value})
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


# --- weekly side_split -------------------------------------------------------------------------


def test_weekly_side_split_for_right_handed_athlete(auth_client: TestClient) -> None:
    seed(auth_client)
    set_handedness(auth_client, "right")
    body = weekly(auth_client)
    regions = regions_by_id(body)
    expected = {"shoulder": (48.0, 43.2, 4.8), "elbow": (30.0, 27.0, 3.0)}
    expected["forearm_wrist"] = (15.0, 13.5, 1.5)
    # KB 0.5.0 regions, serve scaled 15, share 0.9:
    # upper_arm muscular 15 x 0.6 = 9 + repetition 9 = 18 -> dominant 16.2, non-dominant 1.8
    # hand muscular 15 x 0.4 = 6 + repetition 15 x 0.6 = 9 = 15 -> dominant 13.5, non-dominant 1.5
    expected["upper_arm"] = (18.0, 16.2, 1.8)
    expected["hand"] = (15.0, 13.5, 1.5)
    for region_id, (total, dominant, non_dominant) in expected.items():
        region = regions[region_id]
        assert region["total"] == pytest.approx(total)
        split = region["side_split"]
        assert split["dominant_side"] == "right"
        assert split["dominant"] == pytest.approx(dominant)
        assert split["non_dominant"] == pytest.approx(non_dominant)
        assert split["unsplit"] == pytest.approx(0.0)
        assert split["dominant_pct"] == pytest.approx(90.0)
        assert split["confidence"] == pytest.approx(0.6)
        assert split["unit"] == "AU" and split["label"] == "Estimated"
    # Lower-limb and trunk regions never carry a split.
    for region_id, region in regions.items():
        if region_id not in UPPER:
            assert region["side_split"] is None, region_id
    # Handedness is not part of the stored estimate: setting it makes nothing stale.
    assert body["stale_estimates"] == 0


def test_weekly_side_split_null_without_handedness(auth_client: TestClient) -> None:
    seed(auth_client)
    assert auth_client.get(ME_URL).json()["athlete"]["handedness"] is None
    regions = regions_by_id(weekly(auth_client))
    assert regions["shoulder"]["total"] == pytest.approx(48.0)
    assert all(region["side_split"] is None for region in regions.values())


def test_left_handed_split_has_same_numbers_and_left_side(auth_client: TestClient) -> None:
    seed(auth_client)
    set_handedness(auth_client, "right")
    right = regions_by_id(weekly(auth_client))["shoulder"]["side_split"]
    set_handedness(auth_client, "left")
    left = regions_by_id(weekly(auth_client))["shoulder"]["side_split"]
    assert left["dominant_side"] == "left"
    assert {k: v for k, v in left.items() if k != "dominant_side"} == {
        k: v for k, v in right.items() if k != "dominant_side"
    }


# --- explain side_split ------------------------------------------------------------------------


def test_explain_carries_side_split(auth_client: TestClient) -> None:
    ids = seed(auth_client)
    res = auth_client.get(f"{EXPLAIN_URL}/{ids['serves']}")
    assert res.status_code == 200, res.text
    assert res.json()["side_split"] == {}  # no handedness yet

    set_handedness(auth_client, "right")
    body = auth_client.get(f"{EXPLAIN_URL}/{ids['serves']}").json()
    split = body["side_split"]
    assert list(split) == UPPER  # keys sorted, upper-limb regions only
    assert split["shoulder"]["dominant"] == pytest.approx(43.2)
    assert split["shoulder"]["non_dominant"] == pytest.approx(4.8)
    assert split["elbow"]["dominant_pct"] == pytest.approx(90.0)
    assert split["forearm_wrist"]["confidence"] == pytest.approx(0.6)
    assert body["estimate"]["regional"]["serve_count"] == 100
    assert body["engine_version"] == "0.8.0"
    assert "surface_multiplier" in body["formula"]


def test_explain_side_split_empty_for_session_without_shares(auth_client: TestClient) -> None:
    set_handedness(auth_client, "right")
    ohp = make_activity(
        name_raw="ohp",
        canonical_id="overhead_press",
        kind="strength",
        duration_min=None,
        sets=3,
        reps=10,
        intensity="moderate",
    )  # shoulder exposure, but a strength entry has no dominant_side_share: unsplit only
    session_id = create_on(auth_client, MONDAY, [ohp])
    body = auth_client.get(f"{EXPLAIN_URL}/{session_id}").json()
    assert body["estimate"]["regional"]["region_totals"]["shoulder"] > 0
    assert body["side_split"] == {}


# --- serves ------------------------------------------------------------------------------------


def test_weekly_serves_totals_through_api(auth_client: TestClient) -> None:
    ids = seed(auth_client)
    body = weekly(auth_client)
    served = body["serves"]
    assert served["total"] == 140  # 100 practice + 40 match serves; 6 games not counted
    assert [d["total"] for d in served["by_day"]] == [100, 0, 40, 0, 0, 0, 0]
    assert [d["date"] for d in served["by_day"]] == [d["date"] for d in body["days"]]
    assert served["sessions"] == 2
    # previous week 70 serves: (140 - 70) / 70 x 100 = 100
    assert served["change_vs_previous_week_pct"] == pytest.approx(100.0)
    # logged baseline weeks: MONDAY-7 (70) and MONDAY-21 (0); mean 35 -> (140 - 35) / 35 x 100
    assert served["change_vs_4_week_average_pct"] == pytest.approx(300.0)
    # count-weighted parser confidence: (100 x 0.8 + 40 x 0.5) / 140
    assert served["confidence"] == pytest.approx(100 / 140)
    assert served["source"] == "reported"
    assert served["unit"] == "serves" and served["label"] == "Reported"

    match_explain = auth_client.get(f"{EXPLAIN_URL}/{ids['match']}").json()
    regional = match_explain["estimate"]["regional"]
    assert regional["serve_count"] == 40
    assert regional["serve_confidence"] == pytest.approx(0.5)
    assert regional["serve_source"] == "reported"


def test_weekly_serves_zero_week(auth_client: TestClient) -> None:
    create_on(auth_client, MONDAY, [make_activity()])
    served = weekly(auth_client)["serves"]
    assert served["total"] == 0 and served["sessions"] == 0
    assert served["change_vs_previous_week_pct"] is None
    assert served["change_vs_4_week_average_pct"] is None
    assert served["confidence"] is None and served["source"] is None


# --- regions that dropped to zero --------------------------------------------------------------


def test_region_dropped_to_zero_is_listed(auth_client: TestClient) -> None:
    seed(auth_client)
    set_handedness(auth_client, "right")
    body = weekly(auth_client)
    hamstrings = regions_by_id(body)["hamstrings"]
    assert hamstrings["total"] == 0.0
    assert hamstrings["by_load_type"] == {}
    assert hamstrings["top_contributors"] == []
    assert hamstrings["sessions"] == 0
    assert [d["total"] for d in hamstrings["by_day"]] == [0.0] * 7
    assert hamstrings["confidence"] is None
    assert hamstrings["side_split"] is None
    assert hamstrings["change_vs_previous_week_pct"] == pytest.approx(-100.0)
    assert hamstrings["change_vs_4_week_average_pct"] == pytest.approx(-100.0)
    # Zero-total regions sort last, by id.
    totals = [r["total"] for r in body["regions"]]
    first_zero = totals.index(0.0)
    assert all(t == 0.0 for t in totals[first_zero:])
    zero_ids = [r["region_id"] for r in body["regions"][first_zero:]]
    assert zero_ids == sorted(zero_ids)
    # The weekly confidence ignores zero-total regions (weight 0) and stays defined.
    assert body["confidence"] is not None


# --- PATCH /auth/profile -----------------------------------------------------------------------


def test_profile_patch_requires_auth(client: TestClient) -> None:
    res = client.patch(PROFILE_URL, json={"handedness": "right"})
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "not_authenticated"


def test_profile_patch_sets_and_clears_handedness(
    auth_client: TestClient, other_client: TestClient
) -> None:
    body = set_handedness(auth_client, "right")
    assert body["athlete"]["handedness"] == "right"
    assert set(body) == {"user", "athlete"}
    assert auth_client.get(ME_URL).json()["athlete"]["handedness"] == "right"

    assert set_handedness(auth_client, "left")["athlete"]["handedness"] == "left"
    assert set_handedness(auth_client, None)["athlete"]["handedness"] is None
    assert auth_client.get(ME_URL).json()["athlete"]["handedness"] is None

    # Only the caller's own athlete row changes.
    set_handedness(auth_client, "right")
    assert other_client.get(ME_URL).json()["athlete"]["handedness"] is None


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"handedness": "ambidextrous"},
        # Launch final: display_name became editable (its own tests are in
        # test_launch_gates_names_legal.py); email stays out of this endpoint.
        {"handedness": "right", "email": "someone@example.com"},
        {"display_name": None},
        {"handedness": "right", "date_of_birth": "2015-01-01"},
        {"is_minor": False},
        {"handedness": "right", "athlete_id": "00000000-0000-0000-0000-000000000001"},
    ],
)
def test_profile_patch_rejects_other_fields(auth_client: TestClient, payload: Any) -> None:
    before = auth_client.get(ME_URL).json()
    res = auth_client.patch(PROFILE_URL, json=payload)
    assert res.status_code == 422, res.text
    assert auth_client.get(ME_URL).json() == before
