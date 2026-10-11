"""Phase 4 T3: tournaments and the deterministic pre-tournament brief (docs/API.md
"Tournaments and brief"; AC4.3).

CRUD and validation, the authorisation matrix (401 first, another athlete's tournament is a
404), the detail's matches (linked, or unlinked within the dates) and sessions, a multi-match
day, deletion unlinking matches, and a brief computed by hand from the stored sessions. The
brief's clock is frozen through `app.services.tournaments.utcnow`. No network, no LLM.
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Match
from app.safety.language import find_violations
from tests.conftest import (
    SESSIONS_URL,
    api_create_session,
    collect_strings,
    make_activity,
)

TOURNAMENTS_URL = "/api/v1/tournaments"
NOW = datetime(2026, 10, 15, 12, 0, tzinfo=UTC)  # today (UTC athlete) = 2026-10-15


@pytest.fixture(autouse=True)
def _frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.services.tournaments.utcnow", lambda: NOW)


def _create(client: TestClient, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": "Autumn Open",
        "start_date": "2026-10-20",
        "end_date": "2026-10-25",
        "surface": "clay",
        "location": "Zagreb",
    }
    payload.update(overrides)
    res = client.post(TOURNAMENTS_URL, json=payload)
    assert res.status_code == 201, res.text
    body: dict[str, Any] = res.json()
    return body


def _get(client: TestClient, tournament_id: str) -> dict[str, Any]:
    res = client.get(f"{TOURNAMENTS_URL}/{tournament_id}")
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def _session(client: TestClient, day: str, **overrides: Any) -> str:
    return str(api_create_session(client, session_date=day, **overrides)["id"])


def _match(client: TestClient, session_id: str, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"score": "6-4 6-4", "result": "won"}
    payload.update(overrides)
    res = client.post(f"{SESSIONS_URL}/{session_id}/matches", json=payload)
    assert res.status_code == 201, res.text
    body: dict[str, Any] = res.json()
    return body


TOURNAMENT_KEYS = {
    "id", "name", "start_date", "end_date", "surface", "location", "created_at", "updated_at",
}  # fmt: skip


# --- CRUD and validation ---------------------------------------------------------------------


def test_create_list_get_patch_delete(auth_client: TestClient) -> None:
    created = _create(auth_client, name="  Autumn Open  ")
    assert set(created) == TOURNAMENT_KEYS
    assert (created["name"], created["surface"], created["location"]) == (
        "Autumn Open",
        "clay",
        "Zagreb",
    )
    older = _create(auth_client, name="Summer Cup", start_date="2026-07-01", end_date="2026-07-03")
    listed = auth_client.get(TOURNAMENTS_URL).json()
    assert [t["id"] for t in listed["items"]] == [created["id"], older["id"]]
    assert (listed["total"], listed["limit"], listed["offset"]) == (2, 20, 0)
    page = auth_client.get(TOURNAMENTS_URL, params={"limit": 1, "offset": 1}).json()
    assert [t["id"] for t in page["items"]] == [older["id"]]

    res = auth_client.patch(
        f"{TOURNAMENTS_URL}/{created['id']}", json={"location": None, "end_date": "2026-10-21"}
    )
    assert res.status_code == 200, res.text
    patched = res.json()
    assert (patched["location"], patched["end_date"], patched["name"]) == (
        None,
        "2026-10-21",
        "Autumn Open",
    )
    assert _get(auth_client, created["id"])["end_date"] == "2026-10-21"

    assert auth_client.delete(f"{TOURNAMENTS_URL}/{created['id']}").status_code == 204
    assert auth_client.get(f"{TOURNAMENTS_URL}/{created['id']}").status_code == 404
    assert auth_client.get(TOURNAMENTS_URL).json()["total"] == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": ""},
        {"name": "   "},
        {"name": "x" * 121},
        {"location": "x" * 121},
        {"start_date": "2026-10-20", "end_date": "2026-10-19"},  # end before start
        {"start_date": "2026-10-01", "end_date": "2026-11-02"},  # 32 days
        {"surface": "sand"},
        {"end_date": None},
        {"extra": 1},
    ],
)
def test_create_validation(auth_client: TestClient, overrides: dict[str, Any]) -> None:
    payload = {"name": "Open", "start_date": "2026-10-20", "end_date": "2026-10-22", **overrides}
    res = auth_client.post(TOURNAMENTS_URL, json=payload)
    assert res.status_code == 422, overrides
    assert auth_client.get(TOURNAMENTS_URL).json()["total"] == 0


def test_one_day_and_31_day_tournaments_are_allowed(auth_client: TestClient) -> None:
    _create(auth_client, start_date="2026-10-20", end_date="2026-10-20")
    _create(auth_client, start_date="2026-10-01", end_date="2026-11-01")


@pytest.mark.parametrize(
    "patch",
    [
        {"end_date": "2026-10-19"},
        {"start_date": "2026-10-26"},
        {"start_date": "2026-09-01"},  # 54 days long once merged
    ],
)
def test_patch_rechecks_merged_dates(auth_client: TestClient, patch: dict[str, Any]) -> None:
    created = _create(auth_client)
    res = auth_client.patch(f"{TOURNAMENTS_URL}/{created['id']}", json=patch)
    assert res.status_code == 422
    assert res.json() == {
        "detail": {
            "code": "invalid_range",
            "message": "The range must run from start to end and cover at most 31 days.",
        }
    }
    assert _get(auth_client, created["id"])["start_date"] == "2026-10-20"


@pytest.mark.parametrize("patch", [{}, {"name": None}, {"start_date": None}, {"x": 1}])
def test_patch_validation(auth_client: TestClient, patch: dict[str, Any]) -> None:
    created = _create(auth_client)
    assert auth_client.patch(f"{TOURNAMENTS_URL}/{created['id']}", json=patch).status_code == 422


# --- authorisation ---------------------------------------------------------------------------


def test_every_tournament_endpoint_needs_auth_first(client: TestClient) -> None:
    some = str(uuid.uuid4())
    for method, url, body in (
        ("POST", TOURNAMENTS_URL, {"name": "x"}),
        ("GET", TOURNAMENTS_URL, None),
        ("GET", f"{TOURNAMENTS_URL}/{some}", None),
        ("PATCH", f"{TOURNAMENTS_URL}/{some}", {}),
        ("DELETE", f"{TOURNAMENTS_URL}/{some}", None),
        ("GET", f"{TOURNAMENTS_URL}/not-a-uuid", None),
    ):
        res = client.request(method, url, json=body)
        assert res.status_code == 401, (method, url)
        assert res.json()["detail"]["code"] == "not_authenticated"


def test_another_athletes_tournament_is_404_and_never_listed(
    auth_client: TestClient, other_client: TestClient
) -> None:
    mine = _create(auth_client)
    url = f"{TOURNAMENTS_URL}/{mine['id']}"
    for method, body in (("GET", None), ("PATCH", {"name": "Hijack"}), ("DELETE", None)):
        res = other_client.request(method, url, json=body)
        assert res.status_code == 404, method
        assert res.json()["detail"]["code"] == "not_found"
    assert other_client.get(TOURNAMENTS_URL).json() == {
        "items": [],
        "total": 0,
        "limit": 20,
        "offset": 0,
    }
    assert _get(auth_client, mine["id"])["name"] == "Autumn Open"
    assert auth_client.get(f"{TOURNAMENTS_URL}/{uuid.uuid4()}").status_code == 404


def test_detail_never_includes_another_athletes_sessions_or_matches(
    auth_client: TestClient, other_client: TestClient
) -> None:
    mine = _create(auth_client)
    theirs = _session(other_client, "2026-10-21", duration_min=60, session_rpe=9)
    _match(other_client, theirs)
    _session(other_client, "2026-10-14", duration_min=60, session_rpe=9)
    detail = _get(auth_client, mine["id"])
    assert detail["sessions"] == [] and detail["matches"] == []
    assert detail["brief"]["last_28_days"]["sessions"] == 0
    assert detail["brief"]["last_28_days"]["total_session_rpe_load"] == 0


# --- detail: matches and sessions ------------------------------------------------------------


def test_detail_groups_sessions_by_date_and_matches_by_link_or_date(
    auth_client: TestClient,
) -> None:
    tournament = _create(auth_client)
    other = _create(auth_client, name="Other", start_date="2026-10-01", end_date="2026-10-05")
    before = _session(auth_client, "2026-10-19")
    day1 = _session(auth_client, "2026-10-20", surface="clay")
    day3_a = _session(auth_client, "2026-10-22")
    day3_b = _session(auth_client, "2026-10-22")
    after = _session(auth_client, "2026-10-26")

    linked_before = _match(auth_client, before, tournament_id=tournament["id"])  # qualifying
    unlinked_in_range = _match(auth_client, day1)
    elsewhere = _match(auth_client, day1, tournament_id=other["id"])  # linked elsewhere
    # A multi-match day: two matches in one session and one in another on the same date.
    a1 = _match(auth_client, day3_a, score="6-2 6-2")
    a2 = _match(auth_client, day3_a, score="3-6 6-7(4)", result="lost")
    b1 = _match(auth_client, day3_b, score="ret", result="retired")
    _match(auth_client, after)  # outside the dates and unlinked

    detail = _get(auth_client, tournament["id"])
    assert [m["id"] for m in detail["matches"]] == [
        linked_before["id"],
        unlinked_in_range["id"],
        a1["id"],
        a2["id"],
        b1["id"],
    ]
    assert elsewhere["id"] not in {m["id"] for m in detail["matches"]}
    assert [s["id"] for s in detail["sessions"]] == [day1, day3_a, day3_b]
    assert [s["match_count"] for s in detail["sessions"]] == [2, 2, 1]
    assert sum(1 for m in detail["matches"] if m["session_date"] == "2026-10-22") == 3

    # The other tournament sees only its linked match (it has no sessions in its dates).
    assert [m["id"] for m in _get(auth_client, other["id"])["matches"]] == [elsewhere["id"]]


def test_deleting_a_tournament_unlinks_its_matches(
    auth_client: TestClient, db_session: Session
) -> None:
    tournament = _create(auth_client)
    session = _session(auth_client, "2026-09-01")
    match = _match(auth_client, session, tournament_id=tournament["id"])
    assert auth_client.delete(f"{TOURNAMENTS_URL}/{tournament['id']}").status_code == 204
    stored = auth_client.get(f"{SESSIONS_URL}/{session}").json()["matches"]
    assert [(m["id"], m["tournament_id"]) for m in stored] == [(match["id"], None)]
    db_session.expire_all()
    assert len(db_session.scalars(select(Match)).all()) == 1


# --- the brief, by hand ----------------------------------------------------------------------


def _seed_brief_history(client: TestClient) -> dict[str, str]:
    """Sessions around the windows ending 2026-10-15 (today; the tournament starts 10-20).

    7-day window 10-09..10-15, 28-day window 09-18..10-15.
      A 10-14 tennis clay 60 min RPE 7 -> 420 AU; matches: (no surface -> clay), (hard)
      B 10-10 tennis hard 90 min RPE 5 -> 450 AU; one match (no surface -> hard)
      C 10-01 tennis clay, no duration, activities 30 + 20 min, no RPE -> no load, 50 min
      D 09-18 running 40 min RPE 6 -> 240 AU (first day of the 28-day window)
      E 09-17 tennis clay 60 min RPE 8 -> outside every window
      F 10-16 tennis clay 60 min RPE 8 -> after today: outside every window
    """
    ids = {
        "A": _session(client, "2026-10-14", surface="clay", duration_min=60, session_rpe=7),
        "B": _session(client, "2026-10-10", surface="hard", duration_min=90, session_rpe=5),
        "C": _session(
            client,
            "2026-10-01",
            surface="clay",
            activities=[make_activity(duration_min=30), make_activity(duration_min=20)],
        ),
        "D": _session(
            client,
            "2026-09-18",
            sport="running",
            duration_min=40,
            session_rpe=6,
            activities=[
                make_activity(
                    name_raw="easy run",
                    canonical_id="easy_run",
                    kind="conditioning",
                    duration_min=40,
                )
            ],
        ),
        "E": _session(client, "2026-09-17", surface="clay", duration_min=60, session_rpe=8),
        "F": _session(client, "2026-10-16", surface="clay", duration_min=60, session_rpe=8),
    }
    _match(client, ids["A"])
    _match(client, ids["A"], surface="hard", result="lost", score="4-6 4-6")
    _match(client, ids["B"])
    _match(client, ids["E"])
    _match(client, ids["F"])
    return ids


def _expected_confidence(client: TestClient, session_ids: list[str]) -> float:
    """Value-weighted mean of every regional exposure confidence of the sessions."""
    mass = weighted = 0.0
    for session_id in session_ids:
        estimate = client.get(f"/api/v1/load/sessions/{session_id}").json()["estimate"]
        for exposure in estimate["regional"]["exposures"]:
            mass += exposure["value"]
            weighted += exposure["value"] * exposure["confidence"]
    return weighted / mass


def test_brief_is_computed_from_the_athletes_own_history(auth_client: TestClient) -> None:
    ids = _seed_brief_history(auth_client)
    previous = _create(
        auth_client, name="September Open", start_date="2026-09-01", end_date="2026-09-07"
    )
    _create(auth_client, name="August Cup", start_date="2026-08-01", end_date="2026-08-03")
    # Overlaps the new tournament's start: never "previous".
    _create(auth_client, name="Overlap", start_date="2026-10-15", end_date="2026-10-21")
    p1 = _session(auth_client, "2026-09-02")
    _match(auth_client, p1, tournament_id=previous["id"])
    _match(auth_client, p1, tournament_id=previous["id"], score="2-6 2-6", result="lost")
    p2 = _session(auth_client, "2026-09-05")
    _match(auth_client, p2)  # unlinked but within its dates: counted for it
    _match(auth_client, p2, score="w/o", result="walkover")

    tournament = _create(auth_client)
    brief = _get(auth_client, tournament["id"])["brief"]

    assert (brief["today"], brief["as_of"], brief["days_until_start"]) == (
        "2026-10-15",
        "2026-10-15",
        5,
    )
    assert brief["last_7_days"] == {
        "start": "2026-10-09",
        "end": "2026-10-15",
        "sessions": 2,
        "sessions_with_load": 2,
        "total_session_rpe_load": 870.0,
        "load_label": "Estimated session-RPE load (AU)",
        "confidence": pytest.approx(_expected_confidence(auth_client, [ids["A"], ids["B"]])),
        "source": "reported",
        "matches": 3,
    }
    assert brief["last_28_days"] == {
        "start": "2026-09-18",
        "end": "2026-10-15",
        "sessions": 4,
        "sessions_with_load": 3,
        "total_session_rpe_load": 1110.0,
        "load_label": "Estimated session-RPE load (AU)",
        "confidence": pytest.approx(
            _expected_confidence(auth_client, [ids["A"], ids["B"], ids["C"], ids["D"]])
        ),
        "source": "reported",
        "matches": 3,
    }
    assert brief["surface_exposure_28d"] == {"clay": 110.0, "hard": 90.0}
    assert brief["matches_on_this_surface_28d"] == 1
    assert brief["previous_tournament"] == {
        "id": previous["id"],
        "name": "September Open",
        "start_date": "2026-09-01",
        "end_date": "2026-09-07",
        "matches": 4,
        "result_summary": {"won": 2, "lost": 1, "retired": 0, "walkover": 1, "unfinished": 0},
    }
    assert brief["stale_estimates"] == 0


def test_brief_after_the_start_looks_at_the_days_before_it(
    auth_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed_brief_history(auth_client)
    tournament = _create(auth_client, start_date="2026-10-11", end_date="2026-10-16")
    brief = _get(auth_client, tournament["id"])["brief"]
    # today 10-15, start 10-11: the windows end the day before the start (10-10).
    assert (brief["as_of"], brief["days_until_start"]) == ("2026-10-10", -4)
    assert brief["last_7_days"]["start"] == "2026-10-04"
    assert (brief["last_7_days"]["sessions"], brief["last_7_days"]["matches"]) == (1, 1)
    assert brief["last_7_days"]["total_session_rpe_load"] == 450.0
    assert brief["last_28_days"]["start"] == "2026-09-13"
    # B, C, D and E (09-17 is now inside); A (10-14) and F are after `as_of`.
    assert brief["last_28_days"]["sessions"] == 4
    assert brief["last_28_days"]["total_session_rpe_load"] == 450 + 240 + 480
    assert brief["surface_exposure_28d"] == {"clay": 110.0, "hard": 90.0}
    assert brief["matches_on_this_surface_28d"] == 1  # E's match on clay


def test_brief_on_the_first_day_and_without_surface_or_history(auth_client: TestClient) -> None:
    tournament = _create(auth_client, start_date="2026-10-15", end_date="2026-10-15", surface=None)
    brief = _get(auth_client, tournament["id"])["brief"]
    assert (brief["as_of"], brief["days_until_start"]) == ("2026-10-14", 0)
    for window in ("last_7_days", "last_28_days"):
        assert brief[window]["sessions"] == 0
        assert brief[window]["total_session_rpe_load"] == 0
        assert brief[window]["confidence"] is None
        assert brief[window]["source"] is None
    assert brief["surface_exposure_28d"] == {}
    assert brief["matches_on_this_surface_28d"] is None
    assert brief["previous_tournament"] is None


def test_brief_source_is_the_least_certain_estimate_source(auth_client: TestClient) -> None:
    _session(
        auth_client,
        "2026-10-14",
        duration_min=60,
        session_rpe=6,
        activities=[make_activity(source="ai_estimated")],
    )
    _session(auth_client, "2026-10-13", duration_min=60, session_rpe=6)
    brief = _get(auth_client, _create(auth_client)["id"])["brief"]
    assert brief["last_7_days"]["source"] == "ai_estimated"


def test_brief_text_is_labels_only_and_passes_the_safety_checker(
    auth_client: TestClient,
) -> None:
    _seed_brief_history(auth_client)
    detail = _get(auth_client, _create(auth_client)["id"])
    strings: list[tuple[str, str]] = []
    collect_strings(detail["brief"], strings)
    for path, value in strings:
        assert find_violations(value) == [], path
    labels = {value for path, value in strings if path.endswith("load_label")}
    assert labels == {"Estimated session-RPE load (AU)"}


def test_brief_computes_a_missing_estimate_lazily(
    auth_client: TestClient, db_session: Session
) -> None:
    from app.db.models import LoadEstimateRow

    _session(auth_client, "2026-10-14", duration_min=60, session_rpe=7)
    for row in db_session.scalars(select(LoadEstimateRow)).all():
        db_session.delete(row)
    db_session.commit()
    brief = _get(auth_client, _create(auth_client)["id"])["brief"]
    assert brief["last_7_days"]["total_session_rpe_load"] == 420
    db_session.expire_all()
    assert len(db_session.scalars(select(LoadEstimateRow)).all()) == 1


def test_logs_carry_ids_never_names_or_locations(
    auth_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        created = _create(auth_client, name="SENTINEL-NAME", location="SENTINEL-PLACE")
        _get(auth_client, created["id"])
        auth_client.patch(f"{TOURNAMENTS_URL}/{created['id']}", json={"name": "SENTINEL-2"})
        auth_client.delete(f"{TOURNAMENTS_URL}/{created['id']}")
    for event in ("tournament created", "tournament read", "tournament patched", "deleted"):
        assert any(event in r.getMessage() for r in caplog.records), event
    assert "SENTINEL" not in caplog.text


def test_openapi_documents_the_tournament_endpoints(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    detail = spec["paths"]["/api/v1/tournaments/{tournament_id}"]["get"]
    assert detail["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/TournamentDetail"
    )
    schemas = spec["components"]["schemas"]
    assert set(schemas["TournamentBrief"]["properties"]) == {
        "today", "as_of", "days_until_start", "last_7_days", "last_28_days",
        "surface_exposure_28d", "matches_on_this_surface_28d", "previous_tournament",
        "stale_estimates",
    }  # fmt: skip
    window = schemas["BriefWindow"]["properties"]
    assert {"total_session_rpe_load", "load_label", "confidence", "source"} <= set(window)
    assert "Estimated" in window["total_session_rpe_load"]["description"]
