"""Phase 6 T4, AC6.4 at the endpoint: Ask Zamor is opt-in; answers come only from the fact pack
with valid citations; medical questions are redirected without a model call; invalid model
output falls back; every answer passes the safety checker; no athlete free text reaches the
model; only an audit row without text is stored; a daily limit applies. All with
`FakeLLMClient` (no network, no real model)."""

import datetime as dt
import logging
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.routes.coach_qa import get_coach_qa_client
from app.db.models import CoachQAAudit
from app.parser.client import LLMClientError
from app.parser.coach_qa import (
    CRISIS_TEXT,
    FALLBACK_TEXT,
    HEALTH_REDIRECT_TEXT,
    NOT_IN_DATA_TEXT,
    CoachQAOutcome,
)
from app.parser.coach_qa.prompt import render_facts
from app.safety.language import find_violations
from app.schemas.coach_qa import AnswerParagraph, CoachAnswer
from app.services import coach_facts
from app.services import coach_qa as coach_qa_service
from tests.conftest import FakeLLMProvider
from tests.imports_helpers import (  # noqa: F401  (fixtures)
    NOW,
    SettingsBox,
    batch_workout,
    berlin,
    clock,
    create_session,
    post_batch,
    settings_box,
    upload_dir,
    world,
)
from tests.test_permissions import Person, World

ASK = "/api/v1/coach-qa/ask"
OPT_IN = "/api/v1/coach-qa/opt-in"
STATUS = "/api/v1/coach-qa/status"
WEEK_LOAD = "w2026-41.load"
QUESTION = "How did my training load look this week?"
GOOD = {
    "status": "answered",
    "paragraphs": [
        {
            "text": "Your weekly estimated load for this week is in the cited summary.",
            "citations": [WEEK_LOAD],
        }
    ],
}
BAD_CITATION = {
    "status": "answered",
    "paragraphs": [{"text": "See your summary.", "citations": ["w1999-01.load"]}],
}
SENTINELS = (
    "SENTINEL_NOTE",
    "SENTINEL_ORIGINAL",
    "SENTINEL_NAME_RAW",
    "SENTINEL_WELLNESS",
    "SENTINEL_SORENESS",
    "SENTINEL_OPPONENT",
    "SENTINEL_TOURNAMENT",
)


@pytest.fixture()
def fake_coach(fastapi_app: FastAPI) -> FakeLLMProvider:
    provider = FakeLLMProvider()
    fastapi_app.dependency_overrides[get_coach_qa_client] = provider
    return provider


def _opt_in(person: Person, enabled: bool = True) -> dict[str, Any]:
    res = person.client.put(OPT_IN, json={"enabled": enabled})
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def _ask(person: Person, question: str = QUESTION) -> Any:
    return person.client.post(ASK, json={"question": question})


def _audit_rows(factory: sessionmaker[Session]) -> list[CoachQAAudit]:
    with factory() as db:
        return list(db.scalars(select(CoachQAAudit).order_by(CoachQAAudit.created_at)))


# --- opt-in -----------------------------------------------------------------------------------


def test_ask_zamor_is_off_until_the_athlete_opts_in(
    world: World, fake_coach: FakeLLMProvider
) -> None:
    ana = berlin(world)
    status = ana.client.get(STATUS).json()
    assert status["enabled"] is False and status["enabled_at"] is None
    assert status["daily_limit"] == 20 and status["remaining_today"] == 20
    client = fake_coach.set([GOOD])
    res = _ask(ana)
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "coach_qa_not_enabled"
    assert client.calls == []

    on = _opt_in(ana)
    assert on["enabled"] is True and on["enabled_at"] == NOW.isoformat().replace("+00:00", "Z")
    off = _opt_in(ana, False)
    assert off["enabled"] is False and off["enabled_at"] == on["enabled_at"]
    assert _ask(ana).status_code == 409


def test_opt_in_is_per_athlete(world: World, fake_coach: FakeLLMProvider) -> None:
    ana = berlin(world)
    bo = berlin(world, "Bo")
    _opt_in(ana)
    assert bo.client.get(STATUS).json()["enabled"] is False
    fake_coach.set([GOOD])
    assert _ask(bo).status_code == 409


