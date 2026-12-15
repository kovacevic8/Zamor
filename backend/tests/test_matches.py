"""Phase 4 T3: matches (docs/API.md "Matches"; AC4.2).

Score validation and normalisation, the walkover pairing, a result without a score and
`retired_by` (Phase 5 T0, docs/PROGRESS.md "Decisions" 2026-10-11 items 1 and 2), matches carried by
`SessionCreateRequest.extras`, the per-session cap, partial PATCH semantics, the authorisation
matrix (401 first, another athlete's session/match/tournament is a 404, never a 403), the
cascade with the session and logs that never carry match details. No network, no LLM.
"""

import logging
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Match
from app.schemas.tennis import MAX_MATCHES_PER_SESSION, MatchIn, normalize_score
from tests.conftest import SESSIONS_URL, api_create_session, make_create_payload

MATCHES_URL = "/api/v1/matches"
EN_DASH = chr(0x2013)
TOURNAMENTS_URL = "/api/v1/tournaments"


def _matches_url(session_id: str) -> str:
    return f"{SESSIONS_URL}/{session_id}/matches"


def _match(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"score": "6-4 6-3", "result": "won"}
    base.update(overrides)
    return base


def _add(client: TestClient, session_id: str, **overrides: Any) -> dict[str, Any]:
    res = client.post(_matches_url(session_id), json=_match(**overrides))
    assert res.status_code == 201, res.text
    body: dict[str, Any] = res.json()
    return body


def _tournament(client: TestClient, **overrides: Any) -> dict[str, Any]:
    payload = {"name": "Club Open", "start_date": "2026-09-20", "end_date": "2026-09-22"}
    payload.update(overrides)
    res = client.post(TOURNAMENTS_URL, json=payload)
    assert res.status_code == 201, res.text
    body: dict[str, Any] = res.json()
    return body


def _detail(client: TestClient, session_id: str) -> dict[str, Any]:
    res = client.get(f"{SESSIONS_URL}/{session_id}")
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


MATCH_KEYS = {
    "id", "session_id", "session_date", "position", "score", "result", "retired_by",
    "opponent_level",
    "surface", "self_rating", "tournament_id", "created_at", "updated_at",
    # 2026-12-04 (migration 0030): hand-entered match detail.
    "format", "games_played", "doubles",
}  # fmt: skip


# --- score format ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "stored"),
    [
        ("6-4 6-3", "6-4 6-3"),
        ("6-4, 3-6, 7-6 (5)", "6-4 3-6 7-6(5)"),
        (f"7{EN_DASH}6(10)  6{EN_DASH}4", "7-6(10) 6-4"),  # en dashes from a phone keyboard
        ("6 - 4 6 - 2", "6-4 6-2"),
        ("6-4 3-6 6-7(8) 7-5 10-8", "6-4 3-6 6-7(8) 7-5 10-8"),  # five sets
        ("6-4 2-1 RET", "6-4 2-1 ret"),
        ("ret", "ret"),
        ("W/O", "w/o"),
        ("0-6", "0-6"),
    ],
)
def test_valid_scores_are_stored_normalised(auth_client: TestClient, raw: str, stored: str) -> None:
    session = api_create_session(auth_client)
    result = "walkover" if stored == "w/o" else "won"
    body = _add(auth_client, session["id"], score=raw, result=result)
    assert body["score"] == stored
    assert normalize_score(raw) == stored


@pytest.mark.parametrize(
    "score",
    [
        "",
        "   ",
        "6-4 6-4 6-4 6-4 6-4 6-4",  # six sets
        "6:4",
        "6/4",
        "100-1",
        "6-4(123)",
        "6-",
        "won easily",
        "ret ret",
        "6-4 w/o",
        "w/o 6-4",
        "ret 6-4",
        "6-4 6-3 retired",
        "x" * 201,
    ],
)
def test_invalid_scores_are_422_and_store_nothing(
    auth_client: TestClient, db_session: Session, score: str
) -> None:
    session = api_create_session(auth_client)
    res = auth_client.post(_matches_url(session["id"]), json=_match(score=score))
    assert res.status_code == 422, score
    assert db_session.scalars(select(Match)).all() == []


