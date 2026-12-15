"""Weekly narrative endpoints (Phase 3 T4, AC3.5 API side).

Every paragraph cites the athlete's own session ids of that week; unsafe text and invalid
citations become `SAFE_FALLBACK`; empty weeks and a missing narrator are `unavailable` (never
503); narratives are cached by an inputs hash and regenerated when the inputs change; manual
regeneration is limited to 3 per athlete per UTC day. Fake and stub clients only.
"""

import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_settings_dep
from app.core.config import get_settings
from app.core.rate_limit import AUTO_REGENERATE_PER_DAY, DatabaseDailyQuota
from app.db.models import WeeklyReport
from app.parser.client import LLMClientError, StubLLMClient
from app.parser.narrative import NARRATIVE_PROMPT_VERSION
from app.safety.language import SAFE_FALLBACK, find_violations
from app.schemas.reports import REPORT_LABEL
from app.services import reports as report_service
from tests.conftest import (
    REPORTS_REGENERATE_URL,
    REPORTS_WEEKLY_URL,
    FakeLLMProvider,
    api_create_session,
    api_patch_session,
    api_put_wellness,
    api_regenerate_report,
    api_weekly_report,
    athlete_id_of,
    make_activity,
    rate_limiters,
)

START = date(2026, 9, 28)  # a Monday, before the real "today" so wellness dates are valid
NOW = datetime(2026, 10, 1, 12, 0, tzinfo=UTC)
FOREIGN = uuid.UUID("99999999-9999-4999-8999-999999999999")


@pytest.fixture()
def fixed_now(monkeypatch: pytest.MonkeyPatch) -> datetime:
    monkeypatch.setattr("app.services.reports.utcnow", lambda: NOW)
    return NOW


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
    return [_save(client, START), _save(client, START + timedelta(days=2))]


def _draft(text: str, *ids: Any) -> dict[str, Any]:
    return {"paragraphs": [{"text": text, "session_ids": [str(i) for i in ids]}]}


def _rows(db: Session) -> list[WeeklyReport]:
    db.expire_all()
    return list(db.scalars(select(WeeklyReport)).all())


def _cited(body: dict[str, Any]) -> set[str]:
    return {sid for p in body["paragraphs"] for sid in p["session_ids"]}


# --- auth --------------------------------------------------------------------------------------


@pytest.mark.parametrize("method", ["get", "post"])
def test_reports_are_401_without_auth(client: TestClient, method: str) -> None:
    url = REPORTS_WEEKLY_URL if method == "get" else REPORTS_REGENERATE_URL
    res = getattr(client, method)(url, params={"start": START.isoformat()})
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "not_authenticated"


def test_unauthenticated_is_401_even_with_an_invalid_start(client: TestClient) -> None:
    assert client.get(REPORTS_WEEKLY_URL, params={"start": "nope"}).status_code == 401


@pytest.mark.parametrize("start", ["nope", "0001-01-01", "9999-12-31"])
def test_invalid_start_is_422(auth_client: TestClient, start: str) -> None:
    assert auth_client.get(REPORTS_WEEKLY_URL, params={"start": start}).status_code == 422
    assert auth_client.post(REPORTS_REGENERATE_URL, params={"start": start}).status_code == 422


# --- AC3.5 -------------------------------------------------------------------------------------


def test_stub_narrator_cites_only_this_weeks_sessions(
    auth_client: TestClient, db_session: Session, fixed_now: datetime
) -> None:
    ids = _week(auth_client)
    _save(auth_client, START - timedelta(days=1))  # previous week: never cited
    res = api_weekly_report(auth_client, START)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "ok" and body["model"] == "stub"
    assert body["week_start"] == START.isoformat()
    assert body["prompt_version"] == NARRATIVE_PROMPT_VERSION
    assert body["label"] == REPORT_LABEL == "Written by AI from your logged sessions and check-ins"
    assert body["generated_at"] is not None and body["errors"] == []
    assert body["paragraphs"]
    for paragraph in body["paragraphs"]:
        assert paragraph["session_ids"] and set(paragraph["session_ids"]) <= set(ids)
        assert find_violations(paragraph["text"]) == []
    assert _cited(body) == set(ids)
    [row] = _rows(db_session)
    assert row.status == "ok" and row.week_start == START
    assert str(row.athlete_id) == athlete_id_of(auth_client)


def test_unsafe_text_is_replaced_by_the_safe_fallback(
    auth_client: TestClient, fake_narrator: FakeLLMProvider, db_session: Session
) -> None:
    ids = _week(auth_client)
    unsafe = "Your knee is in the danger zone this week."
    fake_narrator.set([_draft(unsafe, ids[0])])
    body = api_weekly_report(auth_client, START).json()
    assert len(fake_narrator.client.calls) == 1  # no retry after a safety violation
    assert body["status"] == "fallback"
    assert body["paragraphs"] == [{"text": SAFE_FALLBACK, "session_ids": ids}]
    assert body["errors"] == ["paragraphs.0.text: safety:danger_zone"]
    assert "knee is in the" not in str(body)
    [row] = _rows(db_session)
    assert row.status == "fallback" and "knee is in the" not in str(row.content)


