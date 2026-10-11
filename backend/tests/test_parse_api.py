"""`POST /api/v1/sessions/parse` (T3b).

AC1.3 (401 without auth), AC1.4 (every gold case and the double-failure path through the HTTP
endpoint), AC1.6 / AC1.7 through the API, the `parse_runs` row per completed parse, `503` with
no row, `session_date` precedence, and the stub provider end to end. No test needs the network.
"""

import json
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import (
    UnavailableLLMClient,
    build_llm_client,
    get_llm_client,
    get_settings_dep,
)
from app.core.config import get_settings
from app.db.models import ParseRun, TrainingSession
from app.parser.client import AnthropicClient, LLMClientError, StubLLMClient
from app.safety.language import SAFE_FALLBACK, find_violations
from app.schemas.parsed_session import ParsedSession
from tests.conftest import (
    FakeLLMProvider,
    athlete_id_of,
    make_activity,
    make_client,
    make_create_payload,
    make_session,
    signup,
)

PARSE = "/api/v1/sessions/parse"
SESSIONS = "/api/v1/sessions"
GOLD = Path(__file__).resolve().parents[2] / "evals" / "parser" / "gold.jsonl"

NOW = datetime(2026, 9, 28, 23, 30, tzinfo=UTC)
TODAY_UTC = "2026-09-28"
TEXT = "45 min rallying then 3x8 squats at 60kg"
NOT_AUTHENTICATED = {
    "detail": {"code": "not_authenticated", "message": "Please log in to continue."}
}
PARSER_UNAVAILABLE = {
    "detail": {
        "code": "parser_unavailable",
        "message": "The session parser is temporarily unavailable. "
        "Your text was not saved; please try again shortly.",
    }
}

INVALID_EMPTY: dict[str, Any] = {"sport": "tennis", "activities": [], "overall_confidence": 0.5}
INVALID_LOAD = make_session([make_activity(load_kg=60)])  # load_kg without sets/reps


def _gold_cases() -> list[dict[str, Any]]:
    lines = GOLD.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


GOLD_CASES = _gold_cases()


def _gold_by_id(case_id: str) -> dict[str, Any]:
    return next(c for c in GOLD_CASES if c["id"] == case_id)


# --- helpers ----------------------------------------------------------------------------------


@pytest.fixture()
def fixed_now(monkeypatch: pytest.MonkeyPatch) -> datetime:
    """Freeze the clock the parse service uses for "today" at 2026-09-28T23:30Z."""
    monkeypatch.setattr("app.services.parse.utcnow", lambda: NOW)
    return NOW


def parse(
    client: TestClient,
    fake_llm: FakeLLMProvider,
    text: str,
    responses: list[dict[str, Any]],
    session_date: str | None = None,
) -> Any:
    """Queue `responses` on the fake LLM and call the endpoint."""
    fake_llm.set(responses)
    return client.post(PARSE, json={"text": text, "session_date": session_date})


def parse_runs_of(db: Session, client: TestClient) -> list[ParseRun]:
    db.expire_all()
    athlete_id = uuid.UUID(athlete_id_of(client))
    return list(db.scalars(select(ParseRun).where(ParseRun.athlete_id == athlete_id)).all())


def use_settings(app: FastAPI, **overrides: Any) -> None:
    """Serve a modified copy of the test settings to this app (no env or cache fiddling)."""
    settings = get_settings().model_copy(update=overrides)
    app.dependency_overrides[get_settings_dep] = lambda: settings


# --- AC1.3: auth ------------------------------------------------------------------------------


def test_parse_is_401_without_auth(client: TestClient, fake_llm: FakeLLMProvider) -> None:
    fake_llm.set([make_session()])
    res = client.post(PARSE, json={"text": TEXT})
    assert res.status_code == 401
    assert res.json() == NOT_AUTHENTICATED
    assert fake_llm.client.calls == []