def test_walkover_score_and_result_go_together(auth_client: TestClient) -> None:
    session = api_create_session(auth_client)
    url = _matches_url(session["id"])
    assert auth_client.post(url, json=_match(score="w/o", result="won")).status_code == 422
    assert auth_client.post(url, json=_match(score="6-4", result="walkover")).status_code == 422
    assert auth_client.post(url, json=_match(score="w/o", result="walkover")).status_code == 201


@pytest.mark.parametrize(
    "overrides",
    [
        {"result": "draw"},
        {"self_rating": 0},
        {"self_rating": 11},
        {"self_rating": 7.5},
        {"opponent_level": ""},
        {"opponent_level": "x" * 41},
        {"surface": "sand"},
        {"tournament_id": "not-a-uuid"},
        {"extra": 1},
    ],
)
def test_field_validation(auth_client: TestClient, overrides: dict[str, Any]) -> None:
    session = api_create_session(auth_client)
    res = auth_client.post(_matches_url(session["id"]), json=_match(**overrides))
    assert res.status_code == 422, overrides


def test_match_in_rejects_a_missing_result_and_defaults_score_and_retired_by_to_null() -> None:
    """Phase 5 T0: a result without a score is real data (score null); a result is required."""
    with pytest.raises(ValueError):
        MatchIn.model_validate({"score": "6-4"})
    match = MatchIn.model_validate({"result": "won"})
    assert (match.score, match.retired_by) == (None, None)
    assert MatchIn.model_validate({"score": None, "result": "lost"}).score is None


# --- result without a score (Phase 5 T0 decision 1) ------------------------------------------


@pytest.mark.parametrize("result", ["won", "lost", "retired", "walkover", "unfinished"])
def test_a_null_score_is_saved_and_returned_for_every_result(
    auth_client: TestClient, db_session: Session, result: str
) -> None:
    session = api_create_session(auth_client)
    body = _add(auth_client, session["id"], score=None, result=result)
    assert (body["score"], body["result"], body["retired_by"]) == (None, result, None)
    assert _detail(auth_client, session["id"])["matches"] == [body]
    stored = db_session.scalars(select(Match)).one()
    assert stored.score is None


def test_an_absent_score_is_null(auth_client: TestClient) -> None:
    session = api_create_session(auth_client)
    res = auth_client.post(_matches_url(session["id"]), json={"result": "lost"})
    assert res.status_code == 201, res.text
    assert res.json()["score"] is None


def test_a_walkover_may_have_a_null_score_but_w_o_still_needs_walkover(
    auth_client: TestClient,
) -> None:
    session = api_create_session(auth_client)
    url = _matches_url(session["id"])
    assert _add(auth_client, session["id"], score=None, result="walkover")["score"] is None
    assert auth_client.post(url, json=_match(score="w/o", result="lost")).status_code == 422
    assert auth_client.post(url, json=_match(score="6-4", result="walkover")).status_code == 422


def test_patch_clears_and_restores_the_score(auth_client: TestClient) -> None:
    session = api_create_session(auth_client)
    match = _add(auth_client, session["id"])
    url = f"{MATCHES_URL}/{match['id']}"
    res = auth_client.patch(url, json={"score": None})
    assert res.status_code == 200, res.text
    assert (res.json()["score"], res.json()["result"]) == (None, "won")
    assert _detail(auth_client, session["id"])["matches"][0]["score"] is None
    res = auth_client.patch(url, json={"score": "7-5 6-4"})
    assert res.status_code == 200, res.text
    assert res.json()["score"] == "7-5 6-4"


