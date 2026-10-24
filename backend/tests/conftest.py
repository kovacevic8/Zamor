"""Shared fixtures and helpers.

The test environment is fixed here, before any settings are read: SQLite in-memory, a fixed
JWT secret, the stub LLM provider, and Secure cookies (the test client uses an https base URL
so the browser-like cookie jar sends them back). The DATABASE_URL the process started with is
kept in `POSTGRES_URL_FROM_ENV` for the `postgres`-marked tests (`make test-db`).
"""

import os
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_llm_client
from app.core.config import get_settings
from app.core.rate_limit import RateLimiters
from app.db.session import build_engine, create_all, get_db
from app.knowledge.loader import load_knowledge_base
from app.knowledge.models import KnowledgeBase
from app.parser.client import FakeLLMClient

if TYPE_CHECKING:
    from app.core.email import InMemoryEmailSender

BACKEND_DIR = Path(__file__).resolve().parents[1]

POSTGRES_URL_FROM_ENV: str | None = os.environ.get("DATABASE_URL")
"""DATABASE_URL as given to the process (before the SQLite override below)."""

TEST_ENV: dict[str, str] = {
    "APP_ENV": "test",
    "JWT_SECRET": "test-secret-do-not-use-in-prod-0123456789",
    "DATABASE_URL": "sqlite+pysqlite:///:memory:",
    "COOKIE_SECURE": "true",
    "LLM_PROVIDER": "stub",
    "DB_AUTO_CREATE": "false",
    "TRUSTED_PROXY_IPS": "",  # the TestClient's peer host is the client unless a test says so
    "EMAIL_BACKEND": "memory",  # every app keeps its sent emails in `app.state.email_sender`
    "PASSWORD_RESET_MIN_RESPONSE_SECONDS": "0",  # timing floor tested explicitly
    "GRANT_CREATE_MIN_RESPONSE_SECONDS": "0",  # timing floor tested explicitly
}
os.environ.update(TEST_ENV)
get_settings.cache_clear()

DEFAULT_PASSWORD = "correct horse battery"
ADULT_DOB = "1996-05-05"


# --- knowledge base -------------------------------------------------------------------------


@pytest.fixture(scope="session")
def kb() -> KnowledgeBase:
    return load_knowledge_base()


# --- database -------------------------------------------------------------------------------


@pytest.fixture()
def engine() -> Iterator[Engine]:
    """A fresh, empty SQLite in-memory database per test."""
    engine = build_engine(TEST_ENV["DATABASE_URL"])
    create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine)


@pytest.fixture()
def db_session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """Direct DB access for assertions and for inserting rows the API cannot create yet."""
    with session_factory() as db:
        yield db


# --- app / clients --------------------------------------------------------------------------


@pytest.fixture()
def fastapi_app(session_factory: sessionmaker[Session]) -> FastAPI:
    from app.main import create_app

    application = create_app()

    def override_get_db() -> Iterator[Session]:
        with session_factory() as db:
            yield db

    application.dependency_overrides[get_db] = override_get_db
    return application


def make_client(application: FastAPI) -> TestClient:
    """https base URL so `Secure` cookies are stored and sent back by the client."""
    return TestClient(application, base_url="https://testserver")


@pytest.fixture()
def client(fastapi_app: FastAPI) -> Iterator[TestClient]:
    """Unauthenticated client (no cookie)."""
    with make_client(fastapi_app) as c:
        yield c


@pytest.fixture()
def auth_client(fastapi_app: FastAPI) -> Iterator[TestClient]:
    """A signed-up adult athlete (ana@example.com), logged in."""
    with make_client(fastapi_app) as c:
        res = signup(c, email="ana@example.com", display_name="Ana")
        assert res.status_code == 201, res.text
        yield c


@pytest.fixture()
def other_client(fastapi_app: FastAPI) -> Iterator[TestClient]:
    """A second, unrelated adult athlete (bo@example.com), logged in."""
    with make_client(fastapi_app) as c:
        res = signup(c, email="bo@example.com", display_name="Bo")
        assert res.status_code == 201, res.text
        yield c


# --- rate limiters (database-backed, app.core.rate_limit) -------------------------------------