def test_foreign_citation_twice_falls_back(
    auth_client: TestClient, fake_narrator: FakeLLMProvider
) -> None:
    ids = _week(auth_client)
    bad = _draft("You logged two sessions this week.", FOREIGN)
    fake_narrator.set([bad, bad])
    body = api_weekly_report(auth_client, START).json()
    assert len(fake_narrator.client.calls) == 2
    assert body["status"] == "fallback"
    assert body["paragraphs"] == [{"text": SAFE_FALLBACK, "session_ids": ids}]
    assert body["errors"] == ["paragraphs.0.session_ids.0: citation"] * 2
    assert str(FOREIGN) not in str(body)


def test_citation_retry_can_succeed(
    auth_client: TestClient, fake_narrator: FakeLLMProvider
) -> None:
    ids = _week(auth_client)
    fake_narrator.set([_draft("Two sessions.", FOREIGN), _draft("Two sessions.", *ids)])
    body = api_weekly_report(auth_client, START).json()
    assert body["status"] == "ok"
    assert body["errors"] == ["paragraphs.0.session_ids.0: citation"]


def test_other_athletes_week_never_cites_foreign_sessions(
    auth_client: TestClient, other_client: TestClient, db_session: Session
) -> None:
    mine = set(_week(auth_client))
    theirs = set(_week(other_client))
    body = api_weekly_report(other_client, START).json()
    assert _cited(body) == theirs and not (_cited(body) & mine)
    body = api_weekly_report(auth_client, START).json()
    assert _cited(body) == mine


def test_tampered_cached_row_citing_a_foreign_session_is_guarded(
    auth_client: TestClient, other_client: TestClient, db_session: Session
) -> None:
    ids = _week(auth_client)
    [foreign] = [_save(other_client, START)]
    assert api_weekly_report(auth_client, START).json()["status"] == "ok"
    [row] = _rows(db_session)
    content = dict(row.content)
    content["paragraphs"] = [{"text": "A quiet week.", "session_ids": [foreign]}]
    row.content = content
    db_session.commit()
    body = api_weekly_report(auth_client, START).json()
    assert body["status"] == "fallback"
    assert body["paragraphs"] == [{"text": SAFE_FALLBACK, "session_ids": ids}]
    assert foreign not in str(body)


# --- empty week, missing narrator ------------------------------------------------------------


def test_empty_week_is_unavailable_without_a_call_or_a_row(
    auth_client: TestClient, fake_narrator: FakeLLMProvider, db_session: Session
) -> None:
    _save(auth_client, START - timedelta(days=1))  # previous week only
    fake_narrator.set([])
    for res in (api_weekly_report(auth_client, START), api_regenerate_report(auth_client, START)):
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["status"] == "unavailable" and body["paragraphs"] == []
        assert body["model"] is None and body["generated_at"] is None
    assert fake_narrator.client.calls == []
    assert _rows(db_session) == []


def test_anthropic_without_a_key_is_unavailable_not_503(
    fastapi_app: FastAPI, auth_client: TestClient, db_session: Session
) -> None:
    _week(auth_client)
    settings = get_settings().model_copy(
        update={"llm_provider": "anthropic", "anthropic_api_key": None}
    )
    fastapi_app.dependency_overrides[get_settings_dep] = lambda: settings
    res = api_weekly_report(auth_client, START)
    assert res.status_code == 200
    assert res.json()["status"] == "unavailable"
    assert _rows(db_session) == []


class _FailingClient:
    model = "broken"

    def model_for(self, use_fallback: bool) -> str:
        return self.model

    def complete_structured(self, **_: Any) -> dict[str, Any]:
        raise LLMClientError("provider returned 500")


def test_provider_failure_is_unavailable_and_stores_nothing(
    fastapi_app: FastAPI, auth_client: TestClient, db_session: Session
) -> None:
    from app.api.routes.reports import get_narrative_client

    _week(auth_client)
    fastapi_app.dependency_overrides[get_narrative_client] = _FailingClient
    res = api_weekly_report(auth_client, START)
    assert res.status_code == 200 and res.json()["status"] == "unavailable"
    assert _rows(db_session) == []


# --- caching -----------------------------------------------------------------------------------


def test_second_view_is_served_from_the_cache(
    auth_client: TestClient, fake_narrator: FakeLLMProvider, db_session: Session
) -> None:
    ids = _week(auth_client)
    fake_narrator.set([_draft("You logged two sessions.", *ids)])
    first = api_weekly_report(auth_client, START).json()
    second = api_weekly_report(auth_client, START).json()  # an empty fake would raise if called
    assert len(fake_narrator.client.calls) == 1
    assert first == second and second["status"] == "ok"
    assert len(_rows(db_session)) == 1