def test_patch_a_w_o_walkover_to_a_null_score_and_back_to_a_result(
    auth_client: TestClient,
) -> None:
    session = api_create_session(auth_client)
    match = _add(auth_client, session["id"], score="w/o", result="walkover")
    url = f"{MATCHES_URL}/{match['id']}"
    body = auth_client.patch(url, json={"score": None}).json()
    assert (body["score"], body["result"]) == (None, "walkover")
    # With no score, the result can change freely.
    body = auth_client.patch(url, json={"result": "lost"}).json()
    assert (body["score"], body["result"]) == (None, "lost")
    # A `w/o` score on a non-walkover is still refused on the merged match.
    res = auth_client.patch(url, json={"score": "w/o"})
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "invalid_match"


def test_extras_on_create_store_a_null_score(auth_client: TestClient) -> None:
    payload = make_create_payload(session_date="2026-09-21")
    payload["extras"] = {
        "matches": [
            {"result": "lost"},
            _match(score=None, result="walkover"),
            _match(score="6-2 1-0 ret", result="won", retired_by="opponent"),
        ]
    }
    res = auth_client.post(SESSIONS_URL, json=payload)
    assert res.status_code == 201, res.text
    body = res.json()
    assert [(m["score"], m["result"], m["retired_by"]) for m in body["matches"]] == [
        (None, "lost", None),
        (None, "walkover", None),
        ("6-2 1-0 ret", "won", "opponent"),
    ]
    assert _detail(auth_client, body["id"])["matches"] == body["matches"]


# --- retired_by (Phase 5 T0 decision 2) ------------------------------------------------------


@pytest.mark.parametrize(
    ("score", "result", "retired_by"),
    [
        (None, "retired", "self"),
        (None, "retired", "opponent"),
        ("6-4 2-1 ret", "won", "opponent"),
        ("4-6 1-2 ret", "lost", "self"),
        ("ret", "unfinished", "self"),
        ("ret", "retired", "opponent"),
        ("6-4 2-1", "retired", "self"),
        ("6-4 2-1 ret", "won", None),
    ],
)
def test_retired_by_is_accepted_with_a_retirement(
    auth_client: TestClient, score: str | None, result: str, retired_by: str | None
) -> None:
    session = api_create_session(auth_client)
    body = _add(auth_client, session["id"], score=score, result=result, retired_by=retired_by)
    assert (body["score"], body["result"], body["retired_by"]) == (score, result, retired_by)
    assert _detail(auth_client, session["id"])["matches"][0]["retired_by"] == retired_by


@pytest.mark.parametrize(
    ("score", "result", "retired_by"),
    [
        ("6-4 6-3", "won", "opponent"),
        (None, "lost", "self"),
        ("w/o", "walkover", "opponent"),
        (None, "walkover", "self"),
        ("6-4 2-1", "unfinished", "self"),
        ("6-4 ret", "retired", "coach"),
        ("6-4 ret", "retired", ""),
    ],
)
def test_retired_by_without_a_retirement_or_unknown_is_422_and_stores_nothing(
    auth_client: TestClient,
    db_session: Session,
    score: str | None,
    result: str,
    retired_by: str,
) -> None:
    session = api_create_session(auth_client)
    res = auth_client.post(
        _matches_url(session["id"]),
        json=_match(score=score, result=result, retired_by=retired_by),
    )
    assert res.status_code == 422, (score, result, retired_by)
    assert db_session.scalars(select(Match)).all() == []
    payload = make_create_payload()
    payload["extras"] = {"matches": [_match(score=score, result=result, retired_by=retired_by)]}
    assert auth_client.post(SESSIONS_URL, json=payload).status_code == 422