class FakeClock:
    """A settable UTC clock for `DatabaseRateLimiter.replace(clock=...)`: rows are stamped with
    it and windows are measured against it."""

    def __init__(self, now: datetime | None = None) -> None:
        self.now = now if now is not None else datetime(2026, 10, 11, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


def rate_limiters(application: FastAPI) -> RateLimiters:
    """The app's limiters; a test swaps one with `limiters.login = limiters.login.replace(...)`.
    Every count lives in the test's database, so a fresh database is a fresh limiter."""
    limiters: RateLimiters = application.state.rate_limiters
    return limiters


# --- LLM client override --------------------------------------------------------------------


class FakeLLMProvider:
    """`get_llm_client` override serving a `FakeLLMClient` whose responses a test queues.

    `set(responses)` installs a fresh fake (returned, and also available as `.client`) so every
    parse call in a test starts with exactly the responses it queued and its own `calls` log.
    Nothing here touches the network.
    """

    def __init__(self) -> None:
        self.client = FakeLLMClient([])

    def __call__(self) -> FakeLLMClient:
        return self.client

    def set(self, responses: Sequence[dict[str, Any]]) -> FakeLLMClient:
        self.client = FakeLLMClient(list(responses))
        return self.client


@pytest.fixture()
def fake_llm(fastapi_app: FastAPI) -> FakeLLMProvider:
    """Route `POST /sessions/parse` to a `FakeLLMClient` (see `FakeLLMProvider.set`)."""
    provider = FakeLLMProvider()
    fastapi_app.dependency_overrides[get_llm_client] = provider
    return provider


# --- payload helpers ------------------------------------------------------------------------


def legal_versions() -> dict[str, str]:
    """The current `accepted_*_version` values signup needs (launch final, `app.core.legal`)."""
    from app.core.legal import load_legal_documents

    documents = load_legal_documents(get_settings())
    return {
        "accepted_terms_version": documents.terms.version,
        "accepted_privacy_version": documents.privacy.version,
    }


def signup_payload(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "email": "ana@example.com",
        "password": DEFAULT_PASSWORD,
        "display_name": "Ana",
        "date_of_birth": ADULT_DOB,
        "primary_sport": "tennis",
        "timezone": "UTC",
        **legal_versions(),
    }
    base.update(overrides)
    return base


def outbox(application: Any) -> "InMemoryEmailSender":
    """The app's in-memory email backend (`EMAIL_BACKEND=memory` in tests)."""
    from app.core.email import InMemoryEmailSender

    sender = application.state.email_sender
    assert isinstance(sender, InMemoryEmailSender)
    return sender


def link_token(link: str | None) -> str:
    """The token in an emailed link (`...#token=<token>`)."""
    assert link is not None and "#token=" in link, "not a token link"
    return link.split("#token=", 1)[1]


def last_token(application: Any, email: str, template: str) -> str:
    """The token of the newest `template` email sent to `email`."""
    sent = [m for m in outbox(application).to(email) if m.template == template]
    assert sent, f"no {template} email sent"
    return link_token(sent[-1].link)


def verify_email_of(client: TestClient, email: str) -> None:
    """Follow the newest verification link sent to `email` (no sign-in needed)."""
    token = last_token(client.app, email, "verify_email")
    res = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert res.status_code == 204, res.text


def signup(client: TestClient, *, verify: bool = True, **overrides: Any) -> Any:
    """`POST /auth/signup`; on 201 the account's email is then verified through its emailed link
    unless `verify=False` (launch final: sharing, invites and connections need it). Returns the
    signup response (whose `email_verified` is still false)."""
    payload = signup_payload(**overrides)
    res = client.post("/api/v1/auth/signup", json=payload)
    if verify and res.status_code == 201:
        verify_email_of(client, str(res.json()["user"]["email"]))
    return res


def athlete_id_of(client: TestClient) -> str:
    res = client.get("/api/v1/auth/me")
    assert res.status_code == 200, res.text
    return str(res.json()["athlete"]["id"])


def make_activity(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "name_raw": "side to side hitting",
        "canonical_id": "tennis_side_to_side_drill",
        "kind": "sport_drill",
        "duration_min": 5,
        "intensity": "high",
        "confidence": 0.8,
    }
    base.update(overrides)
    return base


def make_session(
    activities: list[dict[str, Any]] | None = None, **overrides: Any
) -> dict[str, Any]:
    base: dict[str, Any] = {
        "sport": "tennis",
        "activities": activities if activities is not None else [make_activity()],
        "overall_confidence": 0.8,
    }
    base.update(overrides)
    return base


def make_create_payload(
    activities: list[dict[str, Any]] | None = None,
    original_text: str = "45 min side to side hitting on hard court",
    parse_run_id: str | None = None,
    **session_overrides: Any,
) -> dict[str, Any]:
    return {
        "session": make_session(activities, **session_overrides),
        "original_text": original_text,
        "parse_run_id": parse_run_id,
    }


# --- API round-trip helpers (shared by the edge-case suites) ---------------------------------

SESSIONS_URL = "/api/v1/sessions"
PARSE_URL = "/api/v1/sessions/parse"
GOLD_PATH = BACKEND_DIR.parent / "evals" / "parser" / "gold.jsonl"


def load_gold_cases() -> list[dict[str, Any]]:
    """Every case in `evals/parser/gold.jsonl` (blank lines ignored)."""
    import json

    lines = GOLD_PATH.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def gold_case(case_id: str) -> dict[str, Any]:
    return next(c for c in load_gold_cases() if c["id"] == case_id)


def api_create_session(client: TestClient, **kwargs: Any) -> dict[str, Any]:
    """`POST /sessions` with `make_create_payload(**kwargs)`; asserts 201 and returns the body."""
    res = client.post(SESSIONS_URL, json=make_create_payload(**kwargs))
    assert res.status_code == 201, res.text
    body: dict[str, Any] = res.json()
    return body


def api_patch_activity(
    client: TestClient, session_id: str, position: int | str, body: dict[str, Any]
) -> Any:
    return client.patch(f"{SESSIONS_URL}/{session_id}/activities/{position}", json=body)


def api_parse(
    client: TestClient,
    fake_llm: FakeLLMProvider,
    text: str,
    responses: Sequence[dict[str, Any]],
    session_date: str | None = None,
) -> Any:
    """Queue `responses` on the fake LLM and call `POST /sessions/parse`."""
    fake_llm.set(responses)
    return client.post(PARSE_URL, json={"text": text, "session_date": session_date})


def seed_parse_run(
    db: Session,
    athlete_id: str,
    text: str,
    *,
    status: str = "success",
    errors: list[str] | None = None,
) -> str:
    """Insert a `parse_runs` row directly (for tests that need one without calling the parser)."""
    import uuid

    from app.db.models import ParseRun

    run = ParseRun(
        athlete_id=uuid.UUID(athlete_id),
        input_text=text,
        model="fake",
        prompt_version="1.0.0",
        kb_version="0.1.0",
        raw_output={"sport": "tennis", "echo": text},
        status=status,
        errors=errors,
        latency_ms=12,
        attempts=1,
    )
    db.add(run)
    db.commit()
    return str(run.id)


# --- load endpoints (Phase 2) ----------------------------------------------------------------

WEEKLY_URL = "/api/v1/load/weekly"
EXPLAIN_URL = "/api/v1/load/sessions"
RECOMPUTE_URL = "/api/v1/load/recompute"
KB_ACTIVITIES_URL = "/api/v1/kb/activities"


def api_weekly(client: TestClient, start: Any) -> Any:
    """`GET /load/weekly?start=...` (`start` as a `date` or an ISO string)."""
    return client.get(WEEKLY_URL, params={"start": str(start)})


def api_explain(client: TestClient, session_id: str) -> Any:
    return client.get(f"{EXPLAIN_URL}/{session_id}")


def api_recompute(client: TestClient, *, force: bool | None = None) -> Any:
    params = {} if force is None else {"force": "true" if force else "false"}
    return client.post(RECOMPUTE_URL, params=params)


def api_patch_session(client: TestClient, session_id: str, body: dict[str, Any]) -> Any:
    return client.patch(f"{SESSIONS_URL}/{session_id}", json=body)


def collect_keys(node: Any, keys: set[str]) -> None:
    """Every dict key anywhere inside a JSON value."""
    if isinstance(node, dict):
        for key, value in node.items():
            keys.add(str(key))
            collect_keys(value, keys)
    elif isinstance(node, list):
        for item in node:
            collect_keys(item, keys)


def collect_strings(node: Any, out: list[tuple[str, str]], path: str = "$") -> None:
    """Every string value anywhere inside a JSON value, with its path."""
    if isinstance(node, dict):
        for key, value in node.items():
            collect_strings(value, out, f"{path}.{key}")
    elif isinstance(node, list):
        for index, item in enumerate(node):
            collect_strings(item, out, f"{path}[{index}]")
    elif isinstance(node, str):
        out.append((path, node))


# --- Phase 3: vocabulary, wellness, soreness ------------------------------------------------

VOCABULARY_URL = "/api/v1/vocabulary"
WELLNESS_URL = "/api/v1/wellness"
SORENESS_URL = "/api/v1/soreness"


def api_upsert_vocabulary(client: TestClient, phrase: str, canonical_id: str) -> Any:
    return client.post(VOCABULARY_URL, json={"phrase": phrase, "canonical_id": canonical_id})


def make_wellness(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"sleep_quality": 5, "fatigue": 3, "stress": 2, "soreness": 4}
    base.update(overrides)
    return base


def api_put_wellness(client: TestClient, day: Any, **overrides: Any) -> Any:
    """`PUT /wellness/{day}` with `make_wellness(**overrides)` (`day` as a `date` or ISO)."""
    return client.put(f"{WELLNESS_URL}/{day}", json=make_wellness(**overrides))


def api_get_wellness(client: TestClient, start: Any, end: Any) -> Any:
    return client.get(WELLNESS_URL, params={"start": str(start), "end": str(end)})


def make_soreness(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "date": "2026-10-05",
        "region_id": "knee",
        "severity": 4,
        "kind": "soreness",
    }
    base.update(overrides)
    return base


def api_create_soreness(client: TestClient, **overrides: Any) -> Any:
    """`POST /soreness` with `make_soreness(**overrides)`."""
    body = make_soreness(**overrides)
    if "date" in body and not isinstance(body["date"], str):
        body["date"] = body["date"].isoformat()
    return client.post(SORENESS_URL, json=body)


def api_get_soreness(client: TestClient, start: Any, end: Any) -> Any:
    return client.get(SORENESS_URL, params={"start": str(start), "end": str(end)})


# --- Phase 3: weekly report ------------------------------------------------------------------

REPORTS_WEEKLY_URL = "/api/v1/reports/weekly"
REPORTS_REGENERATE_URL = "/api/v1/reports/weekly/regenerate"


@pytest.fixture()
def fake_narrator(fastapi_app: FastAPI) -> FakeLLMProvider:
    """Route the weekly-report narrator (`get_narrative_client`) to a `FakeLLMClient`.

    Without this fixture the reports use the configured provider (`stub` in tests).
    """
    from app.api.routes.reports import get_narrative_client

    provider = FakeLLMProvider()
    fastapi_app.dependency_overrides[get_narrative_client] = provider
    return provider


def api_weekly_report(client: TestClient, start: Any) -> Any:
    return client.get(REPORTS_WEEKLY_URL, params={"start": str(start)})


def api_regenerate_report(client: TestClient, start: Any) -> Any:
    return client.post(REPORTS_REGENERATE_URL, params={"start": str(start)})


# --- Phase 3 edge suites: one frozen clock ---------------------------------------------------

PHASE3_CLOCK_MODULES = (
    "app.services.auth",  # `today_in_timezone` default (signup's minor check)
    "app.services.parse",
    "app.services.wellness",
    "app.services.soreness",
    "app.services.reports",
)


def freeze_phase3_clock(monkeypatch: pytest.MonkeyPatch, now: Any) -> None:
    """Make every Phase 3 service read `now` as the current instant (no wall-clock reads).

    Sessions, JWTs and row timestamps keep the real clock, so "later-created" ordering and
    cookies behave as in production.
    """
    for module in PHASE3_CLOCK_MODULES:
        monkeypatch.setattr(f"{module}.utcnow", lambda: now)
