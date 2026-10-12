"""J6 adversarial tests: provider token handling (docs/INTEGRATIONS.md sections 3 "Token
refresh", 6 "Failures", 7; AC I-1, I-4).

Expired access tokens without a refresh token, a refresh response without a new refresh token,
a crash after the provider rotated the refresh token but before our commit, key rotation
(several keys, then the old key removed), odd `expires_in` values from the token endpoint, and
HTTP errors the client does not classify. No network: fake providers behind MockTransports.
"""

# ruff: noqa: F811  (shared fixtures are imported and requested by name, as in
# tests/test_connections_*.py, which pyproject.toml exempts the same way)

import datetime as dt
import json
from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.models import Athlete, ProviderConnection
from app.integrations.crypto import TokenCipher
from app.integrations.fake_whoop import FakeWhoop
from app.integrations.http import ProviderHttpClient
from app.integrations.registry import ProviderRegistry
from app.jobs.daily import run_daily
from app.services import connections as service
from tests.conftest import signup
from tests.whoop_helpers import (  # noqa: F401  (fixtures)
    CONNECTIONS,
    NOW,
    WHOOP_USER,
    MutableClock,
    clock,
    connect,
    event,
    fake_whoop,
    post_webhook,
    providers,
    whoop_connection,
)

Hook = Callable[[httpx2.Request], httpx2.Response | None]


def _rows(db: Session, model: Any) -> list[Any]:
    db.expire_all()
    return list(db.scalars(select(model)))