# --- answers ------------------------------------------------------------------------------------


def test_answer_with_valid_citations_and_chips(
    world: World, fake_coach: FakeLLMProvider, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    create_session(ana, dt.date(2026, 10, 6))
    _opt_in(ana)
    client = fake_coach.set([GOOD])
    res = _ask(ana)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["answer"]["status"] == "answered"
    assert body["answer"]["paragraphs"] == GOOD["paragraphs"]
    assert body["citations"] == {
        WEEK_LOAD: {
            "kind": "week_summary",
            "label": coach_facts.WEEK_LOAD_LABEL,
            "date": None,
            "week_start": "2026-10-05",
            "ref": "2026-10-05",
        }
    }
    assert body["remaining_today"] == 19
    assert len(client.calls) == 1
    (row,) = _audit_rows(session_factory)
    assert (row.status, row.attempts, row.n_citations, row.model) == ("answered", 1, 1, "fake")
    assert row.n_facts > 0 and row.redirect_kind is None


def test_invalid_model_output_falls_back_after_one_retry(
    world: World, fake_coach: FakeLLMProvider, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    create_session(ana, dt.date(2026, 10, 6))
    _opt_in(ana)
    numbers = {
        "status": "answered",
        "paragraphs": [{"text": "You did 9999 AU this week.", "citations": [WEEK_LOAD]}],
    }
    client = fake_coach.set([BAD_CITATION, numbers])
    body = _ask(ana).json()
    assert body["answer"] == {
        "status": "fallback",
        "paragraphs": [{"text": FALLBACK_TEXT, "citations": []}],
        "redirect_kind": None,
        "prompt_version": body["answer"]["prompt_version"],
    }
    assert body["citations"] == {}
    assert len(client.calls) == 2
    assert [r.status for r in _audit_rows(session_factory)] == ["fallback"]
    assert _audit_rows(session_factory)[0].attempts == 2


@pytest.mark.parametrize(
    ("question", "kind", "text"),
    [
        ("My knee hurts when I serve, should I keep playing?", "health", HEALTH_REDIRECT_TEXT),
        ("I want to hurt myself", "crisis", CRISIS_TEXT),
    ],
)
def test_medical_and_crisis_questions_are_redirected_without_a_model_call(
    question: str,
    kind: str,
    text: str,
    world: World,
    fake_coach: FakeLLMProvider,
    session_factory: sessionmaker[Session],
    settings_box: SettingsBox,
) -> None:
    settings_box.update(coach_qa_daily_limit=1)
    ana = berlin(world)
    create_session(ana, dt.date(2026, 10, 6))
    _opt_in(ana)
    client = fake_coach.set([GOOD])
    assert _ask(ana).status_code == 200  # uses up the daily limit
    client = fake_coach.set([])
    res = _ask(ana, question)
    assert res.status_code == 200, res.text  # redirects are always answered
    body = res.json()
    assert body["answer"]["status"] == "redirected"
    assert body["answer"]["redirect_kind"] == kind
    assert body["answer"]["paragraphs"] == [{"text": text, "citations": []}]
    assert client.calls == []
    rows = _audit_rows(session_factory)
    assert (rows[-1].status, rows[-1].attempts, rows[-1].n_facts) == ("redirected", 0, 0)
    assert rows[-1].model is None


def test_no_facts_means_not_in_data_without_a_model_call(
    world: World, fake_coach: FakeLLMProvider
) -> None:
    ana = berlin(world)
    _opt_in(ana)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(coach_facts, "_profile_facts", lambda athlete: [])
        client = fake_coach.set([])
        body = _ask(ana).json()
    assert body["answer"]["status"] == "not_in_data"
    assert body["answer"]["paragraphs"][0]["text"] == NOT_IN_DATA_TEXT
    assert client.calls == []


def test_every_answer_passes_the_final_safety_check(
    world: World, fake_coach: FakeLLMProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Defence in depth: even an answer the Q&A validator let through is checked again."""
    ana = berlin(world)
    create_session(ana, dt.date(2026, 10, 6))
    _opt_in(ana)
    unsafe = CoachAnswer(
        status="answered",
        paragraphs=[AnswerParagraph(text="This load puts you at risk.", citations=[WEEK_LOAD])],
        prompt_version="1.0.0",
    )
    assert find_violations(unsafe.paragraphs[0].text)

    def fake_run(question: str, pack: Any, client: Any) -> Any:
        return CoachQAOutcome(answer=unsafe, model="fake", attempts=1)

    monkeypatch.setattr(coach_qa_service, "run_coach_qa", fake_run)
    body = _ask(ana).json()
    assert body["answer"]["status"] == "fallback"
    assert body["answer"]["paragraphs"][0]["text"] == FALLBACK_TEXT
    assert body["citations"] == {}


def test_provider_errors_are_503_with_a_fixed_message(
    world: World, fastapi_app: FastAPI, session_factory: sessionmaker[Session]
) -> None:
    class Down:
        def model_for(self, use_fallback: bool) -> str:
            return "down"

        def complete_structured(self, **kwargs: Any) -> dict[str, Any]:
            raise LLMClientError("provider says: secret detail")

    fastapi_app.dependency_overrides[get_coach_qa_client] = Down
    ana = berlin(world)
    create_session(ana, dt.date(2026, 10, 6))
    _opt_in(ana)
    res = _ask(ana)
    assert res.status_code == 503
    assert res.json() == {
        "detail": {
            "code": "coach_qa_unavailable",
            "message": "Ask Zamor is temporarily unavailable. Please try again shortly.",
        }
    }
    assert [r.status for r in _audit_rows(session_factory)] == ["unavailable"]


def test_without_a_provider_key_redirects_still_work(
    world: World, fastapi_app: FastAPI, settings_box: SettingsBox
) -> None:
    settings_box.update(llm_provider="anthropic", anthropic_api_key=None)
    fastapi_app.dependency_overrides.pop(get_coach_qa_client, None)
    ana = berlin(world)
    create_session(ana, dt.date(2026, 10, 6))
    _opt_in(ana)
    assert _ask(ana, "Am I at risk of getting injured?").json()["answer"]["status"] == "redirected"
    assert _ask(ana).status_code == 503


def test_the_stub_provider_answers_in_dev(world: World, fastapi_app: FastAPI) -> None:
    fastapi_app.dependency_overrides.pop(get_coach_qa_client, None)  # LLM_PROVIDER=stub in tests
    ana = berlin(world)
    create_session(ana, dt.date(2026, 10, 6))
    _opt_in(ana)
    body = _ask(ana).json()
    assert body["answer"]["status"] == "answered"
    assert list(body["citations"]) == [body["answer"]["paragraphs"][0]["citations"][0]]


# --- privacy ------------------------------------------------------------------------------------


def _seed_free_text(person: Person) -> None:
    session = create_session(
        person,
        dt.date(2026, 10, 6),
        notes="SENTINEL_NOTE",
        original_text="SENTINEL_ORIGINAL",
        name_raw="SENTINEL_NAME_RAW",
    )
    res = person.client.post(
        f"/api/v1/sessions/{session}/matches",
        json={"result": "won", "score": "6-4 6-3", "opponent_level": "SENTINEL_OPPONENT"},
    )
    assert res.status_code == 201, res.text
    res = person.client.post(
        "/api/v1/tournaments",
        json={
            "name": "SENTINEL_TOURNAMENT",
            "start_date": "2026-10-05",
            "end_date": "2026-10-07",
        },
    )
    assert res.status_code == 201, res.text
    res = person.client.put(
        "/api/v1/wellness/2026-10-06",
        json={"sleep_quality": 5, "fatigue": 3, "stress": 2, "soreness": 4,
              "note": "SENTINEL_WELLNESS"},
    )  # fmt: skip
    assert res.status_code == 200, res.text
    res = person.client.post(
        "/api/v1/soreness",
        json={"date": "2026-10-06", "region_id": "knee", "severity": 3, "kind": "soreness",
              "note": "SENTINEL_SORENESS"},
    )  # fmt: skip
    assert res.status_code == 201, res.text


def test_no_athlete_free_text_reaches_the_model(world: World, fake_coach: FakeLLMProvider) -> None:
    ana = berlin(world, "Anastasia")
    _seed_free_text(ana)
    post_batch(ana, recovery=[{"metric": "resting_hr", "date": "2026-10-10", "value": 52}])
    _opt_in(ana)
    client = fake_coach.set([GOOD])
    assert _ask(ana).status_code == 200
    (call,) = client.calls
    sent = call["system"] + call["user"]
    for sentinel in SENTINELS:
        assert sentinel not in sent, sentinel
    assert "Anastasia" not in sent and ana.email not in sent
    assert str(ana.athlete_id) not in sent and str(ana.user_id) not in sent
    # The pack did carry the structured data: the session, the match and the check-ins.
    for fact_id in ('"s1"', '"m1"', '"w2026-41.wellness"', '"w2026-41.soreness"', '"r.resting_hr"'):
        assert fact_id in call["user"], fact_id
    assert "Side-to-side groundstroke drill" in call["user"]  # KB name, not the athlete's words


def test_the_audit_row_and_logs_hold_no_text(
    world: World,
    fake_coach: FakeLLMProvider,
    session_factory: sessionmaker[Session],
    caplog: pytest.LogCaptureFixture,
) -> None:
    ana = berlin(world)
    create_session(ana, dt.date(2026, 10, 6))
    _opt_in(ana)
    question = "Which SENTINELQ session this week had the highest load?"
    fake_coach.set([BAD_CITATION, BAD_CITATION])
    with caplog.at_level(logging.DEBUG):
        assert _ask(ana, question).status_code == 200
        fake_coach.set([GOOD])
        assert _ask(ana, "SENTINELQ again").status_code == 200
        assert _ask(ana, "SENTINELQ my ankle hurts").status_code == 200
    columns = set(CoachQAAudit.__table__.c.keys())
    assert columns == {
        "id", "athlete_id", "status", "redirect_kind", "prompt_version", "model", "n_facts",
        "n_citations", "latency_ms", "attempts", "created_at", "updated_at",
    }  # fmt: skip
    for row in _audit_rows(session_factory):
        assert "SENTINELQ" not in repr([getattr(row, c) for c in columns])
        assert "summary" not in repr([getattr(row, c) for c in columns])
    assert "SENTINELQ" not in caplog.text
    assert "w1999" not in caplog.text  # model output / validation errors are never logged
    assert "cited summary" not in caplog.text


@pytest.mark.parametrize("question", ["", "   ", "x" * 301, "​​"])
def test_invalid_questions_are_422_without_echo(
    question: str, world: World, fake_coach: FakeLLMProvider
) -> None:
    ana = berlin(world)
    _opt_in(ana)
    client = fake_coach.set([])
    res = _ask(ana, question)
    assert res.status_code == 422
    if question.strip():
        assert question not in res.text
    for entry in res.json()["detail"]:
        assert set(entry) == {"loc", "msg", "type"}
    assert client.calls == []


# --- limit --------------------------------------------------------------------------------------


def test_daily_limit_per_athlete(
    world: World, fake_coach: FakeLLMProvider, settings_box: SettingsBox
) -> None:
    settings_box.update(coach_qa_daily_limit=2)
    ana = berlin(world)
    bo = berlin(world, "Bo")
    for person in (ana, bo):
        create_session(person, dt.date(2026, 10, 6))
        _opt_in(person)
    fake_coach.set([GOOD, GOOD, GOOD])
    assert _ask(ana).json()["remaining_today"] == 1
    assert _ask(ana).json()["remaining_today"] == 0
    res = _ask(ana)
    assert res.status_code == 429
    assert res.json()["detail"]["code"] == "coach_qa_limit"
    assert int(res.headers["Retry-After"]) == 12 * 3600  # until the next UTC day
    assert ana.client.get(STATUS).json()["remaining_today"] == 0
    assert _ask(bo).status_code == 200  # per athlete


def test_ask_requires_login(client: Any) -> None:
    assert client.post(ASK, json={"question": QUESTION}).status_code == 401
    assert client.get(STATUS).status_code == 401
    assert client.put(OPT_IN, json={"enabled": True}).status_code == 401


# --- the fact pack ----------------------------------------------------------------------------


def test_fact_pack_contents_follow_the_contract(
    world: World, session_factory: sessionmaker[Session], kb: Any
) -> None:
    ana = berlin(world)
    _seed_free_text(ana)
    create_session(ana, dt.date(2026, 9, 1))  # older than 28 days: no s-fact, still a week
    post_batch(
        ana,
        [batch_workout("w", dt.datetime(2026, 10, 6, 16, 0, tzinfo=dt.UTC))],
        [{"metric": "sleep_min", "date": "2026-10-10", "value": 452.5}],
    )
    with session_factory() as db:
        from app.db.models import Athlete

        athlete = db.get(Athlete, ana.athlete_id)
        assert athlete is not None
        pack = coach_facts.build_pack(db, athlete, kb, NOW)
    ids = [fact.id for fact in pack.facts]
    assert pack.athlete_first_name is None and pack.today == dt.date(2026, 10, 11)
    assert "w2026-36.load" in ids and "w2026-41.load" in ids and "w2026-41.regions" in ids
    assert [i for i in ids if i.startswith("s")] == ["s1"]
    assert [i for i in ids if i.startswith("m")] == ["m1"]
    assert "r.sleep_duration" in ids and "r.resting_hr" not in ids
    assert ids[-1] == "p.handedness" and "p.primary_sport" in ids
    by_id = pack.by_id()
    session = by_id["s1"]
    assert session.values["activities"] == "Side-to-side groundstroke drill"
    assert session.ref is not None and session.date == dt.date(2026, 10, 6)
    match = by_id["m1"]
    assert match.values == {"result": "won", "score": "6-4 6-3"}
    sleep = by_id["r.sleep_duration"]
    # to the nearest 15 minutes as displayed: 452.5 / 15 = 30.17 -> 30 x 15 = 450
    assert sleep.values["latest_min"] == 450
    assert sleep.source.value == "wearable"
    soreness = by_id["w2026-41.soreness"]
    assert soreness.values["most_logged_region"] == kb.body_regions["knee"].name
    assert all(fact.kind != "analysis" for fact in pack.facts)  # nothing shown yet
    dumped = pack.model_dump_json()
    for sentinel in SENTINELS:
        assert sentinel not in dumped


def test_week_load_fact_has_no_monotony_or_strain(
    world: World, session_factory: sessionmaker[Session], kb: Any
) -> None:
    """Owner decision 2026-12-04 (docs/research/medical-biomechanics-review.md 2.1, 7): the
    engine still computes monotony and strain, but they are not in the Ask Zamor fact pack."""
    ana = berlin(world)
    create_session(ana, dt.date(2026, 10, 5), duration=60, rpe=6)
    create_session(ana, dt.date(2026, 10, 7), duration=90, rpe=8)
    with session_factory() as db:
        from app.db.models import Athlete
        from app.services import load as load_service

        athlete = db.get(Athlete, ana.athlete_id)
        assert athlete is not None
        summary = load_service.weekly(db, athlete, dt.date(2026, 10, 5), kb)
        assert summary.monotony is not None and summary.strain is not None  # not vacuous
        pack = coach_facts.build_pack(db, athlete, kb, NOW)
    week = pack.by_id()[WEEK_LOAD]
    assert set(week.values) == {"total_load_au", "sessions", "days_logged"} | (
        set(week.values) & {"change_vs_previous_week_pct", "change_vs_4_week_average_pct"}
    )
    for fact in pack.facts:
        assert not {"monotony", "strain"} & set(fact.values)
    rendered = render_facts(pack).lower()
    assert "monotony" not in rendered and "strain" not in rendered


def test_display_rounding_is_half_up() -> None:
    assert coach_facts.display(452.5) == 453
    assert coach_facts.display(2.25, 1) == 2.3
    assert coach_facts.display(-12.5) == -13
    assert isinstance(coach_facts.display(4.0), int)
