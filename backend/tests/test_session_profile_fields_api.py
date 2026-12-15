"""Package S (medical and biomechanics review 2026-12-04, migration 0030) through the API:
session start time, the server-set rating time, differential effort, the derived timing
fields, match format / games / doubles, and the profile's backhand and maximum heart rate.

None of the new fields is a parser field: `ParsedSession` and the parser tool schema are
unchanged (test-guarded below)."""

from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import SESSION_FIELD_ORDER, SESSION_MANUAL_FIELDS, Correction, TrainingSession
from app.parser.extras import tool_json_schema
from app.schemas.parsed_session import ParsedSession
from app.schemas.tennis import MatchCreate, MatchIn, SessionExtras
from tests.conftest import SESSIONS_URL, api_explain, make_create_payload, signup_payload

PROFILE = "/api/v1/auth/profile"
ME = "/api/v1/auth/me"
MATCHES = "/api/v1/matches"
EXPORT = "/api/v1/account/export"
T0 = datetime(2026, 11, 10, 9, 0, tzinfo=UTC)
NEW_SESSION_KEYS = {
    "start_time",
    "rpe_rated_at",
    "effort_legs",
    "effort_upper_body",
    "effort_breathing",
    "hours_since_previous_session",
    "rating_delay_hours",
    "rating_recalled",
    "avg_hr_pct_of_max",
}


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def set(self, value: datetime) -> None:
        self.now = value


@pytest.fixture()
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    instance = Clock()
    monkeypatch.setattr("app.services.sessions.utcnow", lambda: instance.now)
    return instance


def _create(client: TestClient, day: str, top: dict[str, Any] | None = None, **session: Any) -> Any:
    payload = make_create_payload(session_date=day, **session)
    payload.update(top or {})
    return client.post(SESSIONS_URL, json=payload)


def _ok(res: Any, status: int = 200) -> dict[str, Any]:
    assert res.status_code == status, res.text
    body: dict[str, Any] = res.json()
    return body


def _get(client: TestClient, session_id: str) -> dict[str, Any]:
    return _ok(client.get(f"{SESSIONS_URL}/{session_id}"))


def _patch(client: TestClient, session_id: str, body: dict[str, Any]) -> Any:
    return client.patch(f"{SESSIONS_URL}/{session_id}", json=body)


def _without(node: Any, key: str) -> Any:
    if isinstance(node, dict):
        return {k: _without(v, key) for k, v in node.items() if k != key}
    if isinstance(node, list):
        return [_without(v, key) for v in node]
    return node


# --- the parser contract is untouched ---------------------------------------------------------


def test_new_fields_are_not_parser_fields() -> None:
    new = {*SESSION_MANUAL_FIELDS, "rpe_rated_at", "format", "games_played", "doubles"}
    assert new.isdisjoint(ParsedSession.model_fields)
    assert new.isdisjoint(MatchIn.model_fields)  # `MatchIn` is part of the parser tool schema
    assert new.isdisjoint(SessionExtras.model_fields)
    assert {"format", "games_played", "doubles"} <= set(MatchCreate.model_fields)
    assert set(SESSION_MANUAL_FIELDS).isdisjoint(SESSION_FIELD_ORDER)
    # The schema the model is given has none of them as a property, at any depth.
    schema = tool_json_schema()
    properties = set(schema["properties"])
    for definition in schema["$defs"].values():
        properties |= set(definition.get("properties", {}))
    assert new.isdisjoint(properties)


# --- session: create, read, patch -------------------------------------------------------------


def test_a_session_without_the_new_fields_reads_them_as_null(
    auth_client: TestClient, clock: Clock
) -> None:
    body = _ok(_create(auth_client, "2026-11-10"), 201)
    assert set(body) >= NEW_SESSION_KEYS
    assert all(body[key] is None for key in NEW_SESSION_KEYS)