def intercept(registry: ProviderRegistry, fake: FakeWhoop, hook: Hook) -> None:
    """Route WHOOP calls through `hook` first (a response, or None for the fake)."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        out = hook(request)
        return out if out is not None else fake.handle(request)

    registry.whoop.http = ProviderHttpClient(
        timeout_seconds=5, transport=httpx2.MockTransport(handler), sleep=lambda _s: None
    )


@pytest.fixture()
def soft_client(fastapi_app: FastAPI) -> Iterator[TestClient]:
    """A signed-in athlete whose client returns 500s instead of raising them."""
    with TestClient(fastapi_app, base_url="https://testserver", raise_server_exceptions=False) as c:
        assert signup(c, email="cy@example.com", display_name="Cy").status_code == 201
        yield c


def _conn(db: Session) -> ProviderConnection:
    [conn] = _rows(db, ProviderConnection)
    return conn


# --- expiry and missing refresh tokens --------------------------------------------------------


def test_an_expired_access_token_without_a_refresh_token_is_an_auth_failure(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    conn = _conn(db_session)
    conn.refresh_token_enc = None
    conn.token_expires_at = NOW - dt.timedelta(seconds=1)
    db_session.commit()
    token_calls = fake_whoop.count("POST", "/oauth/oauth2/token")
    for attempt in range(1, 4):
        res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
        assert res.status_code in (409, 503), res.text
        conn = _conn(db_session)
        assert conn.auth_failures == attempt
    assert res.json()["detail"]["code"] == "reconnect_required"
    assert (conn.status, conn.last_error_code) == ("error", "reauthorize")
    assert fake_whoop.count("POST", "/oauth/oauth2/token") == token_calls  # nothing to send


def test_a_refresh_that_returns_no_new_refresh_token_keeps_the_stored_one(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    before = providers.cipher.decrypt(_conn(db_session).refresh_token_enc)

    def strip_refresh(request: httpx2.Request) -> httpx2.Response | None:
        if not request.url.path.endswith("/oauth/oauth2/token"):
            return None
        response = fake_whoop.handle(request)
        body = json.loads(response.content)
        body.pop("refresh_token", None)
        return httpx2.Response(response.status_code, json=body)

    intercept(providers, fake_whoop, strip_refresh)
    fake_whoop.expire_access_tokens()
    assert auth_client.post(f"{CONNECTIONS}/whoop/sync").status_code == 200
    conn = _conn(db_session)
    assert providers.cipher.decrypt(conn.refresh_token_enc) == before
    assert providers.cipher.decrypt(conn.access_token_enc).startswith("fake-access-")


@pytest.mark.parametrize("expires_in", [0, -3600, "3600", None, True, float("nan")])
def test_odd_but_bounded_expires_in_values_never_break_the_connect(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
    expires_in: Any,
) -> None:
    def patch(request: httpx2.Request) -> httpx2.Response | None:
        if not request.url.path.endswith("/oauth/oauth2/token"):
            return None
        response = fake_whoop.handle(request)
        body = json.loads(response.content)
        body["expires_in"] = expires_in
        raw = json.dumps(body, allow_nan=True).encode()
        return httpx2.Response(response.status_code, content=raw)

    intercept(providers, fake_whoop, patch)
    res = connect(auth_client, fake_whoop)
    assert res.status_code == 303
    assert res.headers["location"].startswith("/you/connections?")


@pytest.mark.parametrize("expires_in", [1e12, 1e20, 1e308])
def test_a_huge_expires_in_does_not_crash_the_callback(
    soft_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    expires_in: float,
) -> None:
    """Fixed in J6. `expires_in` is clamped to at most one year (`token_expiry`, both
    adapters), so an absurd value from a provider or proxy never overflows the expiry
    computation: the callback redirects as usual."""

    def patch(request: httpx2.Request) -> httpx2.Response | None:
        if not request.url.path.endswith("/oauth/oauth2/token"):
            return None
        response = fake_whoop.handle(request)
        body = json.loads(response.content)
        body["expires_in"] = expires_in
        return httpx2.Response(response.status_code, json=body)

    intercept(providers, fake_whoop, patch)
    res = connect(soft_client, fake_whoop)
    assert res.status_code == 303
    assert res.headers["location"].startswith("/you/connections?")


# --- a crash between the provider's rotation and our commit -----------------------------------


def test_a_crash_after_the_provider_rotated_the_refresh_token_ends_in_reauthorize(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    session_factory: sessionmaker[Session],
    db_session: Session,
) -> None:
    """WHOOP rotates the refresh token on every refresh. If the process dies after WHOOP
    answered but before the new tokens are committed, the stored refresh token is dead. That
    cannot be recovered without a reconnect; what must hold is that nothing half-written
    remains, the row lock is released, and the next calls end in `error` / `reauthorize`
    (the athlete is asked to reconnect) instead of crashing or looping."""
    connect(auth_client, fake_whoop)
    before = _conn(db_session)
    stored = (before.access_token_enc, before.refresh_token_enc)
    original = providers.whoop.refresh

    def refresh_then_crash(refresh_token: str, now: dt.datetime | None = None) -> Any:
        original(refresh_token, now=now)  # WHOOP rotated: the stored refresh token is now dead
        raise RuntimeError("process killed")

    providers.whoop.refresh = refresh_then_crash  # type: ignore[method-assign]
    fake_whoop.expire_access_tokens()
    with session_factory() as db:
        athlete = db.scalar(select(Athlete))
        assert athlete is not None
        with pytest.raises(RuntimeError):
            service.sync(
                db,
                athlete,
                "whoop",
                providers,
                get_settings(),
                auth_client.app.state.rate_limiters.connection_sync,  # type: ignore[attr-defined]
                NOW,
            )
    after = _conn(db_session)
    assert (after.access_token_enc, after.refresh_token_enc) == stored  # rolled back
    providers.whoop.refresh = original  # type: ignore[method-assign]

    codes = []
    for _ in range(3):
        res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
        assert res.status_code in (409, 503)
        codes.append(res.json()["detail"]["code"])
    assert codes[-1] == "reconnect_required"
    conn = whoop_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("error", "reauthorize")


# --- key rotation -----------------------------------------------------------------------------


def test_key_rotation_keeps_connections_readable_and_re_encrypts_on_refresh(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    old, new = Fernet.generate_key(), Fernet.generate_key()
    providers.cipher = TokenCipher([old])
    connect(auth_client, fake_whoop)

    providers.cipher = TokenCipher([new, old])  # rotation: new encrypts, both decrypt
    assert auth_client.post(f"{CONNECTIONS}/whoop/sync").status_code == 200
    fake_whoop.expire_access_tokens()  # forces a refresh, which re-encrypts with the new key
    assert auth_client.post(f"{CONNECTIONS}/whoop/sync").status_code == 200
    conn = _conn(db_session)
    only_new = TokenCipher([new])
    assert only_new.decrypt(conn.access_token_enc).startswith("fake-access-")
    assert only_new.decrypt(conn.refresh_token_enc).startswith("fake-refresh-")

    providers.cipher = only_new  # the old key retired
    assert auth_client.post(f"{CONNECTIONS}/whoop/sync").status_code == 200
    assert whoop_connection(auth_client)["status"] == "active"


def test_retiring_the_key_before_a_re_encryption_needs_a_reconnect_everywhere(
    client: TestClient,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    session_factory: sessionmaker[Session],
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    providers.cipher = TokenCipher([Fernet.generate_key()])
    calls = len(fake_whoop.calls)
    res = post_webhook(client, event("recovery.updated", "aa11bb22-cc33-4d44-8e55-ff6677889900"))
    assert res.status_code == 204
    conn = _conn(db_session)
    assert (conn.status, conn.last_error_code) == ("error", "token_unreadable")
    assert len(fake_whoop.calls) == calls  # no provider call with an unreadable token

    res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
    assert res.status_code == 409 and res.json()["detail"]["code"] == "reconnect_required"
    # Disconnect still works (no revoke possible) and a reconnect stores readable tokens.
    assert auth_client.delete(f"{CONNECTIONS}/whoop").status_code == 204
    assert _rows(db_session, ProviderConnection) == []
    assert connect(auth_client, fake_whoop).headers["location"].endswith("connected=whoop")
    assert run_daily(session_factory, clock=lambda: NOW, providers=providers) is not None
    assert whoop_connection(auth_client)["status"] == "active"


# --- HTTP errors the client does not classify -------------------------------------------------


def test_an_undecodable_provider_response_is_a_provider_error_not_a_500(
    soft_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
) -> None:
    """Fixed in J6. `ProviderHttpClient.request` maps every non-transport `httpx2.HTTPError`
    (e.g. `DecodingError` from a `Content-Encoding: gzip` header on a non-gzip body) to
    `ProviderResponseError`: the sync answers with a provider error and the failure is
    recorded on the connection."""
    connect(soft_client, fake_whoop)

    def bad_gzip(request: httpx2.Request) -> httpx2.Response | None:
        if "/v2/activity/workout" in request.url.path:
            return httpx2.Response(
                200, headers={"Content-Encoding": "gzip"}, content=b"definitely not gzip"
            )
        return None

    intercept(providers, fake_whoop, bad_gzip)
    res = soft_client.post(f"{CONNECTIONS}/whoop/sync")
    assert res.status_code in (409, 503), res.status_code
    assert whoop_connection(soft_client)["last_error_code"] in (
        "provider_unavailable",
        "invalid_response",
    )