def test_patch_sets_and_clears_retired_by(auth_client: TestClient) -> None:
    session = api_create_session(auth_client)
    match = _add(auth_client, session["id"], score="6-4 2-1 ret", result="won")
    url = f"{MATCHES_URL}/{match['id']}"
    body = auth_client.patch(url, json={"retired_by": "opponent"}).json()
    assert body["retired_by"] == "opponent"
    # An unrelated patch keeps it.
    body = auth_client.patch(url, json={"self_rating": 6}).json()
    assert (body["retired_by"], body["self_rating"]) == ("opponent", 6)
    body = auth_client.patch(url, json={"retired_by": None}).json()
    assert body["retired_by"] is None
    assert _detail(auth_client, session["id"])["matches"][0]["retired_by"] is None


def test_patch_rechecks_retired_by_against_the_merged_match(auth_client: TestClient) -> None:
    session = api_create_session(auth_client)
    match = _add(auth_client, session["id"], score=None, result="retired", retired_by="self")
    url = f"{MATCHES_URL}/{match['id']}"
    # Changing the result away from `retired` while `retired_by` stays set is refused.
    res = auth_client.patch(url, json={"result": "lost"})
    assert res.status_code == 422
    assert res.json() == {
        "detail": {
            "code": "invalid_match",
            "message": "retired_by needs result 'retired' or a score ending in 'ret'",
        }
    }
    assert _detail(auth_client, session["id"])["matches"][0] == match
    # A score ending in `ret` keeps it valid; clearing it in the same patch also works.
    body = auth_client.patch(url, json={"result": "lost", "score": "3-6 0-1 ret"}).json()
    assert (body["result"], body["retired_by"]) == ("lost", "self")
    res = auth_client.patch(url, json={"score": "3-6"})
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "invalid_match"
    body = auth_client.patch(url, json={"score": "3-6", "retired_by": None}).json()
    assert (body["score"], body["result"], body["retired_by"]) == ("3-6", "lost", None)
    # Setting it on a match without a retirement is refused.
    res = auth_client.patch(url, json={"retired_by": "opponent"})
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "invalid_match"


# --- create and read -------------------------------------------------------------------------


def test_create_appends_in_order_and_shows_on_the_session_and_in_history(
    auth_client: TestClient,
) -> None:
    session = api_create_session(auth_client, session_date="2026-09-28", surface="clay")
    first = _add(auth_client, session["id"], opponent_level=" 4.5 ", self_rating=7, surface="hard")
    second = _add(auth_client, session["id"], score="3-6 4-6", result="lost")
    assert set(first) == MATCH_KEYS
    assert (first["position"], second["position"]) == (0, 1)
    assert first["session_id"] == session["id"]
    assert first["session_date"] == "2026-09-28"
    assert (first["opponent_level"], first["self_rating"], first["surface"]) == ("4.5", 7, "hard")
    assert (second["opponent_level"], second["surface"], second["self_rating"]) == (
        None,
        None,
        None,
    )

    detail = _detail(auth_client, session["id"])
    assert [m["id"] for m in detail["matches"]] == [first["id"], second["id"]]
    assert detail["match_count"] == 2
    listed = auth_client.get(SESSIONS_URL).json()["items"]
    assert [item["match_count"] for item in listed] == [2]


def test_positions_continue_after_a_deleted_match(auth_client: TestClient) -> None:
    session = api_create_session(auth_client)
    a = _add(auth_client, session["id"])
    b = _add(auth_client, session["id"])
    assert auth_client.delete(f"{MATCHES_URL}/{b['id']}").status_code == 204
    c = _add(auth_client, session["id"])
    assert (a["position"], c["position"]) == (0, 1)
    assert auth_client.delete(f"{MATCHES_URL}/{a['id']}").status_code == 204
    d = _add(auth_client, session["id"])
    assert d["position"] == 2
    assert [m["position"] for m in _detail(auth_client, session["id"])["matches"]] == [1, 2]