def test_create_stores_start_time_and_effort_and_the_server_sets_the_rating_time(
    auth_client: TestClient, clock: Clock, db_session: Session
) -> None:
    body = _ok(
        _create(
            auth_client,
            "2026-11-10",
            {
                "start_time": "07:15",
                "effort_legs": 7,
                "effort_upper_body": 4.5,
                "effort_breathing": 0,
            },
            duration_min=60,
            session_rpe=6,
        ),
        201,
    )
    assert body["start_time"] == "07:15:00"
    assert (body["effort_legs"], body["effort_upper_body"], body["effort_breathing"]) == (
        7.0,
        4.5,
        0.0,
    )
    assert datetime.fromisoformat(body["rpe_rated_at"]) == T0
    # Ended 08:15, rated 09:00: 45 min = 0.75 h -> 0.8.
    assert (body["rating_delay_hours"], body["rating_recalled"]) == (0.8, False)
    assert body["hours_since_previous_session"] is None  # no earlier session
    assert body["avg_hr_pct_of_max"] is None  # no linked workout
    assert _get(auth_client, body["id"]) == body
    # Entered at creation: nothing was corrected.
    assert db_session.query(Correction).count() == 0
    row = db_session.query(TrainingSession).one()
    assert row.session_rpe == 6.0  # the rating itself is untouched by the differential ratings


def test_a_session_without_a_rating_has_no_rating_time(
    auth_client: TestClient, clock: Clock
) -> None:
    body = _ok(_create(auth_client, "2026-11-10", {"start_time": "07:15"}, duration_min=60), 201)
    assert (body["rpe_rated_at"], body["rating_delay_hours"], body["rating_recalled"]) == (
        None,
        None,
        None,
    )


def test_seconds_are_dropped_from_the_start_time(auth_client: TestClient, clock: Clock) -> None:
    body = _ok(_create(auth_client, "2026-11-10", {"start_time": "07:15:42"}), 201)
    assert body["start_time"] == "07:15:00"


def test_patch_sets_changes_and_clears_the_new_fields_with_corrections(
    auth_client: TestClient, clock: Clock, db_session: Session
) -> None:
    session_id = _ok(_create(auth_client, "2026-11-10", duration_min=60), 201)["id"]
    clock.set(datetime(2026, 11, 10, 10, 0, tzinfo=UTC))
    body = _ok(
        _patch(
            auth_client,
            session_id,
            {"effort_breathing": 8, "start_time": "18:30", "effort_legs": 6, "indoor": True},
        )
    )
    assert (body["start_time"], body["effort_legs"], body["effort_breathing"]) == (
        "18:30:00",
        6.0,
        8.0,
    )
    assert body["effort_upper_body"] is None
    # One row per changed field: the documented session fields first, then the hand-entered
    # ones in `SESSION_MANUAL_FIELDS` order. A time of day is stored as `HH:MM:SS`.
    assert [(c["field"], c["before"], c["after"]) for c in body["corrections"]] == [
        ("indoor", None, True),
        ("start_time", None, "18:30:00"),
        ("effort_legs", None, 6),
        ("effort_breathing", None, 8),
    ]
    assert all(c["activity_id"] is None for c in body["corrections"])

    # The stored value again: no new row. Null clears.
    body = _ok(_patch(auth_client, session_id, {"start_time": "18:30", "effort_legs": None}))
    assert (body["start_time"], body["effort_legs"]) == ("18:30:00", None)
    assert [c["field"] for c in body["corrections"]][4:] == ["effort_legs"]
    body = _ok(_patch(auth_client, session_id, {"start_time": None}))
    assert body["start_time"] is None
    assert body["corrections"][-1]["before"] == "18:30:00"
    assert body["corrections"][-1]["after"] is None