def test_changing_a_session_regenerates_the_narrative(
    auth_client: TestClient, fake_narrator: FakeLLMProvider, db_session: Session
) -> None:
    ids = _week(auth_client)
    fake_narrator.set([_draft("First version.", *ids), _draft("Second version.", *ids)])
    assert api_weekly_report(auth_client, START).json()["paragraphs"][0]["text"] == "First version."
    [row] = _rows(db_session)
    first_hash = row.inputs_hash
    assert api_patch_session(auth_client, ids[0], {"session_rpe": 9}).status_code == 200
    body = api_weekly_report(auth_client, START).json()
    assert body["paragraphs"][0]["text"] == "Second version."
    assert len(fake_narrator.client.calls) == 2
    [row] = _rows(db_session)
    assert row.inputs_hash != first_hash


def test_a_wellness_check_in_changes_the_inputs(
    auth_client: TestClient, fake_narrator: FakeLLMProvider
) -> None:
    ids = _week(auth_client)
    fake_narrator.set([_draft("One.", *ids), _draft("Two.", *ids)])
    api_weekly_report(auth_client, START)
    assert '"wellness": null' in fake_narrator.client.calls[0]["user"]
    assert api_put_wellness(auth_client, START, fatigue=6).status_code == 200
    assert api_weekly_report(auth_client, START).json()["paragraphs"][0]["text"] == "Two."
    assert '"fatigue": 6.0' in fake_narrator.client.calls[1]["user"]


def test_wellness_facts_are_week_means_and_vs_usual(
    auth_client: TestClient, db_session: Session, kb: Any
) -> None:
    from app.db.models import Athlete

    _week(auth_client)
    # Changed by the medical and biomechanics review (package H): a descriptor needs 14 logged
    # baseline days (it needed 3). 14 days before START: fatigue 2 (sleep 5, stress 2,
    # soreness 4 by default), so every standard deviation is 0.
    for offset in range(1, 15):
        assert (
            api_put_wellness(auth_client, START - timedelta(days=offset), fatigue=2).status_code
            == 200
        )
    api_put_wellness(auth_client, START, fatigue=5, sleep_quality=3)
    api_put_wellness(auth_client, START + timedelta(days=1), fatigue=6, sleep_quality=4)
    api_put_wellness(auth_client, START + timedelta(days=7), fatigue=1)  # next week: excluded
    athlete = db_session.get(Athlete, uuid.UUID(athlete_id_of(auth_client)))
    assert athlete is not None
    facts = report_service.build_facts(db_session, athlete, START, kb)
    assert facts is not None and facts.wellness is not None
    assert facts.wellness.days_logged == 2
    assert facts.wellness.means is not None and facts.wellness.means.fatigue == 5.5
    vs_usual = facts.wellness.vs_usual
    assert vs_usual is not None
    # fatigue: week mean 5.5 vs baseline 2.0 (+3.5) -> above
    assert vs_usual.fatigue == "above your usual"
    # sleep: week mean 3.5 vs baseline 5.0 (-1.5) -> below
    assert vs_usual.sleep_quality == "below your usual"
    # stress 2 and soreness 4 every day: no difference -> about
    assert vs_usual.stress == "about your usual"
    assert vs_usual.soreness == "about your usual"
    assert len(facts.sessions) == 2 and len(facts.top_regions) <= 5


def test_wellness_vs_usual_small_negative_difference_is_about_your_usual(
    auth_client: TestClient, db_session: Session, kb: Any
) -> None:
    from app.db.models import Athlete

    _week(auth_client)
    # Changed by the medical and biomechanics review (package H): the comparison is one
    # standard deviation of 14 or more baseline days, not +-0.5 of 3 or more.
    # baseline stress 5 on nine days and 4 on five -> mean 4.64, sample SD 0.50
    for offset in range(1, 15):
        res = api_put_wellness(
            auth_client, START - timedelta(days=offset), stress=5 if offset <= 9 else 4
        )
        assert res.status_code == 200
    # week stress 4, 5 -> mean 4.5: 4.5 - 4.64 = -0.14, inside one standard deviation
    api_put_wellness(auth_client, START, stress=4)
    api_put_wellness(auth_client, START + timedelta(days=1), stress=5)
    athlete = db_session.get(Athlete, uuid.UUID(athlete_id_of(auth_client)))
    assert athlete is not None
    facts = report_service.build_facts(db_session, athlete, START, kb)
    assert facts is not None and facts.wellness is not None
    assert facts.wellness.means is not None and facts.wellness.means.stress == 4.5
    assert facts.wellness.vs_usual is not None
    assert facts.wellness.vs_usual.stress == "about your usual"