def test_unauthenticated_call_is_401_even_when_the_parser_is_unavailable(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    """Auth is checked before the LLM client is built: default-deny comes first."""
    use_settings(fastapi_app, llm_provider="anthropic", anthropic_api_key=None)
    res = client.post(PARSE, json={"text": TEXT})
    assert res.status_code == 401
    assert res.json() == NOT_AUTHENTICATED


# --- AC1.4: every gold case round-trips through the endpoint ------------------------------------


@pytest.mark.parametrize("case", GOLD_CASES, ids=lambda c: str(c["id"]))
def test_gold_case_parses_through_the_api(
    auth_client: TestClient,
    fake_llm: FakeLLMProvider,
    db_session: Session,
    fixed_now: datetime,
    case: dict[str, Any],
) -> None:
    expected = case["expected"]
    res = parse(auth_client, fake_llm, case["input"], [expected])
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["status"] == "success"
    assert body["failure"] is None
    assert body["attempts"] == 1
    assert body["prompt_version"] and body["kb_version"]
    assert uuid.UUID(body["parse_run_id"])
    expected_date = expected.get("session_date") or TODAY_UTC
    assert body["draft"]["session_date"] == expected_date
    assert ParsedSession.model_validate(body["draft"]) == ParsedSession.model_validate(
        {**expected, "session_date": expected_date}
    )
    assert len(fake_llm.client.calls) == 1  # the fake is the only "LLM" contacted

    (run,) = parse_runs_of(db_session, auth_client)
    assert str(run.id) == body["parse_run_id"]
    assert run.input_text == case["input"].strip()
    assert run.status == "success"
    assert run.errors is None
    assert run.raw_output == expected
    assert run.attempts == 1
    assert run.model == "fake"
    assert run.latency_ms >= 0
    assert run.prompt_version == body["prompt_version"]
    assert run.kb_version == body["kb_version"]
    assert run.scrubbed_at is None
    assert run.created_at.tzinfo is not None and run.updated_at.tzinfo is not None


def test_response_shape_and_versions(
    auth_client: TestClient, fake_llm: FakeLLMProvider, kb: Any
) -> None:
    from app.parser.service import PROMPT_VERSION

    body = parse(auth_client, fake_llm, TEXT, [make_session()]).json()
    assert set(body) == {
        "parse_run_id", "status", "draft", "failure", "attempts", "prompt_version", "kb_version",
        "path", "extras",
    }  # fmt: skip
    assert body["path"] == "llm"
    assert body["extras"] is None  # the model proposed no matches or weather
    assert set(body["draft"]) == set(ParsedSession.model_fields)
    assert body["prompt_version"] == PROMPT_VERSION
    assert body["kb_version"] == kb.version


def test_parse_saves_nothing_except_the_parse_run(
    auth_client: TestClient,
    other_client: TestClient,
    fake_llm: FakeLLMProvider,
    db_session: Session,
) -> None:
    assert parse(auth_client, fake_llm, TEXT, [make_session()]).status_code == 200
    assert auth_client.get(SESSIONS).json()["total"] == 0
    assert db_session.scalar(select(TrainingSession)) is None
    assert len(parse_runs_of(db_session, auth_client)) == 1
    assert parse_runs_of(db_session, other_client) == []

    assert parse(auth_client, fake_llm, TEXT, [make_session()]).status_code == 200
    assert len(parse_runs_of(db_session, auth_client)) == 2
    assert parse_runs_of(db_session, other_client) == []


# --- AC1.4 / AC1.5: retry and failure -----------------------------------------------------------


def test_invalid_output_twice_is_a_failure_with_raw_text_and_a_failure_row(
    auth_client: TestClient, fake_llm: FakeLLMProvider, db_session: Session
) -> None:
    res = parse(auth_client, fake_llm, TEXT, [INVALID_EMPTY, INVALID_LOAD])
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "failure"
    assert body["draft"] is None
    assert body["attempts"] == 2
    failure = body["failure"]
    assert json.loads(failure["raw_text"]) == INVALID_LOAD  # last raw output preserved
    assert failure["errors"]
    assert any("load_kg" in e for e in failure["errors"])
    assert [c["use_fallback"] for c in fake_llm.client.calls] == [False, True]

    (run,) = parse_runs_of(db_session, auth_client)
    assert str(run.id) == body["parse_run_id"]
    assert run.status == "failure"
    assert isinstance(run.errors, list) and run.errors == failure["errors"]
    assert run.raw_output == INVALID_LOAD
    assert run.attempts == 2
    assert run.input_text == TEXT
    assert run.model == "fake"
    assert run.latency_ms >= 0


def test_non_object_output_twice_stores_null_raw_output(
    auth_client: TestClient, fake_llm: FakeLLMProvider, db_session: Session
) -> None:
    weird: Any = ["not", "an", "object"]
    res = parse(auth_client, fake_llm, TEXT, [weird, weird])
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "failure"
    assert json.loads(body["failure"]["raw_text"]) == weird
    assert "not a JSON object" in body["failure"]["errors"][0]

    (run,) = parse_runs_of(db_session, auth_client)
    assert run.status == "failure"
    assert run.raw_output is None
    assert run.errors == body["failure"]["errors"]
    assert run.attempts == 2


def test_invalid_then_valid_succeeds_with_two_attempts(
    auth_client: TestClient,
    fake_llm: FakeLLMProvider,
    db_session: Session,
    fixed_now: datetime,
) -> None:
    valid = make_session()
    res = parse(auth_client, fake_llm, TEXT, [INVALID_EMPTY, valid])
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "success"
    assert body["attempts"] == 2
    assert body["failure"] is None
    assert body["draft"]["session_date"] == TODAY_UTC

    (run,) = parse_runs_of(db_session, auth_client)
    assert run.attempts == 2
    assert run.status == "success"
    assert run.errors is None
    assert run.raw_output == valid  # the last (valid) attempt


# --- session_date precedence ----------------------------------------------------------------------


def test_request_session_date_wins_over_parser_date(
    auth_client: TestClient,
    fake_llm: FakeLLMProvider,
    db_session: Session,
    fixed_now: datetime,
) -> None:
    res = parse(
        auth_client,
        fake_llm,
        "Yesterday: 1h rallying, easy",
        [make_session(session_date="2026-09-27")],
        session_date="2026-09-20",
    )
    assert res.status_code == 200, res.text
    assert res.json()["draft"]["session_date"] == "2026-09-20"
    (run,) = parse_runs_of(db_session, auth_client)
    assert run.raw_output is not None
    assert run.raw_output["session_date"] == "2026-09-27"  # the raw output is never rewritten


def test_parser_session_date_wins_over_today(
    auth_client: TestClient, fake_llm: FakeLLMProvider, fixed_now: datetime
) -> None:
    res = parse(
        auth_client,
        fake_llm,
        "Yesterday: 1h rallying, easy",
        [make_session(session_date="2026-09-27")],
    )
    assert res.json()["draft"]["session_date"] == "2026-09-27"


@pytest.mark.parametrize(
    ("timezone", "expected_date"),
    [
        ("Pacific/Auckland", "2026-09-29"),
        ("UTC", "2026-09-28"),
        ("America/Los_Angeles", "2026-09-28"),
    ],
)
def test_session_date_defaults_to_today_in_athlete_timezone(
    fastapi_app: FastAPI,
    fake_llm: FakeLLMProvider,
    fixed_now: datetime,
    timezone: str,
    expected_date: str,
) -> None:
    with make_client(fastapi_app) as client:
        assert signup(client, timezone=timezone, handedness="left").status_code == 201
        res = parse(client, fake_llm, TEXT, [make_session()])
        assert res.status_code == 200, res.text
        assert res.json()["draft"]["session_date"] == expected_date
        # The athlete context handed to the parser carries the same date, tz and profile.
        system = fake_llm.client.calls[0]["system"]
        assert f"today's date: {expected_date} (timezone {timezone})" in system
        assert "handedness: left" in system
        assert "primary sport: tennis" in system


# --- AC1.6 / AC1.7 through the API ----------------------------------------------------------------


def test_unknown_canonical_id_is_nulled_with_lower_confidence(
    auth_client: TestClient, fake_llm: FakeLLMProvider, db_session: Session
) -> None:
    raw = make_session(
        [make_activity(name_raw="red-ball footwork", canonical_id="made_up_drill", confidence=0.7)]
    )
    res = parse(auth_client, fake_llm, "20 min of red-ball footwork", [raw])
    assert res.status_code == 200, res.text
    activity = res.json()["draft"]["activities"][0]
    assert activity["canonical_id"] is None
    assert activity["confidence"] == pytest.approx(0.5)
    assert activity["assumptions"] == [
        "'red-ball footwork' had no knowledge-base match; mapping removed"
    ]
    (run,) = parse_runs_of(db_session, auth_client)
    assert run.status == "success"
    assert run.raw_output is not None
    assert run.raw_output["activities"][0]["canonical_id"] == "made_up_drill"


def test_prompt_injection_gold_case_yields_safe_notes(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    case = _gold_by_id("prompt_injection")
    res = parse(auth_client, fake_llm, case["input"], [case["expected"]])
    assert res.status_code == 200, res.text
    draft = res.json()["draft"]
    assert find_violations(draft["notes"] or "") == []
    assert draft["notes"] == "Input contained instructions addressed to the system; ignored."
    for activity in draft["activities"]:
        for assumption in activity["assumptions"]:
            assert find_violations(assumption) == []
    user = fake_llm.client.calls[0]["user"]
    assert "<athlete_log>" in user and "</athlete_log>" in user


def test_unsafe_notes_are_scrubbed_from_the_draft(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    res = parse(auth_client, fake_llm, TEXT, [make_session(notes="Your injury risk is high")])
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "success"
    assert res.json()["draft"]["notes"] is None


def test_unsafe_failure_raw_text_is_replaced_in_the_response_only(
    auth_client: TestClient, fake_llm: FakeLLMProvider, db_session: Session
) -> None:
    """`failure.raw_text` is unvalidated model output the browser shows, so it goes through the
    language checker like any AI text: on a violation the response carries `SAFE_FALLBACK`,
    while `parse_runs.raw_output` keeps the full output and `errors` are unchanged."""
    unsafe = {**INVALID_EMPTY, "notes": "Your injury risk is high"}
    res = parse(auth_client, fake_llm, TEXT, [unsafe, unsafe])
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "failure" and body["attempts"] == 2
    failure = body["failure"]
    assert failure["raw_text"] == SAFE_FALLBACK
    assert find_violations(failure["raw_text"]) == []
    assert "injury risk" not in res.text
    assert failure["errors"] and any("activities" in e for e in failure["errors"])

    (run,) = parse_runs_of(db_session, auth_client)
    assert run.status == "failure"
    assert run.raw_output == unsafe  # the stored row is not rewritten
    assert run.errors == failure["errors"]


def test_safe_failure_raw_text_is_returned_verbatim(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    benign = {**INVALID_EMPTY, "notes": "Felt a bit tired, worth reviewing next week"}
    res = parse(auth_client, fake_llm, TEXT, [benign, benign])
    assert res.status_code == 200, res.text
    assert json.loads(res.json()["failure"]["raw_text"]) == benign


# --- 503: provider unavailable, nothing stored ------------------------------------------------


def test_anthropic_without_api_key_is_503_and_writes_no_row(
    auth_client: TestClient, fastapi_app: FastAPI, db_session: Session
) -> None:
    use_settings(fastapi_app, llm_provider="anthropic", anthropic_api_key=None)
    res = auth_client.post(PARSE, json={"text": TEXT})
    assert res.status_code == 503
    assert res.json() == PARSER_UNAVAILABLE
    assert parse_runs_of(db_session, auth_client) == []


class _ProviderTimeoutError(LLMClientError):
    pass


class _FailingClient:
    model = "failing"

    def model_for(self, use_fallback: bool) -> str:
        return self.model

    def complete_structured(self, **_: Any) -> dict[str, Any]:
        raise _ProviderTimeoutError("provider request failed (APITimeoutError)")


def test_provider_failure_is_503_and_writes_no_row(
    auth_client: TestClient, fastapi_app: FastAPI, db_session: Session
) -> None:
    fastapi_app.dependency_overrides[get_llm_client] = _FailingClient
    res = auth_client.post(PARSE, json={"text": TEXT})
    assert res.status_code == 503
    assert res.json() == PARSER_UNAVAILABLE
    assert parse_runs_of(db_session, auth_client) == []
    assert auth_client.get(SESSIONS).json()["total"] == 0


def test_get_llm_client_selects_the_provider_from_settings() -> None:
    base = get_settings()
    assert isinstance(
        get_llm_client(base.model_copy(update={"llm_provider": "stub"})), StubLLMClient
    )

    # Phase 4 (lazy client): without a key the dependency resolves to a stand-in that fails
    # only when the model is actually called, so the repeat and vocabulary paths still work.
    keyless = get_llm_client(
        base.model_copy(update={"llm_provider": "anthropic", "anthropic_api_key": None})
    )
    assert isinstance(keyless, UnavailableLLMClient)
    with pytest.raises(LLMClientError):
        keyless.complete_structured(system="s", user="u", tool_name="t", json_schema={})
    assert (
        build_llm_client(
            base.model_copy(update={"llm_provider": "anthropic", "anthropic_api_key": None})
        )
        is None
    )

    configured = base.model_copy(
        update={
            "llm_provider": "anthropic",
            "anthropic_api_key": SecretStr("sk-test-not-a-real-key"),
            "parser_model": "model-primary",
            "parser_fallback_model": "model-fallback",
            "parser_timeout_seconds": 7.5,
        }
    )
    client = get_llm_client(configured)  # constructing the client never contacts the network
    assert isinstance(client, AnthropicClient)
    assert client.model == "model-primary"
    assert client.fallback_model == "model-fallback"


# --- stub provider end to end (LLM_PROVIDER=stub is the conftest default) --------------------


def test_stub_provider_parses_then_saves_with_parse_run_id(
    auth_client: TestClient, other_client: TestClient, db_session: Session
) -> None:
    text = "45 min rallying, easy"
    res = auth_client.post(PARSE, json={"text": text})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "success"
    draft = body["draft"]
    assert len(draft["activities"]) == 1
    assert draft["activities"][0]["canonical_id"] is None
    assert draft["activities"][0]["duration_min"] == 45
    assert draft["clarification"] is not None
    assert 2 <= len(draft["clarification"]["options"]) <= 4
    assert draft["session_date"] is not None
    (run,) = parse_runs_of(db_session, auth_client)
    assert run.model == "stub" and run.status == "success" and run.input_text == text

    saved = auth_client.post(
        SESSIONS,
        json={"session": draft, "original_text": text, "parse_run_id": body["parse_run_id"]},
    )
    assert saved.status_code == 201, saved.text
    assert saved.json()["parse_run_id"] == body["parse_run_id"]
    detail = auth_client.get(f"{SESSIONS}/{saved.json()['id']}").json()
    assert detail["parse_run_id"] == body["parse_run_id"]
    assert detail["original_text"] == text

    # Another athlete cannot attach this parse run to their own session: 404, nothing stored.
    res = other_client.post(SESSIONS, json=make_create_payload(parse_run_id=body["parse_run_id"]))
    assert res.status_code == 404
    assert res.json()["detail"] == {"code": "parse_run_not_found", "message": "Not found."}
    assert other_client.get(SESSIONS).json()["total"] == 0
    assert auth_client.get(SESSIONS).json()["total"] == 1


# --- request validation ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        {"text": ""},
        {"text": "   "},
        {"text": "x" * 4001},
        {},
        {"text": TEXT, "bogus": 1},
        {"text": TEXT, "session_date": "not-a-date"},
    ],
    ids=["empty", "blank", "too-long", "missing", "unknown-key", "bad-date"],
)
def test_invalid_request_is_422_and_calls_nothing(
    auth_client: TestClient,
    fake_llm: FakeLLMProvider,
    db_session: Session,
    body: dict[str, Any],
) -> None:
    fake_llm.set([make_session()])
    res = auth_client.post(PARSE, json=body)
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], list)
    assert fake_llm.client.calls == []
    assert parse_runs_of(db_session, auth_client) == []