def test_the_rating_time_follows_the_rating_and_nothing_else(
    auth_client: TestClient, clock: Clock
) -> None:
    created = _ok(
        _create(auth_client, "2026-11-10", {"start_time": "07:15"}, duration_min=60, session_rpe=6),
        201,
    )
    session_id = created["id"]
    later = datetime(2026, 11, 11, 8, 30, tzinfo=UTC)
    clock.set(later)

    # Other fields, or the same rating again: the rating time stays.
    body = _ok(_patch(auth_client, session_id, {"effort_legs": 5, "session_rpe": 6}))
    assert datetime.fromisoformat(body["rpe_rated_at"]) == T0
    assert (body["rating_delay_hours"], body["rating_recalled"]) == (0.8, False)

    # A changed rating is rated now: ended 08:15 on the 10th, rated 08:30 on the 11th,
    # 24 h 15 min = 24.25 h -> 24.3, which is over 24 h.
    body = _ok(_patch(auth_client, session_id, {"session_rpe": 7}))
    assert datetime.fromisoformat(body["rpe_rated_at"]) == later
    assert (body["rating_delay_hours"], body["rating_recalled"]) == (24.3, True)

    # Without a start time the delay is not known. Rated the day after the session: whether
    # that is over 24 h depends on when it ended, so recall is not known either.
    body = _ok(_patch(auth_client, session_id, {"start_time": None}))
    assert (body["rating_delay_hours"], body["rating_recalled"]) == (None, None)

    # Clearing the rating clears its time.
    body = _ok(_patch(auth_client, session_id, {"session_rpe": None}))
    assert (body["rpe_rated_at"], body["rating_delay_hours"], body["rating_recalled"]) == (
        None,
        None,
        None,
    )


def test_a_rating_given_days_later_is_recalled_even_without_a_start_time(
    auth_client: TestClient, clock: Clock
) -> None:
    session_id = _ok(_create(auth_client, "2026-11-10", duration_min=60), 201)["id"]
    clock.set(datetime(2026, 11, 12, 0, 0, tzinfo=UTC))
    body = _ok(_patch(auth_client, session_id, {"session_rpe": 5}))
    assert (body["rating_delay_hours"], body["rating_recalled"]) == (None, True)


def test_the_client_can_never_send_the_rating_time_or_a_derived_field(
    auth_client: TestClient, clock: Clock
) -> None:
    session_id = _ok(_create(auth_client, "2026-11-10"), 201)["id"]
    for key, value in (
        ("rpe_rated_at", "2026-11-01T00:00:00Z"),
        ("rating_recalled", False),
        ("rating_delay_hours", 1),
        ("hours_since_previous_session", 5),
        ("avg_hr_pct_of_max", 80),
    ):
        assert _patch(auth_client, session_id, {key: value}).status_code == 422, key
        assert _create(auth_client, "2026-11-10", {key: value}).status_code == 422, key
    assert _get(auth_client, session_id)["rpe_rated_at"] is None


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("start_time", "25:00"),
        ("start_time", "7 in the morning"),
        ("start_time", "07:15:00+02:00"),
        ("start_time", "07:15Z"),
        ("effort_legs", -0.1),
        ("effort_legs", 10.1),
        ("effort_upper_body", 11),
        ("effort_breathing", "hard"),
        ("effort_breathing", -1),
    ],
)
def test_out_of_range_session_values_are_422_and_store_nothing(
    auth_client: TestClient, clock: Clock, db_session: Session, key: str, value: Any
) -> None:
    assert _create(auth_client, "2026-11-10", {key: value}).status_code == 422
    assert db_session.query(TrainingSession).count() == 0
    session_id = _ok(_create(auth_client, "2026-11-10"), 201)["id"]
    assert _patch(auth_client, session_id, {key: value}).status_code == 422
    assert _get(auth_client, session_id)[key] is None
    assert db_session.query(Correction).count() == 0


@pytest.mark.parametrize("value", [0, 10, 5.5])
def test_effort_bounds_are_inclusive(auth_client: TestClient, clock: Clock, value: float) -> None:
    session_id = _ok(_create(auth_client, "2026-11-10"), 201)["id"]
    for key in ("effort_legs", "effort_upper_body", "effort_breathing"):
        assert _ok(_patch(auth_client, session_id, {key: value}))[key] == value