def test_top_regions_never_include_a_region_dropped_to_zero(
    auth_client: TestClient, db_session: Session, kb: Any
) -> None:
    """A region loaded the previous week but not this one is in the weekly summary with
    total 0 (engine 0.3.0); it must never reach the narrative facts (safety should-fix)."""
    from app.db.models import Athlete
    from app.services import load as load_service

    def mobility(canonical_id: str) -> dict[str, Any]:
        return make_activity(
            name_raw=canonical_id, canonical_id=canonical_id, kind="mobility", duration_min=20
        )

    common = {"sport": "other", "duration_min": 30, "session_rpe": 3}
    api_create_session(
        auth_client,
        activities=[mobility("shoulder_band_routine")],
        session_date=(START - timedelta(days=3)).isoformat(),
        **common,
    )
    api_create_session(
        auth_client,
        activities=[mobility("general_mobility")],
        session_date=START.isoformat(),
        **common,
    )
    athlete = db_session.get(Athlete, uuid.UUID(athlete_id_of(auth_client)))
    assert athlete is not None
    summary = load_service.weekly(db_session, athlete, START, kb)
    dropped = {r.region_id for r in summary.regions if r.total == 0}
    assert {"shoulder", "upper_back"} <= dropped  # the scenario really has dropped regions

    facts = report_service.build_facts(db_session, athlete, START, kb)
    assert facts is not None
    assert facts.top_regions, "the week's loaded region is still reported"
    assert all(region.total > 0 for region in facts.top_regions)
    assert not dropped & {region.region_id for region in facts.top_regions}


# --- regeneration ------------------------------------------------------------------------------


def test_regenerate_forces_a_new_narrative_and_is_limited_to_3_a_day(
    auth_client: TestClient, fake_narrator: FakeLLMProvider, fixed_now: datetime
) -> None:
    ids = _week(auth_client)
    fake_narrator.set([_draft(f"Version {i}.", *ids) for i in range(4)])
    assert api_weekly_report(auth_client, START).json()["paragraphs"][0]["text"] == "Version 0."
    for i in range(1, 4):
        res = api_regenerate_report(auth_client, START)
        assert res.status_code == 200, res.text
        assert res.json()["paragraphs"][0]["text"] == f"Version {i}."
    res = api_regenerate_report(auth_client, START)
    assert res.status_code == 429
    assert res.json()["detail"]["code"] == "regenerate_limit"
    assert int(res.headers["Retry-After"]) == 12 * 3600  # until the next UTC midnight
    assert len(fake_narrator.client.calls) == 4
    # GET still serves the latest stored narrative
    assert api_weekly_report(auth_client, START).json()["paragraphs"][0]["text"] == "Version 3."