def test_a_session_holds_at_most_ten_matches(auth_client: TestClient, db_session: Session) -> None:
    session = api_create_session(auth_client)
    for _ in range(MAX_MATCHES_PER_SESSION):
        _add(auth_client, session["id"])
    res = auth_client.post(_matches_url(session["id"]), json=_match())
    assert res.status_code == 422
    assert res.json() == {
        "detail": {
            "code": "too_many_matches",
            "message": "A session can hold at most 10 matches.",
        }
    }
    assert len(db_session.scalars(select(Match)).all()) == MAX_MATCHES_PER_SESSION


def test_create_session_with_extras_stores_matches_in_list_order(
    auth_client: TestClient,
) -> None:
    tournament = _tournament(auth_client)
    payload = make_create_payload(session_date="2026-09-21")
    payload["extras"] = {
        "matches": [
            _match(score="6-1 6-1", tournament_id=tournament["id"]),
            _match(score="4-6 6-7(3)", result="lost", opponent_level="UTR 9"),
        ]
    }
    res = auth_client.post(SESSIONS_URL, json=payload)
    assert res.status_code == 201, res.text
    body = res.json()
    assert [(m["position"], m["score"]) for m in body["matches"]] == [
        (0, "6-1 6-1"),
        (1, "4-6 6-7(3)"),
    ]
    assert body["matches"][0]["tournament_id"] == tournament["id"]
    assert body["matches"][1]["tournament_id"] is None
    assert body["match_count"] == 2


def test_extras_reject_more_than_ten_matches_and_invalid_scores(
    auth_client: TestClient, db_session: Session
) -> None:
    from app.db.models import TrainingSession

    for extras in (
        {"matches": [_match()] * (MAX_MATCHES_PER_SESSION + 1)},
        {"matches": [_match(score="6:4")]},
        {"matches": [_match()], "unknown": True},
    ):
        payload = make_create_payload()
        payload["extras"] = extras
        assert auth_client.post(SESSIONS_URL, json=payload).status_code == 422
    assert db_session.scalars(select(TrainingSession)).all() == []


def test_extras_with_another_athletes_tournament_is_404_and_saves_nothing(
    auth_client: TestClient, other_client: TestClient, db_session: Session
) -> None:
    from app.db.models import TrainingSession

    theirs = _tournament(other_client)
    payload = make_create_payload()
    payload["extras"] = {"matches": [_match(tournament_id=theirs["id"])]}
    res = auth_client.post(SESSIONS_URL, json=payload)
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "not_found"
    assert db_session.scalars(select(TrainingSession)).all() == []
    payload["extras"] = {"matches": [_match(tournament_id=str(uuid.uuid4()))]}
    assert auth_client.post(SESSIONS_URL, json=payload).status_code == 404


def test_extras_null_or_absent_is_a_plain_session(auth_client: TestClient) -> None:
    payload = make_create_payload()
    payload["extras"] = None
    body = auth_client.post(SESSIONS_URL, json=payload).json()
    assert body["matches"] == [] and body["match_count"] == 0
    body = auth_client.post(SESSIONS_URL, json=make_create_payload()).json()
    assert body["matches"] == []


# --- patch -----------------------------------------------------------------------------------


def test_patch_applies_only_present_keys_and_null_clears(auth_client: TestClient) -> None:
    session = api_create_session(auth_client)
    match = _add(auth_client, session["id"], opponent_level="4.0", self_rating=6, surface="clay")
    res = auth_client.patch(
        f"{MATCHES_URL}/{match['id']}", json={"self_rating": 8, "opponent_level": None}
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["self_rating"], body["opponent_level"]) == (8, None)
    assert (body["score"], body["result"], body["surface"]) == ("6-4 6-3", "won", "clay")
    assert body["position"] == match["position"]

    body = auth_client.patch(
        f"{MATCHES_URL}/{match['id']}", json={"score": "6-4, 7-6 (2)", "surface": None}
    ).json()
    assert (body["score"], body["surface"]) == ("6-4 7-6(2)", None)
    assert _detail(auth_client, session["id"])["matches"][0]["score"] == "6-4 7-6(2)"