def test_differential_effort_changes_no_load_number(auth_client: TestClient, clock: Clock) -> None:
    session_id = _ok(_create(auth_client, "2026-11-10", duration_min=60, session_rpe=6), 201)["id"]
    before = _ok(api_explain(auth_client, session_id))
    _ok(
        _patch(
            auth_client,
            session_id,
            {
                "effort_legs": 10,
                "effort_upper_body": 10,
                "effort_breathing": 10,
                "start_time": "06:00",
            },
        )
    )
    after = _ok(api_explain(auth_client, session_id))
    assert _without(after, "computed_at") == _without(before, "computed_at")


# --- hours since the previous session ---------------------------------------------------------


def test_hours_since_previous_session_across_days_and_within_a_day(
    auth_client: TestClient, clock: Clock
) -> None:
    evening = _ok(_create(auth_client, "2026-11-09", {"start_time": "17:30"}, duration_min=90), 201)
    morning = _ok(_create(auth_client, "2026-11-10", {"start_time": "07:15"}, duration_min=60), 201)
    late = _ok(_create(auth_client, "2026-11-10", {"start_time": "18:00"}, duration_min=45), 201)
    assert evening["hours_since_previous_session"] is None  # nothing before it
    # Ended 19:00 on the 9th, started 07:15 on the 10th: 12 h 15 min = 12.25 -> 12.3.
    assert morning["hours_since_previous_session"] == 12.3
    # Same day: the morning session ended 08:15; 18:00 is 9 h 45 min later = 9.75 -> 9.8.
    assert late["hours_since_previous_session"] == 9.8
    # Reading the morning session again is unchanged by the later one.
    assert _get(auth_client, morning["id"])["hours_since_previous_session"] == 12.3


def test_hours_since_previous_session_is_null_when_the_order_or_end_is_unknown(
    auth_client: TestClient, clock: Clock
) -> None:
    previous = _ok(_create(auth_client, "2026-11-09", duration_min=90), 201)
    current = _ok(_create(auth_client, "2026-11-10", {"start_time": "07:15"}, duration_min=60), 201)
    assert current["hours_since_previous_session"] is None  # previous has no start time

    _ok(_patch(auth_client, previous["id"], {"start_time": "17:30"}))
    assert _get(auth_client, current["id"])["hours_since_previous_session"] == 12.3

    _ok(_patch(auth_client, previous["id"], {"duration_min": None}))
    assert _get(auth_client, current["id"])["hours_since_previous_session"] is None  # no end
    _ok(_patch(auth_client, previous["id"], {"duration_min": 90}))

    # This session without a start time: null.
    _ok(_patch(auth_client, current["id"], {"start_time": None}))
    assert _get(auth_client, current["id"])["hours_since_previous_session"] is None
    _ok(_patch(auth_client, current["id"], {"start_time": "07:15"}))

    # Another session on the same date without a start time: which came first is not known.
    _ok(_create(auth_client, "2026-11-10", duration_min=30), 201)
    assert _get(auth_client, current["id"])["hours_since_previous_session"] is None


def test_overlapping_sessions_have_no_hours_between(auth_client: TestClient, clock: Clock) -> None:
    _ok(_create(auth_client, "2026-11-10", {"start_time": "07:00"}, duration_min=120), 201)
    second = _ok(_create(auth_client, "2026-11-10", {"start_time": "08:00"}, duration_min=30), 201)
    assert second["hours_since_previous_session"] is None


def test_another_athletes_sessions_never_count_as_the_previous_one(
    auth_client: TestClient, other_client: TestClient, clock: Clock
) -> None:
    _ok(_create(other_client, "2026-11-09", {"start_time": "17:30"}, duration_min=90), 201)
    mine = _ok(_create(auth_client, "2026-11-10", {"start_time": "07:15"}, duration_min=60), 201)
    assert mine["hours_since_previous_session"] is None


# --- ownership --------------------------------------------------------------------------------


