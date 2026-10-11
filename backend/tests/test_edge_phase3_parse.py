"""Phase 3 edge cases for `POST /sessions/parse` (T6a): vocabulary, repeat replay and history.

AC3.1 (confirmed vocabulary resolves without an LLM call: every test counts the fake client's
calls), AC3.2 (history retrieval feeds "same as last week + 5 kg"), plus the `path` field on
every response. The parse clock is frozen at 2026-10-10 12:00 UTC; no test reads the wall
clock, the network or a real model.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_settings_dep
from app.core.config import get_settings
from app.db.models import ParseRun
from app.knowledge.loader import get_knowledge_base
from app.knowledge.models import KnowledgeBase
from tests.conftest import (
    PARSE_URL,
    VOCABULARY_URL,
    FakeLLMProvider,
    api_create_session,
    api_parse,
    api_upsert_vocabulary,
    freeze_phase3_clock,
    make_activity,
    make_session,
)

NOW = datetime(2026, 10, 10, 12, 0, tzinfo=UTC)
TODAY = date(2026, 10, 10)
FOOTWORK = "tennis_footwork_drill"
RALLY = "tennis_groundstroke_rally"
SIDE = "tennis_side_to_side_drill"
SQUAT: dict[str, Any] = {
    "name_raw": "back squat",
    "canonical_id": "back_squat",
    "kind": "strength",
    "duration_min": None,
    "intensity": None,
    "sets": 5,
    "reps": 5,
    "load_kg": 120,
    "confidence": 0.9,
}
HISTORY_HEADER = "facts from the athlete's history"


@pytest.fixture(autouse=True)
def frozen(monkeypatch: pytest.MonkeyPatch) -> None:
    freeze_phase3_clock(monkeypatch, NOW)


def _days_ago(n: int) -> str:
    return (TODAY - timedelta(days=n)).isoformat()


def _save(
    client: TestClient, days_ago: int, activities: list[dict[str, Any]], **session: Any
) -> str:
    body = api_create_session(
        client, activities=activities, session_date=_days_ago(days_ago), **session
    )
    return str(body["id"])


def _remember(client: TestClient, phrase: str, canonical_id: str) -> dict[str, Any]:
    res = api_upsert_vocabulary(client, phrase, canonical_id)
    assert res.status_code in (200, 201), res.text
    body: dict[str, Any] = res.json()
    return body


def _item(name_raw: str, canonical_id: str | None, **kw: Any) -> dict[str, Any]:
    return make_activity(name_raw=name_raw, canonical_id=canonical_id, confidence=0.4, **kw)


def _system(fake_llm: FakeLLMProvider, call: int = 0) -> str:
    return str(fake_llm.client.calls[call]["system"])


def _without_activity(kb: KnowledgeBase, activity_id: str) -> KnowledgeBase:
    """The knowledge base as if a later version had dropped `activity_id`."""
    return kb.model_copy(
        update={
            "activities": {k: v for k, v in kb.activities.items() if k != activity_id},
            "alias_index": {k: v for k, v in kb.alias_index.items() if v != activity_id},
        }
    )


# --- AC3.1: vocabulary normalisation through the API --------------------------------------------


@pytest.mark.parametrize(
    "text",
    ["red ball footwork", "Red-Ball Footwork!", "  RED   ball_footwork  ", "red.ball.footwork"],
)
def test_saved_phrase_matches_any_spelling_with_zero_calls(
    auth_client: TestClient, fake_llm: FakeLLMProvider, text: str
) -> None:
    saved = _remember(auth_client, "Red-Ball Footwork!", FOOTWORK)
    assert saved["phrase_normalized"] == "red ball footwork"
    res = api_parse(auth_client, fake_llm, text, [])  # any model call would raise
    assert res.status_code == 200, res.text
    body = res.json()
    assert fake_llm.client.calls == []
    assert (body["path"], body["status"], body["attempts"]) == ("vocabulary", "success", 0)
    [item] = body["draft"]["activities"]
    assert item["canonical_id"] == FOOTWORK
    assert item["assumptions"] == ["Matched your saved phrase 'red ball footwork'"]


def test_saved_phrase_that_is_also_a_kb_alias_maps_to_the_saved_id(
    auth_client: TestClient, fake_llm: FakeLLMProvider, kb: KnowledgeBase
) -> None:
    """ "rallying" is a KB alias of the rally drill; the athlete's mapping wins on both paths."""
    assert kb.resolve("rallying") is not None and kb.resolve("rallying").id == RALLY  # type: ignore[union-attr]
    _remember(auth_client, "Rallying", SIDE)
    body = api_parse(auth_client, fake_llm, "rallying", []).json()
    assert fake_llm.client.calls == [] and body["path"] == "vocabulary"
    assert body["draft"]["activities"][0]["canonical_id"] == SIDE

    model_says = make_session([_item("rallying", RALLY, duration_min=45)])
    body = api_parse(auth_client, fake_llm, "45 min rallying on clay", [model_says]).json()
    assert len(fake_llm.client.calls) == 1 and body["path"] == "llm"
    item = body["draft"]["activities"][0]
    assert item["canonical_id"] == SIDE and item["confidence"] >= 0.9
    assert "Mapped by your saved phrase 'rallying'" in item["assumptions"]
    assert item["duration_min"] == 45  # quantities untouched


