"""Hardening H2: `GET /sessions?from&to` (inclusive local dates) and `wearable_linked` per item
(docs/API.md "GET /sessions")."""

import datetime as dt
from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import SESSIONS_URL, api_create_session, make_create_payload
from tests.imports_helpers import (  # noqa: F401  (fixtures)
    WORKOUTS,
    batch_workout,
    berlin,
    clock,
    create_session,
    only_workouts,
    post_batch,
    settings_box,
    upload_dir,
    world,
)
from tests.test_permissions import Person, World


def _save_on(client: TestClient, day: str) -> str:
    payload = make_create_payload()
    payload["session"]["session_date"] = day
    res = client.post(SESSIONS_URL, json=payload)
    assert res.status_code == 201, res.text
    return str(res.json()["id"])


def _list(client: TestClient, **params: Any) -> Any:
    return client.get(SESSIONS_URL, params=params)


def test_from_and_to_are_inclusive_and_total_counts_the_filtered_sessions(
    auth_client: TestClient, other_client: TestClient
) -> None:
    ids = {day: _save_on(auth_client, day) for day in
           ("2026-09-30", "2026-10-01", "2026-10-03", "2026-10-05", "2026-10-06")}  # fmt: skip
    _save_on(other_client, "2026-10-03")  # another athlete's: never listed

    body = _list(auth_client, **{"from": "2026-10-01", "to": "2026-10-05"}).json()
    assert [item["id"] for item in body["items"]] == [
        ids["2026-10-05"], ids["2026-10-03"], ids["2026-10-01"]
    ]  # fmt: skip
    assert body["total"] == 3

    only_from = _list(auth_client, **{"from": "2026-10-05"}).json()
    assert {item["id"] for item in only_from["items"]} == {ids["2026-10-05"], ids["2026-10-06"]}
    assert only_from["total"] == 2
    only_to = _list(auth_client, to="2026-09-30").json()
    assert [item["id"] for item in only_to["items"]] == [ids["2026-09-30"]]

    single_day = _list(auth_client, **{"from": "2026-10-03", "to": "2026-10-03"}).json()
    assert [item["id"] for item in single_day["items"]] == [ids["2026-10-03"]]
    empty = _list(auth_client, **{"from": "2026-10-07", "to": "2026-10-08"}).json()
    assert empty == {"items": [], "total": 0, "limit": 20, "offset": 0}

    unfiltered = _list(auth_client).json()
    assert unfiltered["total"] == 5


def test_paging_applies_within_the_range(auth_client: TestClient) -> None:
    days = [f"2026-10-0{n}" for n in range(1, 6)]
    ids = [_save_on(auth_client, day) for day in days]
    page = _list(auth_client, **{"from": "2026-10-02", "to": "2026-10-05", "limit": 2}).json()
    assert [item["id"] for item in page["items"]] == [ids[4], ids[3]]
    assert page["total"] == 4
    rest = _list(
        auth_client, **{"from": "2026-10-02", "to": "2026-10-05", "limit": 2, "offset": 2}
    ).json()
    assert [item["id"] for item in rest["items"]] == [ids[2], ids[1]]


def test_to_before_from_and_ranges_over_366_days_are_invalid_range(
    auth_client: TestClient,
) -> None:
    api_create_session(auth_client)
    expected = {
        "detail": {
            "code": "invalid_range",
            "message": "The range must run from start to end and cover at most 366 days.",
        }
    }
    reversed_range = _list(auth_client, **{"from": "2026-10-02", "to": "2026-10-01"})
    assert reversed_range.status_code == 422
    assert reversed_range.json() == expected
    # 2025-01-01 .. 2026-01-01 is 366 days inclusive (accepted); one more day is refused.
    assert _list(auth_client, **{"from": "2025-01-01", "to": "2026-01-01"}).status_code == 200
    too_long = _list(auth_client, **{"from": "2025-01-01", "to": "2026-01-02"})
    assert too_long.status_code == 422
    assert too_long.json() == expected
    # A leap year: 2024-01-01 .. 2024-12-31 is exactly 366 days.
    assert _list(auth_client, **{"from": "2024-01-01", "to": "2024-12-31"}).status_code == 200


def test_malformed_dates_are_request_validation_errors(auth_client: TestClient) -> None:
    for params in ({"from": "2026-13-01"}, {"to": "yesterday"}, {"from": ""}):
        res = _list(auth_client, **params)
        assert res.status_code == 422
        entry = res.json()["detail"][0]
        assert entry["loc"][0] == "query" and set(entry) == {"loc", "msg", "type"}


def test_range_requires_authentication(client: TestClient) -> None:
    res = client.get(SESSIONS_URL, params={"from": "2026-10-01", "to": "2026-10-02"})
    assert res.status_code == 401


# --- wearable_linked -----------------------------------------------------------------------------


def _flags(person: Person) -> dict[str, bool]:
    body = person.client.get(SESSIONS_URL, params={"limit": 100}).json()
    return {item["id"]: item["wearable_linked"] for item in body["items"]}


def test_wearable_linked_follows_link_unlink_and_add(world: World) -> None:  # noqa: F811
    ana = berlin(world)
    linked = create_session(ana, dt.date(2026, 10, 5), duration=60, rpe=6)
    plain = create_session(ana, dt.date(2026, 10, 6), duration=45, rpe=5)
    start_a = dt.datetime(2026, 10, 5, 15, 0, tzinfo=dt.UTC)
    start_b = dt.datetime(2026, 10, 7, 15, 0, tzinfo=dt.UTC)
    res = post_batch(ana, [batch_workout("w-a", start_a), batch_workout("w-b", start_b)])
    assert res.status_code in (200, 201), res.text
    workouts = sorted(only_workouts(ana), key=lambda item: item["workout"]["start_at"])
    workout_a, workout_b = (str(item["workout"]["id"]) for item in workouts)

    assert _flags(ana) == {linked: False, plain: False}

    res = ana.client.post(f"{WORKOUTS}/{workout_a}/link", json={"session_id": linked})
    assert res.status_code == 200, res.text
    assert _flags(ana) == {linked: True, plain: False}
    assert ana.client.get(f"{SESSIONS_URL}/{linked}").json()["wearable_linked"] is True
    assert ana.client.get(f"{SESSIONS_URL}/{plain}").json()["wearable_linked"] is False

    assert ana.client.post(f"{WORKOUTS}/{workout_a}/unlink", json={}).status_code == 200
    assert _flags(ana) == {linked: False, plain: False}

    res = ana.client.post(f"{WORKOUTS}/{workout_b}/add", json={"session_rpe": 6})
    assert res.status_code == 200, res.text
    added = str(res.json()["created_session_id"])
    assert _flags(ana) == {linked: False, plain: False, added: True}
    ranged = ana.client.get(SESSIONS_URL, params={"from": "2026-10-07", "to": "2026-10-07"})
    assert [(i["id"], i["wearable_linked"]) for i in ranged.json()["items"]] == [(added, True)]
    assert ana.client.get(f"{SESSIONS_URL}/{added}").json()["wearable_linked"] is True
