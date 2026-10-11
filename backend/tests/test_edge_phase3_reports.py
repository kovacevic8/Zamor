"""Phase 3 weekly-report edge cases (T6a, AC3.5): citations, invalid drafts, caching and the
regeneration quota. Fake and stub narrators only; the services read a frozen clock.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_settings_dep
from app.api.routes.reports import get_narrative_client
from app.core.config import get_settings
from app.db.models import WeeklyReport
from app.parser.client import LLMClientError
from app.parser.narrative import NARRATIVE_PROMPT_VERSION
from app.safety.language import SAFE_FALLBACK, find_violations
from tests.conftest import (
    FakeLLMProvider,
    api_create_session,
    api_regenerate_report,
    api_weekly,
    api_weekly_report,
    freeze_phase3_clock,
    make_activity,
)

NOW = datetime(2026, 10, 10, 12, 0, tzinfo=UTC)
START = date(2026, 9, 28)  # Monday; the week before is 09-21, the week after 10-05


@pytest.fixture(autouse=True)
def frozen(monkeypatch: pytest.MonkeyPatch) -> None:
    freeze_phase3_clock(monkeypatch, NOW)


def _save(client: TestClient, day: date, **session: Any) -> str:
    body = api_create_session(
        client,
        activities=[make_activity()],
        session_date=day.isoformat(),
        duration_min=session.pop("duration_min", 60),
        session_rpe=session.pop("session_rpe", 6),
        **session,
    )
    return str(body["id"])


def _week(client: TestClient) -> list[str]:
    return [_save(client, START), _save(client, START + timedelta(days=3))]


def _para(text: str, *ids: Any) -> dict[str, Any]:
    return {"text": text, "session_ids": [str(i) for i in ids]}


def _draft(*paragraphs: dict[str, Any]) -> dict[str, Any]:
    return {"paragraphs": list(paragraphs)}


def _rows(db: Session) -> list[WeeklyReport]:
    db.expire_all()
    return list(db.scalars(select(WeeklyReport)).all())


def _assert_fallback(body: dict[str, Any], ids: list[str]) -> None:
    assert body["status"] == "fallback"
    assert body["paragraphs"] == [{"text": SAFE_FALLBACK, "session_ids": ids}]


def _no_narrator(app: FastAPI) -> None:
    """`LLM_PROVIDER=anthropic` without a key: the report narrator resolves to None."""
    app.dependency_overrides.pop(get_narrative_client, None)
    settings = get_settings().model_copy(
        update={"llm_provider": "anthropic", "anthropic_api_key": None}
    )
    app.dependency_overrides[get_settings_dep] = lambda: settings


# --- citations ---------------------------------------------------------------------------------


def test_stub_narrator_every_paragraph_cites_only_sessions_of_that_week(
    auth_client: TestClient,
) -> None:
    """12 sessions make the stub split into paragraphs of <= 10 ids; neighbours never leak."""
    week_ids = [_save(auth_client, START + timedelta(days=i % 7)) for i in range(12)]
    _save(auth_client, START - timedelta(days=1))
    _save(auth_client, START + timedelta(days=7))
    weekly = api_weekly(auth_client, START).json()
    assert {s["session_id"] for s in weekly["sessions"]} == set(week_ids)

    body = api_weekly_report(auth_client, START).json()
    assert body["status"] == "ok" and len(body["paragraphs"]) >= 2
    cited: set[str] = set()
    for paragraph in body["paragraphs"]:
        assert 1 <= len(paragraph["session_ids"]) <= 10
        assert set(paragraph["session_ids"]) <= set(week_ids)
        assert find_violations(paragraph["text"]) == []
        cited |= set(paragraph["session_ids"])
    assert cited == set(week_ids)


def test_citing_a_session_from_another_week_of_the_same_athlete_falls_back(
    auth_client: TestClient, fake_narrator: FakeLLMProvider, db_session: Session
) -> None:
    ids = _week(auth_client)
    previous = _save(auth_client, START - timedelta(days=3))
    bad = _draft(_para("You logged two sessions.", ids[0], previous))
    fake_narrator.set([bad, bad])
    body = api_weekly_report(auth_client, START).json()
    _assert_fallback(body, ids)
    calls = fake_narrator.client.calls
    assert [c["use_fallback"] for c in calls] == [False, True]
    assert previous in calls[1]["user"]  # the retry quotes the rejected output as data
    assert body["errors"] == ["paragraphs.0.session_ids.1: citation"] * 2
    assert previous not in str(body)
    [row] = _rows(db_session)
    assert row.status == "fallback"


def test_citing_another_week_once_then_correcting_is_ok(
    auth_client: TestClient, fake_narrator: FakeLLMProvider
) -> None:
    ids = _week(auth_client)
    following = _save(auth_client, START + timedelta(days=8))
    fake_narrator.set(
        [_draft(_para("Two sessions.", following)), _draft(_para("Two sessions.", *ids))]
    )
    body = api_weekly_report(auth_client, START).json()
    assert body["status"] == "ok"
    assert body["paragraphs"] == [{"text": "Two sessions.", "session_ids": ids}]
    assert body["errors"] == ["paragraphs.0.session_ids.0: citation"]


def test_five_paragraphs_twice_falls_back(
    auth_client: TestClient, fake_narrator: FakeLLMProvider
) -> None:
    ids = _week(auth_client)
    five = _draft(*(_para(f"Paragraph {i}.", ids[0]) for i in range(5)))
    fake_narrator.set([five, five])
    body = api_weekly_report(auth_client, START).json()
    _assert_fallback(body, ids)
    assert len(fake_narrator.client.calls) == 2
    assert body["errors"] == ["paragraphs: validation"] * 2


def test_five_paragraphs_then_four_is_ok_with_the_first_error_listed(
    auth_client: TestClient, fake_narrator: FakeLLMProvider
) -> None:
    ids = _week(auth_client)
    five = _draft(*(_para(f"Paragraph {i}.", ids[0]) for i in range(5)))
    four = _draft(*(_para(f"Paragraph {i}.", ids[i % 2]) for i in range(4)))
    fake_narrator.set([five, four])
    body = api_weekly_report(auth_client, START).json()
    assert body["status"] == "ok" and len(body["paragraphs"]) == 4
    assert body["errors"] == ["paragraphs: validation"]


@pytest.mark.parametrize(
    "paragraph",
    [
        {"text": "", "session_ids": None},  # empty text
        {"text": "Two sessions.", "session_ids": []},  # no citation
        {"text": "x" * 401, "session_ids": None},  # over 400 characters
        {"text": "Two sessions.", "session_ids": ["not-a-uuid"]},
    ],
)
def test_invalid_paragraph_twice_falls_back(
    auth_client: TestClient, fake_narrator: FakeLLMProvider, paragraph: dict[str, Any]
) -> None:
    ids = _week(auth_client)
    cited = paragraph["session_ids"]
    item = {"text": paragraph["text"], "session_ids": ids if cited is None else cited}
    fake_narrator.set([_draft(item), _draft(item)])
    body = api_weekly_report(auth_client, START).json()
    _assert_fallback(body, ids)
    assert len(fake_narrator.client.calls) == 2
    assert all(e.endswith(": validation") for e in body["errors"]) and body["errors"]


def test_unsafe_paragraph_among_safe_ones_falls_back_without_retry(
    auth_client: TestClient, fake_narrator: FakeLLMProvider
) -> None:
    ids = _week(auth_client)
    fake_narrator.set(
        [_draft(_para("Two sessions.", ids[0]), _para("You likely have a tear.", ids[1]))]
    )
    body = api_weekly_report(auth_client, START).json()
    _assert_fallback(body, ids)
    assert len(fake_narrator.client.calls) == 1
    assert body["errors"] == ["paragraphs.1.text: safety:diagnosis"]
    assert "tear" not in str(body["paragraphs"])


def test_unicode_and_emoji_text_passes_and_round_trips_through_the_cache(
    auth_client: TestClient, fake_narrator: FakeLLMProvider, db_session: Session
) -> None:
    ids = _week(auth_client)
    text = "Zwei Einheiten diese Woche 🎾 — Müdigkeit wie üblich, 東京 💪"
    fake_narrator.set([_draft(_para(text, *ids))])
    first = api_weekly_report(auth_client, START).json()
    assert first["status"] == "ok" and first["paragraphs"][0]["text"] == text
    second = api_weekly_report(auth_client, START).json()
    assert second == first and len(fake_narrator.client.calls) == 1
    [row] = _rows(db_session)
    assert row.content["paragraphs"][0]["text"] == text


# --- caching ---------------------------------------------------------------------------------


def test_cached_row_from_an_older_prompt_version_regenerates_once(
    auth_client: TestClient, fake_narrator: FakeLLMProvider, db_session: Session
) -> None:
    ids = _week(auth_client)
    fake_narrator.set([_draft(_para("Old prompt.", *ids)), _draft(_para("New prompt.", *ids))])
    assert api_weekly_report(auth_client, START).json()["paragraphs"][0]["text"] == "Old prompt."
    [row] = _rows(db_session)
    row.prompt_version = "0.9.0"
    content = dict(row.content)
    content["prompt_version"] = "0.9.0"
    row.content = content
    db_session.commit()

    body = api_weekly_report(auth_client, START).json()
    assert body["paragraphs"][0]["text"] == "New prompt."
    assert body["prompt_version"] == NARRATIVE_PROMPT_VERSION
    assert len(fake_narrator.client.calls) == 2
    [row] = _rows(db_session)
    assert row.prompt_version == NARRATIVE_PROMPT_VERSION
    # and the refreshed row is served from the cache again
    assert api_weekly_report(auth_client, START).json() == body
    assert len(fake_narrator.client.calls) == 2


def test_unreadable_cached_row_is_rewritten(
    auth_client: TestClient, fake_narrator: FakeLLMProvider, db_session: Session
) -> None:
    ids = _week(auth_client)
    fake_narrator.set([_draft(_para("One.", *ids)), _draft(_para("Two.", *ids))])
    api_weekly_report(auth_client, START)
    [row] = _rows(db_session)
    row.content = {"garbage": True}
    db_session.commit()
    assert api_weekly_report(auth_client, START).json()["paragraphs"][0]["text"] == "Two."
    assert len(_rows(db_session)) == 1


def test_unavailable_never_stores_a_row(
    fastapi_app: FastAPI, auth_client: TestClient, db_session: Session
) -> None:
    # empty week, stub narrator configured
    assert api_weekly_report(auth_client, START).json()["status"] == "unavailable"
    assert api_regenerate_report(auth_client, START).json()["status"] == "unavailable"
    assert _rows(db_session) == []
    # sessions but no narrator
    _week(auth_client)
    _no_narrator(fastapi_app)
    for res in (api_weekly_report(auth_client, START), api_regenerate_report(auth_client, START)):
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "unavailable" and body["paragraphs"] == []
        assert body["model"] is None and body["generated_at"] is None
    assert _rows(db_session) == []


class _FailingNarrator:
    model = "failing"

    def model_for(self, use_fallback: bool) -> str:
        return self.model

    def complete_structured(self, **_: Any) -> dict[str, Any]:
        raise LLMClientError("provider request failed (APITimeoutError)")


def test_provider_failure_leaves_an_existing_row_untouched(
    fastapi_app: FastAPI,
    auth_client: TestClient,
    fake_narrator: FakeLLMProvider,
    db_session: Session,
) -> None:
    ids = _week(auth_client)
    fake_narrator.set([_draft(_para("Stored.", *ids))])
    api_weekly_report(auth_client, START)
    [before] = _rows(db_session)
    snapshot = (before.inputs_hash, before.content, before.status, before.updated_at)

    fastapi_app.dependency_overrides[get_narrative_client] = _FailingNarrator
    assert api_regenerate_report(auth_client, START).json()["status"] == "unavailable"
    _save(auth_client, START + timedelta(days=1))  # inputs change -> GET tries the model
    assert api_weekly_report(auth_client, START).json()["status"] == "unavailable"
    [after] = _rows(db_session)
    assert (after.inputs_hash, after.content, after.status, after.updated_at) == snapshot


# --- regeneration quota ----------------------------------------------------------------------


def test_regeneration_quota_counts_only_calls_that_reach_the_model(
    fastapi_app: FastAPI, auth_client: TestClient
) -> None:
    # 5 regenerations of an empty week: no model call, nothing counted
    for _ in range(5):
        res = api_regenerate_report(auth_client, START)
        assert res.status_code == 200 and res.json()["status"] == "unavailable"
    ids = _week(auth_client)
    # 5 regenerations without a narrator: nothing counted
    _no_narrator(fastapi_app)
    for _ in range(5):
        res = api_regenerate_report(auth_client, START)
        assert res.status_code == 200 and res.json()["status"] == "unavailable"
    # a GET that writes the narrative is not a regeneration either
    fastapi_app.dependency_overrides.pop(get_settings_dep)
    provider = FakeLLMProvider()
    fastapi_app.dependency_overrides[get_narrative_client] = provider
    provider.set([_draft(_para(f"V{i}.", *ids)) for i in range(4)])
    assert api_weekly_report(auth_client, START).json()["paragraphs"][0]["text"] == "V0."
    for i in range(1, 4):
        res = api_regenerate_report(auth_client, START)
        assert res.status_code == 200 and res.json()["paragraphs"][0]["text"] == f"V{i}."
    res = api_regenerate_report(auth_client, START)
    assert res.status_code == 429
    assert res.json()["detail"]["code"] == "regenerate_limit"
    assert len(provider.client.calls) == 4
    # GET keeps serving the cached narrative after the quota is spent
    assert api_weekly_report(auth_client, START).json()["paragraphs"][0]["text"] == "V3."


def test_a_fallback_regeneration_still_counts(
    auth_client: TestClient, fake_narrator: FakeLLMProvider
) -> None:
    ids = _week(auth_client)
    unsafe = _draft(_para("Danger zone this week.", *ids))
    fake_narrator.set([unsafe, unsafe, unsafe])
    for _ in range(3):
        body = api_regenerate_report(auth_client, START).json()
        _assert_fallback(body, ids)
    assert api_regenerate_report(auth_client, START).status_code == 429
    assert len(fake_narrator.client.calls) == 3


def test_the_narrator_never_receives_free_text_or_self_report_notes(
    auth_client: TestClient, fake_narrator: FakeLLMProvider
) -> None:
    """Facts carry no free text: no notes, no original text, no activity names, no phrases,
    no soreness entries (docs/API.md "Facts")."""
    from tests.conftest import api_create_soreness, api_put_wellness, api_upsert_vocabulary

    sid = str(
        api_create_session(
            auth_client,
            activities=[make_activity(name_raw="SENTINEL-NAME hitting")],
            original_text="SENTINEL-ORIGINAL 45 min hitting",
            session_date=START.isoformat(),
            duration_min=45,
            session_rpe=6,
            notes="SENTINEL-SESSION-NOTE",
        )["id"]
    )
    assert api_put_wellness(auth_client, START, note="SENTINEL-WELLNESS").status_code == 200
    assert (
        api_create_soreness(
            auth_client, date=START.isoformat(), region_id="achilles", severity=9, kind="pain",
            note="SENTINEL-SORENESS",
        ).status_code
        == 201
    )  # fmt: skip
    assert api_upsert_vocabulary(auth_client, "sentinel phrase", "tennis_match").status_code == 201
    fake_narrator.set([_draft(_para("One session.", sid))])
    assert api_weekly_report(auth_client, START).json()["status"] == "ok"
    [call] = fake_narrator.client.calls
    prompt = call["system"] + call["user"]
    assert sid in call["user"]
    assert "SENTINEL" not in prompt and "sentinel phrase" not in prompt.lower()
    assert '"severity"' not in call["user"] and '"note"' not in call["user"]