def test_another_athlete_cannot_read_or_change_the_new_fields(
    auth_client: TestClient, other_client: TestClient, clock: Clock, db_session: Session
) -> None:
    payload = make_create_payload(session_date="2026-11-10")
    payload["extras"] = {"matches": [{"score": "6-4 6-4", "result": "won"}]}
    payload["start_time"] = "07:15"
    payload["effort_legs"] = 7
    session = _ok(auth_client.post(SESSIONS_URL, json=payload), 201)
    match_id = session["matches"][0]["id"]

    assert other_client.get(f"{SESSIONS_URL}/{session['id']}").status_code == 404
    for body in ({"start_time": "09:00"}, {"effort_legs": 1}):
        assert _patch(other_client, session["id"], body).status_code == 404
    res = other_client.patch(f"{MATCHES}/{match_id}", json={"games_played": 3, "doubles": True})
    assert res.status_code == 404
    res = other_client.post(
        f"{SESSIONS_URL}/{session['id']}/matches",
        json={"result": "won", "format": "pro_set", "games_played": 14},
    )
    assert res.status_code == 404

    unchanged = _get(auth_client, session["id"])
    assert (unchanged["start_time"], unchanged["effort_legs"]) == ("07:15:00", 7.0)
    assert unchanged["matches"] == session["matches"]
    assert db_session.query(Correction).count() == 0
    # The other athlete's own list holds nothing of it.
    assert other_client.get(SESSIONS_URL).json()["total"] == 0


# --- matches ----------------------------------------------------------------------------------


def test_match_detail_on_create_patch_and_read(auth_client: TestClient, clock: Clock) -> None:
    session_id = _ok(_create(auth_client, "2026-11-10"), 201)["id"]
    url = f"{SESSIONS_URL}/{session_id}/matches"
    plain = _ok(auth_client.post(url, json={"score": "6-4 6-4", "result": "won"}), 201)
    assert (plain["format"], plain["games_played"], plain["doubles"]) == (None, None, None)

    full = _ok(
        auth_client.post(
            url,
            json={
                "score": "6-4 3-6 7-6(5)",
                "result": "won",
                "format": "best_of_3",
                "games_played": 32,
                "doubles": True,
            },
        ),
        201,
    )
    assert (full["format"], full["games_played"], full["doubles"]) == ("best_of_3", 32, True)

    patched = _ok(
        auth_client.patch(
            f"{MATCHES}/{plain['id']}",
            json={"format": "pro_set", "games_played": 14, "doubles": False},
        )
    )
    assert (patched["format"], patched["games_played"], patched["doubles"]) == (
        "pro_set",
        14,
        False,
    )
    assert (patched["score"], patched["result"]) == ("6-4 6-4", "won")

    # Only the keys sent change; null clears.
    patched = _ok(auth_client.patch(f"{MATCHES}/{plain['id']}", json={"games_played": None}))
    assert (patched["format"], patched["games_played"], patched["doubles"]) == (
        "pro_set",
        None,
        False,
    )
    patched = _ok(auth_client.patch(f"{MATCHES}/{full['id']}", json={"self_rating": 8}))
    assert (patched["format"], patched["games_played"], patched["doubles"]) == (
        "best_of_3",
        32,
        True,
    )

    detail = _get(auth_client, session_id)
    assert [(m["format"], m["games_played"], m["doubles"]) for m in detail["matches"]] == [
        ("pro_set", None, False),
        ("best_of_3", 32, True),
    ]


def test_match_details_ride_beside_extras_when_a_session_is_saved(
    auth_client: TestClient, clock: Clock
) -> None:
    payload = make_create_payload(session_date="2026-11-10")
    payload["extras"] = {
        "matches": [
            {"score": "6-4 6-4", "result": "won"},
            {"score": "4-6 2-6", "result": "lost"},
            {"result": "walkover", "score": "w/o"},
        ]
    }
    payload["match_details"] = [
        {"position": 2, "games_played": 0, "format": "other"},
        {"position": 0, "format": "best_of_3", "games_played": 20, "doubles": False},
    ]
    body = _ok(auth_client.post(SESSIONS_URL, json=payload), 201)
    assert [(m["format"], m["games_played"], m["doubles"]) for m in body["matches"]] == [
        ("best_of_3", 20, False),
        (None, None, None),
        ("other", 0, None),
    ]