@pytest.mark.parametrize(
    "patch",
    [
        {},
        {"result": None},
        {"score": "6:4"},
        {"self_rating": 11},
        {"retired_by": "coach"},
        {"retired_by": "self"},  # merged match has no retirement
        {"x": 1},
    ],
)
def test_patch_validation(auth_client: TestClient, patch: dict[str, Any]) -> None:
    session = api_create_session(auth_client)
    match = _add(auth_client, session["id"])
    res = auth_client.patch(f"{MATCHES_URL}/{match['id']}", json=patch)
    assert res.status_code == 422, patch
    assert _detail(auth_client, session["id"])["matches"][0] == match


def test_patch_rechecks_the_merged_walkover_pairing(auth_client: TestClient) -> None:
    session = api_create_session(auth_client)
    match = _add(auth_client, session["id"])
    res = auth_client.patch(f"{MATCHES_URL}/{match['id']}", json={"result": "walkover"})
    assert res.status_code == 422
    assert res.json() == {
        "detail": {
            "code": "invalid_match",
            "message": "score 'w/o' and result 'walkover' go together",
        }
    }
    res = auth_client.patch(
        f"{MATCHES_URL}/{match['id']}", json={"result": "walkover", "score": "w/o"}
    )
    assert res.status_code == 200
    assert (res.json()["score"], res.json()["result"]) == ("w/o", "walkover")


def test_patch_links_and_unlinks_a_tournament(auth_client: TestClient) -> None:
    session = api_create_session(auth_client)
    match = _add(auth_client, session["id"])
    tournament = _tournament(auth_client)
    url = f"{MATCHES_URL}/{match['id']}"
    assert (
        auth_client.patch(url, json={"tournament_id": tournament["id"]}).json()["tournament_id"]
        == (tournament["id"])
    )
    assert auth_client.patch(url, json={"tournament_id": None}).json()["tournament_id"] is None


# --- authorisation ---------------------------------------------------------------------------


def test_every_match_endpoint_needs_auth_first(client: TestClient) -> None:
    some = str(uuid.uuid4())
    for method, url, body in (
        ("POST", _matches_url(some), _match()),
        ("PATCH", f"{MATCHES_URL}/{some}", {"self_rating": 5}),
        ("DELETE", f"{MATCHES_URL}/{some}", None),
        # 401 even when the body or the id is invalid: auth is checked first.
        ("POST", _matches_url("not-a-uuid"), {"score": "bad"}),
        ("PATCH", f"{MATCHES_URL}/not-a-uuid", {}),
    ):
        res = client.request(method, url, json=body)
        assert res.status_code == 401, (method, url)
        assert res.json()["detail"]["code"] == "not_authenticated"


def test_another_athletes_session_match_and_tournament_are_404(
    auth_client: TestClient, other_client: TestClient, db_session: Session
) -> None:
    mine = api_create_session(auth_client)
    my_match = _add(auth_client, mine["id"], opponent_level="4.5")
    theirs = api_create_session(other_client)
    their_tournament = _tournament(other_client)

    # Bo cannot add to, patch or delete Ana's rows.
    assert other_client.post(_matches_url(mine["id"]), json=_match()).status_code == 404
    res = other_client.patch(f"{MATCHES_URL}/{my_match['id']}", json={"self_rating": 1})
    assert res.status_code == 404 and res.json()["detail"]["code"] == "not_found"
    assert other_client.delete(f"{MATCHES_URL}/{my_match['id']}").status_code == 404
    # Ana cannot link her match to Bo's tournament, nor add one to Bo's session.
    res = auth_client.patch(
        f"{MATCHES_URL}/{my_match['id']}", json={"tournament_id": their_tournament["id"]}
    )
    assert res.status_code == 404
    res = auth_client.post(
        _matches_url(mine["id"]), json=_match(tournament_id=their_tournament["id"])
    )
    assert res.status_code == 404
    assert auth_client.post(_matches_url(theirs["id"]), json=_match()).status_code == 404
    # Unknown ids are the same 404.
    assert auth_client.post(_matches_url(str(uuid.uuid4())), json=_match()).status_code == 404
    assert auth_client.delete(f"{MATCHES_URL}/{uuid.uuid4()}").status_code == 404

    # Nothing changed.
    assert _detail(auth_client, mine["id"])["matches"] == [my_match]
    assert len(db_session.scalars(select(Match)).all()) == 1
    assert other_client.get(f"{SESSIONS_URL}/{mine['id']}").status_code == 404