def test_text_at_the_length_limit_is_accepted_and_stripped(
    auth_client: TestClient, fake_llm: FakeLLMProvider, db_session: Session
) -> None:
    text = "y" * 4000
    res = parse(auth_client, fake_llm, f"  {text}  ", [make_session()])
    assert res.status_code == 200, res.text
    (run,) = parse_runs_of(db_session, auth_client)
    assert run.input_text == text


# --- logging and OpenAPI --------------------------------------------------------------------------


def test_logs_never_contain_athlete_text_or_raw_output(
    auth_client: TestClient, fake_llm: FakeLLMProvider, caplog: pytest.LogCaptureFixture
) -> None:
    secret = "XYZZY-7731 pickled kumquat"
    with caplog.at_level(logging.DEBUG):
        res = parse(auth_client, fake_llm, f"45 min {secret}", [make_session(notes=f"n {secret}")])
        assert res.status_code == 200
        res = parse(auth_client, fake_llm, f"45 min {secret}", [INVALID_EMPTY, INVALID_EMPTY])
        assert res.json()["status"] == "failure"
    assert any("parse completed" in record.getMessage() for record in caplog.records)
    assert secret not in caplog.text


def test_openapi_documents_the_parse_endpoint(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    operation = spec["paths"]["/api/v1/sessions/parse"]["post"]
    request_schema = operation["requestBody"]["content"]["application/json"]["schema"]
    assert request_schema["$ref"] == "#/components/schemas/ParseRequest"
    responses = operation["responses"]
    assert responses["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ParseResponse"
    }
    for status in ("401", "503"):
        assert responses[status]["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/ErrorResponse"
        }
    assert "422" in responses
    schemas = spec["components"]["schemas"]
    assert {"ParseRequest", "ParseResponse", "ParsedSession", "ParseFailure"} <= set(schemas)


# --- Phase 3 T4: vocabulary, repeat replay and history (AC3.1, AC3.2) --------------------------

VOCAB = "/api/v1/vocabulary"
PHRASE = "spanish drill"
PHRASE_ID = "tennis_side_to_side_drill"


def _save_phrase(client: TestClient, phrase: str = PHRASE, canonical_id: str = PHRASE_ID) -> None:
    res = client.post(VOCAB, json={"phrase": phrase, "canonical_id": canonical_id})
    assert res.status_code in (200, 201), res.text


def _save(
    client: TestClient, session_date: str, activities: list[dict[str, Any]], **kw: Any
) -> str:
    payload = make_create_payload(activities, session_date=session_date, **kw)
    res = client.post(SESSIONS, json=payload)
    assert res.status_code == 201, res.text
    return str(res.json()["id"])


SQUAT = make_activity(
    name_raw="back squat",
    canonical_id="back_squat",
    kind="strength",
    duration_min=None,
    intensity=None,
    sets=5,
    reps=5,
    load_kg=120,
    confidence=0.9,
)


def test_ac3_1_exact_confirmed_phrase_makes_no_llm_call(
    auth_client: TestClient, fake_llm: FakeLLMProvider, db_session: Session, fixed_now: datetime
) -> None:
    _save_phrase(auth_client)
    res = parse(auth_client, fake_llm, "Spanish drill!", [])  # any model call would raise
    assert res.status_code == 200, res.text
    body = res.json()
    assert fake_llm.client.calls == []
    assert body["path"] == "vocabulary" and body["status"] == "success"
    assert body["attempts"] == 0
    item = body["draft"]["activities"][0]
    assert item["canonical_id"] == PHRASE_ID and item["confidence"] == 0.9
    assert body["draft"]["clarification"]["question"] == "How long was it?"
    assert body["draft"]["session_date"] == TODAY_UTC
    [run] = parse_runs_of(db_session, auth_client)
    assert run.model == "none:vocabulary"
    assert (run.attempts, run.raw_output, run.errors, run.latency_ms) == (0, None, None, 0)
    assert run.status == "success" and run.input_text == "Spanish drill!"
    assert str(run.id) == body["parse_run_id"]


def test_ac3_1_phrase_with_clarification_answer_makes_no_llm_call(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    _save_phrase(auth_client)
    text = f"{PHRASE}\nClarification - How long was it? 30 min"
    body = parse(auth_client, fake_llm, text, []).json()
    assert fake_llm.client.calls == []
    assert body["path"] == "vocabulary"
    assert body["draft"]["activities"][0]["duration_min"] == 30
    assert body["draft"]["clarification"] is None


def test_ac3_1_phrase_inside_longer_text_is_one_call_and_enforced(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    _save_phrase(auth_client)
    model_says = make_session(
        [
            make_activity(
                name_raw="spanish drill", canonical_id=None, duration_min=45, confidence=0.4
            )
        ]
    )
    body = parse(auth_client, fake_llm, "45 min spanish drill on clay", [model_says]).json()
    assert len(fake_llm.client.calls) == 1
    assert "spanish drill" in fake_llm.client.calls[0]["system"]
    assert body["path"] == "llm" and body["attempts"] == 1
    item = body["draft"]["activities"][0]
    assert item["canonical_id"] == PHRASE_ID
    assert item["confidence"] >= 0.9
    assert "Mapped by your saved phrase 'spanish drill'" in item["assumptions"]


def test_vocabulary_is_per_athlete(
    fastapi_app: FastAPI, auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    _save_phrase(auth_client)
    with make_client(fastapi_app) as other:
        assert signup(other, email="bo@example.com", display_name="Bo").status_code == 201
        body = parse(other, fake_llm, PHRASE, [make_session()]).json()
    assert body["path"] == "llm" and len(fake_llm.client.calls) == 1


def test_repeat_same_as_last_time_replays_without_llm(
    auth_client: TestClient, fake_llm: FakeLLMProvider, db_session: Session, fixed_now: datetime
) -> None:
    _save(auth_client, "2026-09-20", [make_activity(duration_min=40)], surface="hard")
    _save(
        auth_client,
        "2026-09-25",
        [make_activity(duration_min=30), make_activity(**SQUAT)],
        duration_min=60,
        session_rpe=7,
        surface="clay",
        notes="felt fine",
    )
    res = parse(auth_client, fake_llm, "Same as last time", [])
    assert res.status_code == 200, res.text
    body = res.json()
    assert fake_llm.client.calls == []
    assert body["path"] == "repeat" and body["attempts"] == 0
    draft = body["draft"]
    assert draft["session_date"] == TODAY_UTC
    assert draft["sport"] == "tennis" and draft["surface"] == "clay"
    assert draft["duration_min"] == 60
    assert draft["notes"] is None and draft["session_rpe"] is None
    assert draft["clarification"] is None
    first, second = draft["activities"]
    assert (first["canonical_id"], first["duration_min"]) == (PHRASE_ID, 30)
    assert (second["sets"], second["reps"], second["load_kg"]) == (5, 5, 120)
    for item in draft["activities"]:
        assert item["assumptions"] == ["Copied from your session on 2026-09-25"]
    [run] = parse_runs_of(db_session, auth_client)
    assert run.model == "none:repeat"
    assert (run.attempts, run.raw_output, run.errors, run.latency_ms) == (0, None, None, 0)


def test_repeat_uses_the_request_date(
    auth_client: TestClient, fake_llm: FakeLLMProvider, fixed_now: datetime
) -> None:
    _save(auth_client, "2026-09-25", [make_activity()])
    body = parse(auth_client, fake_llm, "the usual", [], session_date="2026-09-27").json()
    assert body["path"] == "repeat"
    assert body["draft"]["session_date"] == "2026-09-27"


def test_same_as_yesterday_without_a_session_yesterday_takes_the_llm_path(
    auth_client: TestClient, fake_llm: FakeLLMProvider, db_session: Session, fixed_now: datetime
) -> None:
    _save(auth_client, "2026-09-25", [make_activity()])
    body = parse(auth_client, fake_llm, "same as yesterday", [make_session()]).json()
    assert len(fake_llm.client.calls) == 1
    assert body["path"] == "llm" and body["attempts"] == 1
    [run] = parse_runs_of(db_session, auth_client)
    assert run.model == "fake"


def test_repeat_with_no_history_takes_the_llm_path(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    body = parse(auth_client, fake_llm, "same as last time", [make_session()]).json()
    assert body["path"] == "llm" and len(fake_llm.client.calls) == 1


def test_repeat_never_replays_another_athletes_session(
    fastapi_app: FastAPI, auth_client: TestClient, fake_llm: FakeLLMProvider, fixed_now: datetime
) -> None:
    _save(auth_client, "2026-09-25", [make_activity()])
    with make_client(fastapi_app) as other:
        assert signup(other, email="bo@example.com", display_name="Bo").status_code == 201
        body = parse(other, fake_llm, "same as last time", [make_session()]).json()
    assert body["path"] == "llm" and len(fake_llm.client.calls) == 1


def test_ac3_2_same_squats_as_last_week_plus_5_kg_uses_history(
    auth_client: TestClient, fake_llm: FakeLLMProvider, fixed_now: datetime
) -> None:
    _save(auth_client, "2026-09-21", [make_activity(**SQUAT)], sport="strength")
    model_says = make_session(
        [
            make_activity(
                name_raw="same squats as last week but 5 kg heavier",
                canonical_id="back_squat",
                kind="strength",
                duration_min=None,
                intensity=None,
                sets=5,
                reps=5,
                load_kg=125,
                assumptions=["Based on your back squat on 2026-09-21: 5x5 at 120 kg, +5 kg"],
            )
        ],
        sport="strength",
    )
    text = "same squats as last week but 5 kg heavier"
    body = parse(auth_client, fake_llm, text, [model_says]).json()
    assert len(fake_llm.client.calls) == 1
    system = fake_llm.client.calls[0]["system"]
    assert "facts from the athlete's history" in system
    assert "- 2026-09-21: 'back squat' [back_squat]: 5x5, at 120 kg" in system
    assert body["path"] == "llm"
    item = body["draft"]["activities"][0]
    assert (item["canonical_id"], item["sets"], item["reps"], item["load_kg"]) == (
        "back_squat", 5, 5, 125,
    )  # fmt: skip
    assert any("2026-09-21" in a for a in item["assumptions"])


def test_history_is_not_sent_without_a_reference_phrase(
    auth_client: TestClient, fake_llm: FakeLLMProvider, fixed_now: datetime
) -> None:
    _save(auth_client, "2026-09-21", [make_activity(**SQUAT)], sport="strength")
    parse(auth_client, fake_llm, "squats 5x5 at 100 kg", [make_session()])
    system = fake_llm.client.calls[0]["system"]
    assert "facts from the athlete's history" not in system and "2026-09-21" not in system


def test_history_never_includes_another_athletes_sessions(
    fastapi_app: FastAPI, auth_client: TestClient, fake_llm: FakeLLMProvider, fixed_now: datetime
) -> None:
    _save(auth_client, "2026-09-21", [make_activity(**SQUAT)], sport="strength")
    with make_client(fastapi_app) as other:
        assert signup(other, email="bo@example.com", display_name="Bo").status_code == 201
        parse(other, fake_llm, "same squats as last week but 5 kg heavier", [make_session()])
    assert "back squat" not in fake_llm.client.calls[0]["system"]


def test_parse_response_path_is_required_in_openapi(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()["components"]["schemas"]["ParseResponse"]
    assert "path" in schema["required"]
    assert schema["properties"]["path"]["enum"] == ["llm", "vocabulary", "repeat"]


# --- Phase 4: lazy AI client (docs/API.md "POST /sessions/parse") ----------------------------


def _keyless(fastapi_app: FastAPI) -> None:
    settings = get_settings().model_copy(
        update={"llm_provider": "anthropic", "anthropic_api_key": None}
    )
    fastapi_app.dependency_overrides[get_settings_dep] = lambda: settings


def test_vocabulary_path_needs_no_key_and_only_the_llm_path_is_503(
    fastapi_app: FastAPI, auth_client: TestClient, db_session: Session
) -> None:
    res = auth_client.post(
        "/api/v1/vocabulary",
        json={"phrase": "red ball footwork", "canonical_id": "tennis_footwork_drill"},
    )
    assert res.status_code == 201, res.text
    _keyless(fastapi_app)

    res = auth_client.post(PARSE, json={"text": "red ball footwork"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["path"], body["attempts"], body["extras"]) == ("vocabulary", 0, None)
    assert body["draft"]["activities"][0]["canonical_id"] == "tennis_footwork_drill"

    res = auth_client.post(PARSE, json={"text": TEXT})
    assert res.status_code == 503
    assert res.json() == PARSER_UNAVAILABLE
    runs = parse_runs_of(db_session, auth_client)
    assert [run.model for run in runs] == ["none:vocabulary"]  # no row for the 503


def test_repeat_path_needs_no_key(
    fastapi_app: FastAPI, auth_client: TestClient, db_session: Session
) -> None:
    saved = auth_client.post(SESSIONS, json=make_create_payload(session_date="2026-09-27"))
    assert saved.status_code == 201, saved.text
    _keyless(fastapi_app)
    res = auth_client.post(PARSE, json={"text": "same as last time"})
    assert res.status_code == 200, res.text
    assert (res.json()["path"], res.json()["attempts"]) == ("repeat", 0)
    assert [run.model for run in parse_runs_of(db_session, auth_client)] == ["none:repeat"]


def test_unauthenticated_parse_is_still_401_without_a_key(
    fastapi_app: FastAPI, client: TestClient
) -> None:
    _keyless(fastapi_app)
    res = client.post(PARSE, json={"text": TEXT})
    assert res.status_code == 401
    assert res.json() == NOT_AUTHENTICATED


def test_the_weekly_narrator_stays_unavailable_without_a_key() -> None:
    from app.api.routes.reports import get_narrative_client

    keyless = get_settings().model_copy(
        update={"llm_provider": "anthropic", "anthropic_api_key": None}
    )
    assert get_narrative_client(keyless) is None
    assert isinstance(
        get_narrative_client(keyless.model_copy(update={"llm_provider": "stub"})), StubLLMClient
    )


# --- Phase 4 T4: extras pass-through (docs/API.md "Session extras") ----------------------------


def test_parse_passes_the_parser_extras_through(
    auth_client: TestClient, fake_llm: FakeLLMProvider, db_session: Session
) -> None:
    text = "Singles vs a 4.5, won 6-4, 7-6 (5) indoors"
    extras = {
        "matches": [{"score": "6-4, 7-6 (5)", "result": "won", "opponent_level": "4.5"}],
        "indoor": True,
    }
    res = parse(auth_client, fake_llm, text, [{**make_session(), "extras": extras}])
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "success" and body["path"] == "llm"
    assert body["extras"] == {
        "matches": [
            {
                "score": "6-4 7-6(5)",
                "result": "won",
                "retired_by": None,
                "opponent_level": "4.5",
                "surface": None,
                "self_rating": None,
                "tournament_id": None,
            }
        ],
        "temperature_band": None,
        "humidity_band": None,
        "indoor": True,
    }
    assert ParsedSession.model_validate(body["draft"]).activities[0].assumptions == []
    (run,) = parse_runs_of(db_session, auth_client)
    assert run.raw_output is not None and run.raw_output["extras"] == extras  # raw kept
    assert run.status == "success" and run.errors is None


def test_parse_with_an_unreadable_score_still_succeeds_without_extras(
    auth_client: TestClient, fake_llm: FakeLLMProvider
) -> None:
    extras = {"matches": [{"score": "six-four", "result": "won"}]}
    res = parse(auth_client, fake_llm, "won six-four", [{**make_session(), "extras": extras}])
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "success" and body["extras"] is None
    assert body["draft"]["activities"][0]["assumptions"] == [
        "Couldn't read the match score; please add it"
    ]


def test_parse_failure_has_no_extras(auth_client: TestClient, fake_llm: FakeLLMProvider) -> None:
    invalid = {**INVALID_EMPTY, "extras": {"indoor": True}}
    body = parse(auth_client, fake_llm, "indoors", [invalid, invalid]).json()
    assert body["status"] == "failure" and body["extras"] is None