def test_regenerate_limit_is_per_athlete_and_resets_next_utc_day(
    auth_client: TestClient,
    other_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _week(auth_client)
    _week(other_client)
    monkeypatch.setattr("app.services.reports.utcnow", lambda: NOW)
    for _ in range(3):
        assert api_regenerate_report(auth_client, START).status_code == 200
    assert api_regenerate_report(auth_client, START).status_code == 429
    assert api_regenerate_report(other_client, START).status_code == 200
    monkeypatch.setattr("app.services.reports.utcnow", lambda: NOW + timedelta(days=1))
    assert api_regenerate_report(auth_client, START).status_code == 200


def test_provider_failure_does_not_count_against_the_regenerate_quota(
    fastapi_app: FastAPI, auth_client: TestClient, db_session: Session, fixed_now: datetime
) -> None:
    """Only a regeneration where the narrator returned counts (docs/API.md "Weekly report"):
    three provider failures leave all three regenerations; three successes then spend them."""
    from app.api.routes.reports import get_narrative_client

    _week(auth_client)
    fastapi_app.dependency_overrides[get_narrative_client] = _FailingClient
    for _ in range(3):
        res = api_regenerate_report(auth_client, START)
        assert res.status_code == 200, res.text
        assert res.json()["status"] == "unavailable"
    assert _rows(db_session) == []
    quota = rate_limiters(fastapi_app).narrative_regenerate
    assert quota.remaining(db_session, athlete_id_of(auth_client), NOW.date()) == 3

    del fastapi_app.dependency_overrides[get_narrative_client]  # back to the stub narrator
    for _ in range(3):
        res = api_regenerate_report(auth_client, START)
        assert res.status_code == 200, res.text
        assert res.json()["status"] in {"ok", "fallback"}
    res = api_regenerate_report(auth_client, START)
    assert res.status_code == 429
    assert res.json()["detail"]["code"] == "regenerate_limit"


def test_daily_quota_unit(
    db_session: Session,
) -> None:
    quota = DatabaseDailyQuota("unit", 2, pepper=b"unit-pepper")
    day = date(2026, 10, 1)
    assert quota.consume(db_session, "a", day) and quota.consume(db_session, "a", day)
    assert not quota.consume(db_session, "a", day) and quota.remaining(db_session, "a", day) == 0
    assert quota.remaining(db_session, "b", day) == 2
    quota.release(db_session, "a", day)  # a provider failure gives the reserved use back
    assert quota.remaining(db_session, "a", day) == 1
    quota.release(db_session, "b", day)  # nothing used: never goes above the limit
    assert quota.remaining(db_session, "b", day) == 2
    assert quota.remaining(db_session, "a", day + timedelta(days=1)) == 2
    with pytest.raises(ValueError):
        DatabaseDailyQuota("unit", 0, pepper=b"unit-pepper")


@pytest.mark.parametrize(
    ("error", "public"),
    [
        ("paragraphs.0.text: danger_zone: 'red zone'", "paragraphs.0.text: safety:danger_zone"),
        (f"paragraphs.1.session_ids.0: {FOREIGN} is not a session of this week",
         "paragraphs.1.session_ids.0: citation"),
        ("paragraphs: List should have at least 1 item", "paragraphs: validation"),
        ("<root>: model output was not a JSON object (got str)", "<root>: validation"),
        ("paragraphs.0.you have a tear: Extra inputs are not permitted", "<root>: validation"),
    ],
)  # fmt: skip
def test_public_errors_never_quote_model_text(error: str, public: str) -> None:
    assert report_service.public_error(error) == public


# --- logs and OpenAPI --------------------------------------------------------------------------


def test_logs_never_contain_narrative_text(
    auth_client: TestClient, fake_narrator: FakeLLMProvider, caplog: pytest.LogCaptureFixture
) -> None:
    ids = _week(auth_client)
    secret = "XYZZY quiet pickled week"
    fake_narrator.set([_draft(secret, *ids), _draft(secret, *ids)])
    with caplog.at_level(logging.DEBUG):
        api_weekly_report(auth_client, START)
        api_weekly_report(auth_client, START)
        api_regenerate_report(auth_client, START)
    assert any("weekly report" in r.getMessage() for r in caplog.records)
    assert secret not in caplog.text and "XYZZY" not in caplog.text


def test_openapi_documents_the_report_endpoints(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    ref = {"$ref": "#/components/schemas/WeeklyReportResponse"}
    error = {"$ref": "#/components/schemas/ErrorResponse"}
    get_op = spec["paths"][REPORTS_WEEKLY_URL]["get"]
    post_op = spec["paths"][REPORTS_REGENERATE_URL]["post"]
    for op, codes in ((get_op, ("401",)), (post_op, ("401", "429"))):
        assert op["responses"]["200"]["content"]["application/json"]["schema"] == ref
        for code in codes:
            assert op["responses"][code]["content"]["application/json"]["schema"] == error
        assert "422" in op["responses"]
        assert [p["name"] for p in op["parameters"]] == ["start"]
    schema = spec["components"]["schemas"]["WeeklyReportResponse"]
    assert schema["properties"]["status"]["enum"] == ["ok", "fallback", "unavailable"]
    assert schema["properties"]["stale"]["type"] == "boolean"
    assert schema["properties"]["stale"]["default"] is False
    assert {"week_start", "status", "paragraphs", "model", "prompt_version", "generated_at",
            "errors"} <= set(schema["required"])  # fmt: skip


# --- automatic rewrite budget and narrator failures --------------------------------------------


class _CrashingClient:
    model = "crashing"

    def model_for(self, use_fallback: bool) -> str:
        return self.model

    def complete_structured(self, **_: Any) -> dict[str, Any]:
        raise RuntimeError("unexpected narrator bug")


def _server_error_client(fastapi_app: FastAPI, auth_client: TestClient) -> TestClient:
    """Same athlete, but a 500 is returned as a response instead of re-raised in the test."""
    c = TestClient(fastapi_app, base_url="https://testserver", raise_server_exceptions=False)
    c.cookies = auth_client.cookies
    return c


def test_auto_rewrite_budget_defaults_to_10_a_day(fastapi_app: FastAPI) -> None:
    assert AUTO_REGENERATE_PER_DAY == 10
    with TestClient(fastapi_app):
        pass
    quota = rate_limiters(fastapi_app).narrative_auto
    assert quota.limit == 10


def test_auto_rewrites_of_a_stored_week_are_budgeted_then_served_stale(
    fastapi_app: FastAPI,
    auth_client: TestClient,
    fake_narrator: FakeLLMProvider,
    db_session: Session,
    fixed_now: datetime,
) -> None:
    ids = _week(auth_client)
    quota = rate_limiters(fastapi_app).narrative_auto.with_limit(2)
    rate_limiters(fastapi_app).narrative_auto = quota
    key = athlete_id_of(auth_client)
    fake_narrator.set([_draft(f"V{i}.", *ids) for i in range(3)])
    first = api_weekly_report(auth_client, START).json()
    assert first["paragraphs"][0]["text"] == "V0." and first["stale"] is False
    assert (
        quota.remaining(db_session, key, NOW.date()) == 2
    )  # the first narrative of a week is free
    for i in (1, 2):  # flip a check-in, view again: each rewrite spends one use
        assert api_put_wellness(auth_client, START, fatigue=i + 1).status_code == 200
        body = api_weekly_report(auth_client, START).json()
        assert body["paragraphs"][0]["text"] == f"V{i}." and body["stale"] is False
    assert quota.remaining(db_session, key, NOW.date()) == 0
    assert api_put_wellness(auth_client, START, fatigue=6).status_code == 200
    body = api_weekly_report(auth_client, START).json()
    assert body["stale"] is True and body["status"] == "ok"
    assert body["paragraphs"][0]["text"] == "V2." and body["model"] == "fake"
    assert len(fake_narrator.client.calls) == 3  # no model call when the budget is spent
    [row] = _rows(db_session)
    assert row.content["paragraphs"][0]["text"] == "V2."  # the stored row is untouched

    # Manual regeneration has its own quota and clears the staleness.
    fake_narrator.set([_draft("Manual.", *ids)])
    regenerated = api_regenerate_report(auth_client, START).json()
    assert regenerated["paragraphs"][0]["text"] == "Manual." and regenerated["stale"] is False
    again = api_weekly_report(auth_client, START).json()
    assert again["paragraphs"][0]["text"] == "Manual." and again["stale"] is False


def test_spent_auto_budget_does_not_block_the_first_narrative_of_another_week(
    fastapi_app: FastAPI,
    auth_client: TestClient,
    fake_narrator: FakeLLMProvider,
    fixed_now: datetime,
    db_session: Session,
) -> None:
    ids = _week(auth_client)
    quota = rate_limiters(fastapi_app).narrative_auto.with_limit(1)
    rate_limiters(fastapi_app).narrative_auto = quota
    key = athlete_id_of(auth_client)
    assert quota.consume(db_session, key, NOW.date())  # budget already spent today
    fake_narrator.set([_draft("Fresh.", *ids)])
    body = api_weekly_report(auth_client, START).json()
    assert body["paragraphs"][0]["text"] == "Fresh." and body["stale"] is False


def test_stale_narrative_is_still_guarded_against_the_current_week(
    fastapi_app: FastAPI,
    auth_client: TestClient,
    fake_narrator: FakeLLMProvider,
    fixed_now: datetime,
    db_session: Session,
) -> None:
    ids = _week(auth_client)
    quota = rate_limiters(fastapi_app).narrative_auto.with_limit(1)
    rate_limiters(fastapi_app).narrative_auto = quota
    fake_narrator.set([_draft("Both sessions.", *ids)])
    api_weekly_report(auth_client, START)
    assert quota.consume(db_session, athlete_id_of(auth_client), NOW.date())  # spend the budget
    assert auth_client.delete(f"/api/v1/sessions/{ids[1]}").status_code == 204
    body = api_weekly_report(auth_client, START).json()
    assert body["stale"] is True and body["status"] == "fallback"
    assert body["paragraphs"][0]["text"] == SAFE_FALLBACK
    assert _cited(body) == {ids[0]}  # never the deleted session
    assert len(fake_narrator.client.calls) == 1


def test_auto_rewrite_provider_failure_gives_the_use_back(
    fastapi_app: FastAPI,
    auth_client: TestClient,
    fake_narrator: FakeLLMProvider,
    fixed_now: datetime,
    db_session: Session,
) -> None:
    from app.api.routes.reports import get_narrative_client

    ids = _week(auth_client)
    quota = rate_limiters(fastapi_app).narrative_auto.with_limit(1)
    rate_limiters(fastapi_app).narrative_auto = quota
    key = athlete_id_of(auth_client)
    fake_narrator.set([_draft("One.", *ids)])
    api_weekly_report(auth_client, START)
    assert api_put_wellness(auth_client, START, fatigue=6).status_code == 200
    fastapi_app.dependency_overrides[get_narrative_client] = _FailingClient
    assert api_weekly_report(auth_client, START).json()["status"] == "unavailable"
    assert quota.remaining(db_session, key, NOW.date()) == 1
    fake_narrator.set([_draft("Two.", *ids)])
    fastapi_app.dependency_overrides[get_narrative_client] = fake_narrator
    body = api_weekly_report(auth_client, START).json()
    assert body["paragraphs"][0]["text"] == "Two." and body["stale"] is False
    assert quota.remaining(db_session, key, NOW.date()) == 0


def test_any_narrator_exception_on_regenerate_is_500_and_spends_nothing(
    fastapi_app: FastAPI, auth_client: TestClient, db_session: Session, fixed_now: datetime
) -> None:
    from app.api.routes.reports import get_narrative_client

    _week(auth_client)
    fastapi_app.dependency_overrides[get_narrative_client] = _CrashingClient
    with _server_error_client(fastapi_app, auth_client) as c:
        res = c.post(REPORTS_REGENERATE_URL, params={"start": START.isoformat()})
    assert res.status_code == 500
    quota = rate_limiters(fastapi_app).narrative_regenerate
    assert quota.remaining(db_session, athlete_id_of(auth_client), NOW.date()) == 3
    assert _rows(db_session) == []


def test_any_narrator_exception_on_auto_rewrite_is_500_and_spends_nothing(
    fastapi_app: FastAPI,
    auth_client: TestClient,
    fake_narrator: FakeLLMProvider,
    fixed_now: datetime,
    db_session: Session,
) -> None:
    from app.api.routes.reports import get_narrative_client

    ids = _week(auth_client)
    quota = rate_limiters(fastapi_app).narrative_auto.with_limit(2)
    rate_limiters(fastapi_app).narrative_auto = quota
    fake_narrator.set([_draft("One.", *ids)])
    api_weekly_report(auth_client, START)
    assert api_put_wellness(auth_client, START, fatigue=6).status_code == 200
    fastapi_app.dependency_overrides[get_narrative_client] = _CrashingClient
    with _server_error_client(fastapi_app, auth_client) as c:
        res = c.get(REPORTS_WEEKLY_URL, params={"start": START.isoformat()})
    assert res.status_code == 500
    assert quota.remaining(db_session, athlete_id_of(auth_client), NOW.date()) == 2


# --- total cap on narrative model calls --------------------------------------------------------


class _CountingStub:
    """The stub narrator, counting model calls."""

    model = "stub"

    def __init__(self) -> None:
        self.inner = StubLLMClient()
        self.calls = 0

    def model_for(self, use_fallback: bool) -> str:
        return self.model

    def complete_structured(self, **kwargs: Any) -> dict[str, Any]:
        self.calls += 1
        return self.inner.complete_structured(**kwargs)


def _counting_narrator(fastapi_app: FastAPI) -> _CountingStub:
    from app.api.routes.reports import get_narrative_client

    counter = _CountingStub()
    fastapi_app.dependency_overrides[get_narrative_client] = lambda: counter
    return counter


TOTAL = 20
"""`Settings.narrative_daily_limit` default (launch readiness R1: was a 30 constant)."""


def test_total_narrative_cap_defaults_to_20_a_day(fastapi_app: FastAPI) -> None:
    assert get_settings().narrative_daily_limit == TOTAL
    quota = rate_limiters(fastapi_app).narrative_total
    assert quota.limit == TOTAL


def test_varying_start_stops_calling_the_model_after_the_daily_total(
    fastapi_app: FastAPI,
    auth_client: TestClient,
    fixed_now: datetime,
    monkeypatch: pytest.MonkeyPatch,
    db_session: Session,
) -> None:
    for k in range(5):  # one session a week: every start START-34..START has a session
        _save(auth_client, START - timedelta(days=7 * k))
    counter = _counting_narrator(fastapi_app)
    statuses = []
    calls_after: list[int] = []
    for d in range(TOTAL + 5):
        body = api_weekly_report(auth_client, START - timedelta(days=d)).json()
        statuses.append(body["status"])
        calls_after.append(counter.calls)
    assert all(s in {"ok", "fallback"} for s in statuses[:TOTAL])
    assert statuses[TOTAL:] == ["unavailable"] * 5  # no stored row: unavailable, no model call
    assert calls_after[TOTAL:] == [calls_after[TOTAL - 1]] * 5
    total = rate_limiters(fastapi_app).narrative_total
    assert total.remaining(db_session, athlete_id_of(auth_client), NOW.date()) == 0
    # A stored week with unchanged inputs is still served from the cache.
    cached = api_weekly_report(auth_client, START).json()
    assert cached["status"] in {"ok", "fallback"} and cached["stale"] is False
    # A stored week whose inputs changed is served stale, without a model call.
    _save(auth_client, START + timedelta(days=1))
    stale = api_weekly_report(auth_client, START).json()
    assert stale["stale"] is True and counter.calls == calls_after[TOTAL - 1]
    # The next UTC day the budget is back.
    monkeypatch.setattr("app.services.reports.utcnow", lambda: NOW + timedelta(days=1))
    fresh = api_weekly_report(auth_client, START - timedelta(days=TOTAL + 4)).json()
    assert fresh["status"] in {"ok", "fallback"} and counter.calls > calls_after[TOTAL - 1]


def test_delete_and_re_add_checkin_loop_stops_calling_the_model_after_the_daily_total(
    fastapi_app: FastAPI, auth_client: TestClient, db_session: Session, fixed_now: datetime
) -> None:
    _week(auth_client)
    counter = _counting_narrator(fastapi_app)
    key = athlete_id_of(auth_client)
    statuses = []
    for i in range(TOTAL + 1):
        assert api_put_wellness(auth_client, START, fatigue=1 + i % 7).status_code == 200
        statuses.append(api_weekly_report(auth_client, START).json()["status"])
        assert auth_client.delete(f"/api/v1/wellness/{START}").status_code == 204
    assert all(s in {"ok", "fallback"} for s in statuses[:TOTAL])
    assert statuses[TOTAL] == "unavailable"  # the row went with the check-in: nothing to serve
    calls = counter.calls
    assert api_weekly_report(auth_client, START).json()["status"] == "unavailable"
    assert counter.calls == calls
    auto = rate_limiters(fastapi_app).narrative_auto
    assert (
        auto.remaining(db_session, key, NOW.date()) == 10
    )  # every one of them was a "first" narrative
    assert _rows(db_session) == []


def test_regenerate_draws_on_the_total_and_still_429s_at_3(
    fastapi_app: FastAPI,
    auth_client: TestClient,
    fixed_now: datetime,
    db_session: Session,
) -> None:
    _week(auth_client)
    key = athlete_id_of(auth_client)
    total = rate_limiters(fastapi_app).narrative_total
    assert api_weekly_report(auth_client, START).json()["status"] in {"ok", "fallback"}
    for _ in range(3):
        assert api_regenerate_report(auth_client, START).status_code == 200
    res = api_regenerate_report(auth_client, START)
    assert res.status_code == 429 and res.json()["detail"]["code"] == "regenerate_limit"
    assert total.remaining(db_session, key, NOW.date()) == TOTAL - 4


def test_spent_total_cap_on_regenerate_serves_the_stored_row_without_counting(
    fastapi_app: FastAPI,
    auth_client: TestClient,
    fixed_now: datetime,
    db_session: Session,
) -> None:
    _week(auth_client)
    counter = _counting_narrator(fastapi_app)
    key = athlete_id_of(auth_client)
    total = rate_limiters(fastapi_app).narrative_total.with_limit(1)
    rate_limiters(fastapi_app).narrative_total = total
    first = api_weekly_report(auth_client, START).json()
    calls = counter.calls
    same = api_regenerate_report(auth_client, START)
    assert same.status_code == 200
    assert same.json()["paragraphs"] == first["paragraphs"] and same.json()["stale"] is False
    assert api_put_wellness(auth_client, START, fatigue=6).status_code == 200
    stale = api_regenerate_report(auth_client, START).json()
    assert stale["stale"] is True and stale["paragraphs"] == first["paragraphs"]
    assert counter.calls == calls
    regen = rate_limiters(fastapi_app).narrative_regenerate
    assert regen.remaining(db_session, key, NOW.date()) == 3  # refused by the total: not counted
    # Another week without a stored row: unavailable.
    _save(auth_client, START + timedelta(days=14))
    other = api_regenerate_report(auth_client, START + timedelta(days=14)).json()
    assert other["status"] == "unavailable" and counter.calls == calls


def test_provider_failure_releases_both_reservations(
    fastapi_app: FastAPI,
    auth_client: TestClient,
    fake_narrator: FakeLLMProvider,
    fixed_now: datetime,
    db_session: Session,
) -> None:
    from app.api.routes.reports import get_narrative_client

    ids = _week(auth_client)
    key = athlete_id_of(auth_client)
    total = rate_limiters(fastapi_app).narrative_total
    regen = rate_limiters(fastapi_app).narrative_regenerate
    auto = rate_limiters(fastapi_app).narrative_auto
    fastapi_app.dependency_overrides[get_narrative_client] = _FailingClient
    assert api_weekly_report(auth_client, START).json()["status"] == "unavailable"  # first
    assert api_regenerate_report(auth_client, START).json()["status"] == "unavailable"  # manual
    assert total.remaining(db_session, key, NOW.date()) == TOTAL
    assert regen.remaining(db_session, key, NOW.date()) == 3
    fake_narrator.set([_draft("One.", *ids)])
    fastapi_app.dependency_overrides[get_narrative_client] = fake_narrator
    api_weekly_report(auth_client, START)
    assert total.remaining(db_session, key, NOW.date()) == TOTAL - 1
    assert api_put_wellness(auth_client, START, fatigue=6).status_code == 200
    fastapi_app.dependency_overrides[get_narrative_client] = _FailingClient
    assert api_weekly_report(auth_client, START).json()["status"] == "unavailable"  # automatic
    assert total.remaining(db_session, key, NOW.date()) == TOTAL - 1
    assert auto.remaining(db_session, key, NOW.date()) == 10