@pytest.mark.parametrize(
    "details",
    [
        [{"position": 1, "games_played": 3}],  # no such match
        [{"position": 0, "games_played": 3}, {"position": 0, "doubles": True}],  # twice
        [{"position": 0, "games_played": -1}],
        [{"position": 0, "format": "best_of_7"}],
        [{"position": 0, "score": "6-0"}],  # not a detail field
    ],
)
def test_invalid_match_details_are_422(
    auth_client: TestClient, clock: Clock, db_session: Session, details: list[dict[str, Any]]
) -> None:
    payload = make_create_payload(session_date="2026-11-10")
    payload["extras"] = {"matches": [{"score": "6-4 6-4", "result": "won"}]}
    payload["match_details"] = details
    assert auth_client.post(SESSIONS_URL, json=payload).status_code == 422
    assert db_session.query(TrainingSession).count() == 0


def test_match_details_without_matches_are_422(auth_client: TestClient, clock: Clock) -> None:
    payload = make_create_payload(session_date="2026-11-10")
    payload["match_details"] = [{"position": 0, "games_played": 3}]
    assert auth_client.post(SESSIONS_URL, json=payload).status_code == 422


def test_the_parser_shaped_match_inside_extras_rejects_the_new_keys(
    auth_client: TestClient, clock: Clock
) -> None:
    """`extras.matches[]` is `MatchIn`, the shape the parser proposes: it stays as it was."""
    payload = make_create_payload(session_date="2026-11-10")
    payload["extras"] = {"matches": [{"result": "won", "games_played": 12}]}
    assert auth_client.post(SESSIONS_URL, json=payload).status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        {"format": "best_of_7"},
        {"format": 3},
        {"games_played": -1},
        {"games_played": 201},
        {"games_played": 12.5},
        {"doubles": "sometimes"},
    ],
)
def test_out_of_range_match_values_are_422(
    auth_client: TestClient, clock: Clock, body: dict[str, Any]
) -> None:
    session_id = _ok(_create(auth_client, "2026-11-10"), 201)["id"]
    url = f"{SESSIONS_URL}/{session_id}/matches"
    assert auth_client.post(url, json={"result": "won", **body}).status_code == 422
    match = _ok(auth_client.post(url, json={"result": "won"}), 201)
    assert auth_client.patch(f"{MATCHES}/{match['id']}", json=body).status_code == 422
    stored = _get(auth_client, session_id)["matches"]
    assert [(m["format"], m["games_played"], m["doubles"]) for m in stored] == [(None, None, None)]


@pytest.mark.parametrize("fmt", ["best_of_3", "best_of_5", "pro_set", "tiebreak_sets", "other"])
def test_every_match_format_is_accepted(auth_client: TestClient, clock: Clock, fmt: str) -> None:
    session_id = _ok(_create(auth_client, "2026-11-10"), 201)["id"]
    res = auth_client.post(
        f"{SESSIONS_URL}/{session_id}/matches",
        json={"result": "won", "format": fmt, "games_played": 200},
    )
    assert (_ok(res, 201)["format"], res.json()["games_played"]) == (fmt, 200)


# --- profile ----------------------------------------------------------------------------------