# --- deletion --------------------------------------------------------------------------------


def test_delete_match_and_session_cascade(auth_client: TestClient, db_session: Session) -> None:
    session = api_create_session(auth_client)
    a = _add(auth_client, session["id"])
    _add(auth_client, session["id"])
    assert auth_client.delete(f"{MATCHES_URL}/{a['id']}").status_code == 204
    assert auth_client.delete(f"{MATCHES_URL}/{a['id']}").status_code == 404
    assert len(_detail(auth_client, session["id"])["matches"]) == 1

    assert auth_client.delete(f"{SESSIONS_URL}/{session['id']}").status_code == 204
    db_session.expire_all()
    assert db_session.scalars(select(Match)).all() == []


def test_matches_do_not_change_the_session_load_estimate(auth_client: TestClient) -> None:
    session = api_create_session(auth_client, duration_min=60, session_rpe=6)
    before = auth_client.get(f"/api/v1/load/sessions/{session['id']}").json()
    _add(auth_client, session["id"])
    after = auth_client.get(f"/api/v1/load/sessions/{session['id']}").json()
    assert after["estimate"]["session_rpe_load"] == before["estimate"]["session_rpe_load"] == 360
    assert after["estimate"]["regional"] == before["estimate"]["regional"]


# --- logs and contract -----------------------------------------------------------------------


def test_logs_carry_ids_never_match_details(
    auth_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    session = api_create_session(auth_client)
    with caplog.at_level(logging.DEBUG):
        match = _add(auth_client, session["id"], opponent_level="SENTINEL-LEVEL", score="6-0 6-0")
        auth_client.patch(f"{MATCHES_URL}/{match['id']}", json={"opponent_level": "OTHER-SENTINEL"})
        auth_client.delete(f"{MATCHES_URL}/{match['id']}")
    assert any("match created" in r.getMessage() for r in caplog.records)
    assert any("match patched" in r.getMessage() for r in caplog.records)
    assert any("match deleted" in r.getMessage() for r in caplog.records)
    assert "SENTINEL" not in caplog.text
    assert "6-0 6-0" not in caplog.text


def test_openapi_documents_the_match_endpoints(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    create = spec["paths"]["/api/v1/sessions/{session_id}/matches"]["post"]
    assert set(create["responses"]) == {"201", "401", "404", "422"}
    patch = spec["paths"]["/api/v1/matches/{match_id}"]["patch"]
    assert set(patch["responses"]) == {"200", "401", "404", "422"}
    delete = spec["paths"]["/api/v1/matches/{match_id}"]["delete"]
    assert set(delete["responses"]) == {"204", "401", "404", "422"}  # 422: malformed id
    schemas = spec["components"]["schemas"]
    assert set(schemas["MatchOut"]["properties"]) == MATCH_KEYS
    assert set(schemas["SessionExtras"]["properties"]) == {
        "matches", "temperature_band", "humidity_band", "indoor",
    }  # fmt: skip
    assert "extras" in schemas["SessionCreateRequest"]["properties"]
    assert "extras" in schemas["ParseResponse"]["properties"]
    assert {"matches", "temperature_band", "humidity_band", "indoor"} <= set(
        schemas["SessionDetail"]["properties"]
    )