def test_deleted_phrase_takes_the_llm_path_next_time(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    entry = _remember(auth_client, "red ball footwork", FOOTWORK)
    assert api_parse(auth_client, fake_llm, "red ball footwork", []).json()["path"] == "vocabulary"
    assert auth_client.delete(f"{VOCABULARY_URL}/{entry['id']}").status_code == 204
    model_says = make_session([_item("red ball footwork", None, duration_min=20)])
    body = api_parse(auth_client, fake_llm, "red ball footwork", [model_says]).json()
    assert len(fake_llm.client.calls) == 1
    assert body["path"] == "llm" and body["attempts"] == 1
    assert "red ball footwork" not in _system(fake_llm)
    item = body["draft"]["activities"][0]
    assert item["canonical_id"] is None  # nothing enforced any more
    assert not any("saved phrase" in a for a in item["assumptions"])


def test_phrase_whose_activity_left_the_kb_is_ignored_on_parse(
    fastapi_app: FastAPI, auth_client: TestClient, fake_llm: FakeLLMProvider, kb: KnowledgeBase
) -> None:
    _remember(auth_client, "red ball footwork", FOOTWORK)
    smaller = _without_activity(kb, FOOTWORK)
    fastapi_app.dependency_overrides[get_knowledge_base] = lambda: smaller

    model_says = make_session([_item("red ball footwork", None, duration_min=20)])
    body = api_parse(auth_client, fake_llm, "red ball footwork", [model_says]).json()
    assert len(fake_llm.client.calls) == 1 and body["path"] == "llm"
    assert "red ball footwork" not in _system(fake_llm)
    assert FOOTWORK not in _system(fake_llm)
    assert body["draft"]["activities"][0]["canonical_id"] is None

    # Longer text: nothing is enforced to the vanished id either.
    model_says = make_session([_item("red ball footwork", None, duration_min=30)])
    body = api_parse(auth_client, fake_llm, "30 min red ball footwork", [model_says]).json()
    assert body["draft"]["activities"][0]["canonical_id"] is None

    # The entry stays listed (so the athlete can delete it), named by its id.
    [listed] = auth_client.get(VOCABULARY_URL).json()["items"]
    assert (listed["canonical_id"], listed["activity_name"]) == (FOOTWORK, FOOTWORK)


def test_overlapping_phrases_longest_wins_through_the_api(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    _remember(auth_client, "red ball", RALLY)
    _remember(auth_client, "red ball footwork", FOOTWORK)

    for text, expected in (("red ball", RALLY), ("Red ball footwork", FOOTWORK)):
        body = api_parse(auth_client, fake_llm, text, []).json()
        assert fake_llm.client.calls == [] and body["path"] == "vocabulary", text
        assert body["draft"]["activities"][0]["canonical_id"] == expected, text

    model_says = make_session(
        [
            _item("red ball footwork", None, duration_min=20),
            _item("red ball", None, duration_min=30),
            _item("red ball footwork ladder", RALLY, duration_min=10),
        ]
    )
    text = "20 min red ball footwork, 30 min red ball, 10 min red ball footwork ladder"
    body = api_parse(auth_client, fake_llm, text, [model_says]).json()
    assert len(fake_llm.client.calls) == 1 and body["path"] == "llm"
    ids = [a["canonical_id"] for a in body["draft"]["activities"]]
    assert ids == [FOOTWORK, RALLY, FOOTWORK]
    assert (
        "Mapped by your saved phrase 'red ball footwork'"
        in (body["draft"]["activities"][2]["assumptions"])
    )


def test_one_athletes_vocabulary_never_affects_another(
    auth_client: TestClient, other_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    _remember(auth_client, "red ball footwork", FOOTWORK)
    _remember(auth_client, "spanish drill", SIDE)

    model_says = make_session([_item("red ball footwork", RALLY, duration_min=20)])
    body = api_parse(other_client, fake_llm, "red ball footwork", [model_says]).json()
    assert len(fake_llm.client.calls) == 1 and body["path"] == "llm"
    system = _system(fake_llm)
    assert "red ball footwork" not in system and "spanish drill" not in system
    assert "- athlete-confirmed vocabulary (phrase" not in system  # no list section
    item = body["draft"]["activities"][0]
    assert item["canonical_id"] == RALLY  # the model's choice, not Ana's mapping
    assert not any("saved phrase" in a for a in item["assumptions"])
    assert other_client.get(VOCABULARY_URL).json()["items"] == []


# --- repeat replay ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "sport", "duration"),
    [
        ("same tennis as last time", "tennis", 50),
        ("same tennis session as last time", "tennis", 50),
        ("same gym session as last time", "strength", None),
        ("repeat my last strength session", "strength", None),
        ("same as last time", "strength", None),  # no sport word: the newest session
    ],
)
def test_repeat_with_a_sport_word_filters_by_sport(
    auth_client: TestClient,
    fake_llm: FakeLLMProvider,
    text: str,
    sport: str,
    duration: int | None,
) -> None:
    _save(auth_client, 4, [make_activity(duration_min=50)], sport="tennis")
    _save(auth_client, 1, [make_activity(**SQUAT)], sport="strength")
    body = api_parse(auth_client, fake_llm, text, []).json()
    assert fake_llm.client.calls == [], text
    assert body["path"] == "repeat", text
    assert body["draft"]["sport"] == sport
    assert body["draft"]["activities"][0]["duration_min"] == duration


def test_repeat_with_a_sport_never_logged_takes_the_llm_path(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    _save(auth_client, 1, [make_activity()], sport="tennis")
    body = api_parse(auth_client, fake_llm, "same running as last time", [make_session()]).json()
    assert body["path"] == "llm" and len(fake_llm.client.calls) == 1


@pytest.mark.parametrize("text", ["same as usual", "the usual", "my usual session", "usual"])
def test_same_as_usual_replays_the_primary_sport(
    auth_client: TestClient, fake_llm: FakeLLMProvider, text: str
) -> None:
    """Ana's primary sport is tennis; her newest session is strength."""
    _save(auth_client, 6, [make_activity(duration_min=35)], sport="tennis")
    _save(auth_client, 1, [make_activity(**SQUAT)], sport="strength")
    body = api_parse(auth_client, fake_llm, text, []).json()
    assert fake_llm.client.calls == [] and body["path"] == "repeat", text
    assert body["draft"]["sport"] == "tennis"
    assert body["draft"]["activities"][0]["duration_min"] == 35
    assert body["draft"]["activities"][0]["assumptions"] == [
        f"Copied from your session on {_days_ago(6)}"
    ]


def test_same_as_usual_for_a_running_athlete_replays_running(
    fastapi_app: FastAPI, fake_llm: FakeLLMProvider
) -> None:
    from tests.conftest import make_client, signup

    with make_client(fastapi_app) as runner:
        res = signup(runner, email="run@example.com", primary_sport="running")
        assert res.status_code == 201, res.text
        run = make_activity(
            name_raw="easy run", canonical_id="easy_run", kind="conditioning", duration_min=40
        )
        _save(runner, 3, [run], sport="running")
        _save(runner, 1, [make_activity()], sport="tennis")
        body = api_parse(runner, fake_llm, "same as usual", []).json()
    assert body["path"] == "repeat" and body["draft"]["sport"] == "running"
    assert body["draft"]["activities"][0]["canonical_id"] == "easy_run"


def test_replay_never_copies_notes_or_any_rpe(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    _save(
        auth_client,
        2,
        [make_activity(rpe=9, duration_min=30), make_activity(**{**SQUAT, "rpe": 8})],
        duration_min=60,
        session_rpe=8,
        notes="SENTINEL-NOTE felt heavy",
        surface="clay",
    )
    body = api_parse(auth_client, fake_llm, "same as last time", []).json()
    assert body["path"] == "repeat" and fake_llm.client.calls == []
    draft = body["draft"]
    assert draft["notes"] is None and draft["session_rpe"] is None
    assert [a["rpe"] for a in draft["activities"]] == [None, None]
    assert "SENTINEL-NOTE" not in str(body)
    # what is copied
    assert (draft["duration_min"], draft["surface"]) == (60, "clay")
    assert [a["duration_min"] for a in draft["activities"]] == [30, None]
    assert (draft["activities"][1]["sets"], draft["activities"][1]["load_kg"]) == (5, 120)


def test_repeat_and_vocabulary_work_while_anthropic_has_no_key_and_only_llm_text_is_503(
    fastapi_app: FastAPI, auth_client: TestClient, db_session: Session
) -> None:
    """Phase 4 lazy AI client (formerly the Phase 3 known limitation): with
    `LLM_PROVIDER=anthropic` and no key, a repeat or confirmed-phrase text needs no model and
    returns 200 with a run row; only text that reaches the model is `503 parser_unavailable`,
    with no row written for it."""
    _save(auth_client, 1, [make_activity()])
    _remember(auth_client, "red ball footwork", FOOTWORK)
    settings = get_settings().model_copy(
        update={"llm_provider": "anthropic", "anthropic_api_key": None}
    )
    fastapi_app.dependency_overrides[get_settings_dep] = lambda: settings
    for text, path in (("same as last time", "repeat"), ("red ball footwork", "vocabulary")):
        res = auth_client.post(PARSE_URL, json={"text": text})
        assert res.status_code == 200, text
        body = res.json()
        assert (body["path"], body["status"], body["attempts"]) == (path, "success", 0)
    db_session.expire_all()
    runs = db_session.scalars(select(ParseRun)).all()
    assert sorted(run.model for run in runs) == ["none:repeat", "none:vocabulary"]

    res = auth_client.post(PARSE_URL, json={"text": "45 min rallying then serves"})
    assert res.status_code == 503
    assert res.json()["detail"]["code"] == "parser_unavailable"
    db_session.expire_all()
    assert len(db_session.scalars(select(ParseRun)).all()) == 2  # no row for the 503


# --- AC3.2: history retrieval -------------------------------------------------------------------


def _squat(load: int, **kw: Any) -> dict[str, Any]:
    return make_activity(**{**SQUAT, "load_kg": load, **kw})


def test_history_only_includes_sessions_within_60_days(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    _save(auth_client, 61, [_squat(90)], sport="strength")
    _save(auth_client, 60, [_squat(110)], sport="strength")
    text = "same squats as last week but 5 kg heavier"
    api_parse(auth_client, fake_llm, text, [make_session()])
    system = _system(fake_llm)
    assert f"- {_days_ago(60)}: 'back squat' [back_squat]: 5x5, at 110 kg" in system
    assert _days_ago(61) not in system and "at 90 kg" not in system


def test_history_with_only_old_sessions_sends_no_history_block(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    _save(auth_client, 61, [_squat(90)], sport="strength")
    api_parse(auth_client, fake_llm, "same squats as last week", [make_session()])
    assert HISTORY_HEADER not in _system(fake_llm)


def test_history_lists_the_newest_matching_activity_first(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    _save(auth_client, 20, [_squat(100)], sport="strength")
    _save(auth_client, 5, [_squat(120)], sport="strength")
    _save(auth_client, 12, [_squat(110)], sport="strength")
    model_says = make_session(
        [_squat(125, name_raw="same squats as last week but 5 kg heavier")], sport="strength"
    )
    body = api_parse(
        auth_client, fake_llm, "same squats as last week but 5 kg heavier", [model_says]
    ).json()
    system = _system(fake_llm)
    lines = [
        f"- {_days_ago(5)}: 'back squat' [back_squat]: 5x5, at 120 kg",
        f"- {_days_ago(12)}: 'back squat' [back_squat]: 5x5, at 110 kg",
        f"- {_days_ago(20)}: 'back squat' [back_squat]: 5x5, at 100 kg",
    ]
    positions = [system.index(line) for line in lines]
    assert positions == sorted(positions)
    assert body["draft"]["activities"][0]["load_kg"] == 125


def test_history_on_the_same_day_prefers_the_later_created_session(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    _save(auth_client, 3, [_squat(100)], sport="strength")
    _save(auth_client, 3, [_squat(105)], sport="strength")
    api_parse(auth_client, fake_llm, "same squats as last time", [make_session()])
    system = _system(fake_llm)
    assert system.index("at 105 kg") < system.index("at 100 kg")


def test_history_never_contains_another_athletes_sessions(
    auth_client: TestClient, other_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    _save(other_client, 1, [_squat(140, name_raw="squat BO-SENTINEL")], sport="strength")
    _save(auth_client, 9, [_squat(100)], sport="strength")
    api_parse(auth_client, fake_llm, "same squats as last week", [make_session()])
    system = _system(fake_llm)
    assert "at 100 kg" in system
    assert "BO-SENTINEL" not in system and "at 140 kg" not in system


@pytest.mark.parametrize(
    "text",
    ["squats 5x5 at 125 kg", "back squat 5 kg heavier", "squats, one more set", "45 min squats"],
)
def test_text_without_a_reference_phrase_sends_no_history(
    auth_client: TestClient, fake_llm: FakeLLMProvider, text: str
) -> None:
    _save(auth_client, 2, [_squat(120)], sport="strength")
    api_parse(auth_client, fake_llm, text, [make_session()])
    system = _system(fake_llm)
    assert HISTORY_HEADER not in system and "at 120 kg" not in system, text


def test_history_finds_a_session_through_a_confirmed_phrase(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    _remember(auth_client, "big lift", "back_squat")
    _save(auth_client, 4, [_squat(130, name_raw="heavy squats")], sport="strength")
    api_parse(
        auth_client, fake_llm, "same big lift as last week but 5 kg heavier", [make_session()]
    )
    assert "'heavy squats' [back_squat]: 5x5, at 130 kg" in _system(fake_llm)


# --- ParseResponse.path on every response ------------------------------------------------------


def test_every_parse_response_carries_path(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    invalid: dict[str, Any] = {"sport": "tennis", "activities": [], "overall_confidence": 0.5}
    _remember(auth_client, "red ball footwork", FOOTWORK)
    llm_ok = api_parse(auth_client, fake_llm, "45 min hitting", [make_session()]).json()
    llm_failed = api_parse(auth_client, fake_llm, "45 min hitting", [invalid, invalid]).json()
    vocab = api_parse(auth_client, fake_llm, "red ball footwork", []).json()
    _save(auth_client, 1, [make_activity()])
    repeat = api_parse(auth_client, fake_llm, "same as last time", []).json()
    observed = [
        (b["status"], b["path"], b["attempts"]) for b in (llm_ok, llm_failed, vocab, repeat)
    ]
    assert observed == [
        ("success", "llm", 1),
        ("failure", "llm", 2),
        ("success", "vocabulary", 0),
        ("success", "repeat", 0),
    ]


def test_replay_nulls_an_id_the_current_kb_no_longer_has(
    fastapi_app: FastAPI, auth_client: TestClient, fake_llm: FakeLLMProvider, kb: KnowledgeBase
) -> None:
    footwork = make_activity(name_raw="ladder", canonical_id=FOOTWORK, duration_min=15)
    _save(auth_client, 2, [footwork, make_activity(duration_min=30)])
    smaller = _without_activity(kb, FOOTWORK)
    fastapi_app.dependency_overrides[get_knowledge_base] = lambda: smaller
    body = api_parse(auth_client, fake_llm, "same as last time", []).json()
    assert body["path"] == "repeat" and fake_llm.client.calls == []
    first, second = body["draft"]["activities"]
    assert (first["name_raw"], first["canonical_id"], first["duration_min"]) == ("ladder", None, 15)
    assert second["canonical_id"] == SIDE


def test_a_repeat_phrase_cannot_be_saved_and_still_replays(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    """docs/API.md: repeat is tried before vocabulary, so a repeat phrase such as "the usual"
    is reserved: saving it is a 422 `reserved_phrase` and nothing is stored; once a session
    exists, "the usual" replays it."""
    res = api_upsert_vocabulary(auth_client, "the usual", FOOTWORK)
    assert res.status_code == 422, res.text
    assert res.json()["detail"]["code"] == "reserved_phrase"
    assert auth_client.get(VOCABULARY_URL).json()["items"] == []
    _save(auth_client, 1, [make_activity(duration_min=25)])
    body = api_parse(auth_client, fake_llm, "the usual", []).json()
    assert body["path"] == "repeat" and fake_llm.client.calls == []
    assert body["draft"]["activities"][0]["canonical_id"] == SIDE