def test_profile_backhand_and_max_heart_rate_set_read_and_clear(auth_client: TestClient) -> None:
    me = _ok(auth_client.get(ME))["athlete"]
    assert (me["backhand"], me["max_heart_rate"]) == (None, None)

    body = _ok(auth_client.patch(PROFILE, json={"backhand": "two_handed", "max_heart_rate": 195}))
    assert (body["athlete"]["backhand"], body["athlete"]["max_heart_rate"]) == ("two_handed", 195)
    assert _ok(auth_client.get(ME))["athlete"] == body["athlete"]

    # Absent keys stay; null clears one at a time.
    body = _ok(auth_client.patch(PROFILE, json={"backhand": "one_handed"}))
    assert (body["athlete"]["backhand"], body["athlete"]["max_heart_rate"]) == ("one_handed", 195)
    body = _ok(auth_client.patch(PROFILE, json={"max_heart_rate": None}))
    assert (body["athlete"]["backhand"], body["athlete"]["max_heart_rate"]) == ("one_handed", None)
    body = _ok(auth_client.patch(PROFILE, json={"backhand": None, "handedness": "left"}))
    assert (body["athlete"]["backhand"], body["athlete"]["handedness"]) == (None, "left")


@pytest.mark.parametrize("value", [100, 230])
def test_max_heart_rate_bounds_are_inclusive(auth_client: TestClient, value: int) -> None:
    body = _ok(auth_client.patch(PROFILE, json={"max_heart_rate": value}))
    assert body["athlete"]["max_heart_rate"] == value


@pytest.mark.parametrize(
    "body",
    [
        {"max_heart_rate": 99},
        {"max_heart_rate": 231},
        {"max_heart_rate": 150.5},
        {"max_heart_rate": "150"},
        {"max_heart_rate": True},
        {"backhand": "both"},
        {"backhand": "left"},
        {"backhand": 2},
    ],
)
def test_out_of_range_profile_values_are_422_and_change_nothing(
    auth_client: TestClient, body: dict[str, Any]
) -> None:
    _ok(auth_client.patch(PROFILE, json={"backhand": "two_handed", "max_heart_rate": 180}))
    assert auth_client.patch(PROFILE, json=body).status_code == 422
    me = _ok(auth_client.get(ME))["athlete"]
    assert (me["backhand"], me["max_heart_rate"]) == ("two_handed", 180)


def test_one_athletes_profile_change_never_touches_another(
    auth_client: TestClient, other_client: TestClient
) -> None:
    _ok(auth_client.patch(PROFILE, json={"backhand": "two_handed", "max_heart_rate": 188}))
    other = _ok(other_client.get(ME))["athlete"]
    assert (other["backhand"], other["max_heart_rate"]) == (None, None)


def test_signup_does_not_take_the_new_profile_fields(client: TestClient) -> None:
    for extra in ({"max_heart_rate": 190}, {"backhand": "one_handed"}):
        res = client.post("/api/v1/auth/signup", json=signup_payload(**extra))
        assert res.status_code == 422, extra


# --- account export ---------------------------------------------------------------------------


def test_the_export_carries_every_new_field(auth_client: TestClient, clock: Clock) -> None:
    _ok(auth_client.patch(PROFILE, json={"backhand": "one_handed", "max_heart_rate": 191}))
    payload = make_create_payload(session_date="2026-11-10", duration_min=60, session_rpe=6)
    payload["extras"] = {"matches": [{"score": "6-4 6-4", "result": "won"}]}
    payload["match_details"] = [
        {"position": 0, "format": "best_of_3", "games_played": 20, "doubles": True}
    ]
    payload.update({"start_time": "07:15", "effort_legs": 7, "effort_breathing": 3})
    _ok(auth_client.post(SESSIONS_URL, json=payload), 201)

    doc = _ok(auth_client.get(EXPORT, params={"format": "json"}))
    assert (doc["profile"]["backhand"], doc["profile"]["max_heart_rate"]) == ("one_handed", 191)
    (session,) = doc["tables"]["sessions"]
    assert session["start_time"] == "07:15:00"
    assert datetime.fromisoformat(session["rpe_rated_at"]) == T0
    assert (session["effort_legs"], session["effort_upper_body"], session["effort_breathing"]) == (
        7.0,
        None,
        3.0,
    )
    (match,) = doc["tables"]["matches"]
    assert (match["format"], match["games_played"], match["doubles"]) == ("best_of_3", 20, True)
    for fmt in ("csv", "pdf"):
        assert auth_client.get(EXPORT, params={"format": fmt}).status_code == 200, fmt
