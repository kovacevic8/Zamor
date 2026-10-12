"""J6 adversarial tests: the OAuth connect flow of the WHOOP and Garmin integrations
(docs/INTEGRATIONS.md sections 3, 8, 12.1; AC I-1, I-4).

State fixation and replay, a callback carrying both a code and an error, PKCE verifier problems,
open redirects through `return_to`, the one-account-one-athlete rule (and what the refusal does
to the athlete who already holds the account), rate limits on start/sync, and fake mode outside
development/test. No network: fake provider servers behind MockTransports.
"""

# ruff: noqa: F811  (shared fixtures are imported and requested by name, as in
# tests/test_connections_*.py, which pyproject.toml exempts the same way)

import datetime as dt
from collections.abc import Iterator
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import OAuthState, ProviderConnection
from app.integrations.fake_garmin import FakeGarmin
from app.integrations.fake_whoop import FakeWhoop
from app.integrations.registry import ProviderRegistry
from tests import garmin_helpers as gh
from tests.conftest import rate_limiters, signup
from tests.garmin_helpers import GARMIN_USER, fake_garmin, garmin_registry  # noqa: F401
from tests.test_connections_units import fake_mode_client  # noqa: F401  (fixture)
from tests.whoop_helpers import (  # noqa: F401  (fixtures)
    CONNECTIONS,
    WHOOP_USER,
    MutableClock,
    callback,
    clock,
    connect,
    fake_whoop,
    providers,
    start,
    state_of,
    whoop_connection,
)


def _rows(db: Session, model: Any) -> list[Any]:
    db.expire_all()
    return list(db.scalars(select(model)))


@pytest.fixture()
def both(
    fastapi_app: FastAPI, fake_whoop: FakeWhoop, fake_garmin: FakeGarmin
) -> Iterator[ProviderRegistry]:
    """WHOOP and Garmin both enabled on their fakes."""
    registry = garmin_registry(fake_garmin, fake_whoop)
    fastapi_app.state.providers = registry
    yield registry
    registry.close()


# --- return_to: open redirects ----------------------------------------------------------------


@pytest.mark.parametrize(
    "return_to",
    [
        "//evil.example",
        "///evil.example",
        "/\\evil.example",
        "\\\\evil.example",
        "/%2F%2Fevil.example",
        "/%5Cevil.example",
        "https://evil.example",
        "HTTPS://evil.example/you",
        "http:evil.example",
        "javascript:alert(1)",
        "JaVaScRiPt:alert(1)",
        "/javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "/@evil.example",
        "/you/../../evil",
        "/.",
        "/you?next=//evil.example",
        "/you#//evil.example",
        "/you/connections\n",
        "/you/connections\r\nSet-Cookie: a=b",
        "/\tevil.example",
        "/ /evil.example",
        "　/evil.example",
        "/еvil",  # noqa: RUF001 (intentional look-alike) Cyrillic e
        "/you%2fconnections",
        "/" + "a" * 80,
        "",
        " /you/connections",
    ],
)
def test_start_refuses_every_return_to_that_is_not_a_plain_app_path(
    auth_client: TestClient,
    providers: ProviderRegistry,
    db_session: Session,
    return_to: str,
) -> None:
    res = start(auth_client, return_to=return_to)
    assert res.status_code == 422, return_to
    assert _rows(db_session, OAuthState) == []  # nothing was stored for a refused start


@pytest.mark.parametrize("return_to", [123, None, ["/you"], {"path": "/you"}, True])
def test_start_refuses_a_return_to_that_is_not_a_string(
    auth_client: TestClient, providers: ProviderRegistry, return_to: Any
) -> None:
    res = auth_client.post(f"{CONNECTIONS}/whoop/start", json={"return_to": return_to})
    assert res.status_code == 422


def test_start_refuses_unknown_body_fields(
    auth_client: TestClient, providers: ProviderRegistry
) -> None:
    res = auth_client.post(
        f"{CONNECTIONS}/whoop/start",
        json={"return_to": "/you", "redirect_uri": "https://evil.example/cb"},
    )
    assert res.status_code == 422


@pytest.mark.parametrize("return_to", ["/", "/today", "/you/connections", "/a-b_c/d1"])
def test_callback_redirects_only_to_the_validated_relative_path(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    return_to: str,
) -> None:
    res = start(auth_client, return_to=return_to)
    assert res.status_code == 200
    code = fake_whoop.issue_code(WHOOP_USER)
    out = callback(auth_client, code=code, state=state_of(res.json()["authorize_url"]))
    assert out.status_code == 303
    location = out.headers["location"]
    assert location == f"{return_to}?connected=whoop"
    assert location.startswith("/") and not location.startswith("//")
    assert out.headers["cache-control"] == "no-store"


def test_callback_error_and_code_values_are_never_reflected_into_the_redirect(
    auth_client: TestClient, providers: ProviderRegistry, clock: MutableClock
) -> None:
    res = start(auth_client)
    state = state_of(res.json()["authorize_url"])
    out = callback(
        auth_client,
        state=state,
        error="<script>alert(1)</script>\r\nLocation: https://evil.example",
        code="https://evil.example",
    )
    assert out.headers["location"] == "/you/connections?error=access_denied&provider=whoop"


# --- state fixation and replay ----------------------------------------------------------------


def test_callback_with_both_code_and_error_is_declined_without_an_exchange(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    res = start(auth_client)
    state = state_of(res.json()["authorize_url"])
    code = fake_whoop.issue_code(WHOOP_USER)
    out = callback(auth_client, code=code, state=state, error="access_denied")
    assert out.headers["location"] == "/you/connections?error=access_denied&provider=whoop"
    assert fake_whoop.count("POST", "/oauth/oauth2/token") == 0
    assert _rows(db_session, ProviderConnection) == []
    # The state was consumed by the declined callback: it cannot be replayed with the code.
    replay = callback(auth_client, code=code, state=state)
    assert replay.headers["location"] == "/you/connections?error=invalid_state&provider=whoop"
    assert fake_whoop.count("POST", "/oauth/oauth2/token") == 0


def test_state_replay_after_success_changes_nothing(
    auth_client: TestClient,
    other_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    res = start(auth_client)
    state = state_of(res.json()["authorize_url"])
    first = callback(auth_client, code=fake_whoop.issue_code(WHOOP_USER), state=state)
    assert first.headers["location"] == "/you/connections?connected=whoop"
    [conn] = _rows(db_session, ProviderConnection)
    tokens = (conn.access_token_enc, conn.refresh_token_enc)
    exchanges = fake_whoop.count("POST", "/oauth/oauth2/token")

    second_user = fake_whoop.add_user(55_555)
    for client in (auth_client, other_client):
        replay = callback(client, code=fake_whoop.issue_code(second_user.user_id), state=state)
        assert replay.headers["location"].endswith("error=invalid_state&provider=whoop")
    [conn] = _rows(db_session, ProviderConnection)
    assert (conn.access_token_enc, conn.refresh_token_enc) == tokens
    assert conn.external_user_id == str(WHOOP_USER)
    assert fake_whoop.count("POST", "/oauth/oauth2/token") == exchanges


def test_another_athletes_attempt_does_not_burn_the_owners_state(
    auth_client: TestClient,
    other_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
) -> None:
    """Login CSRF / fixation: Bo cannot finish Ana's flow (his own account would be tied to a
    state he did not start), and his attempt does not consume Ana's state either."""
    res = start(auth_client)
    state = state_of(res.json()["authorize_url"])
    bo = callback(other_client, code=fake_whoop.issue_code(WHOOP_USER), state=state)
    assert bo.headers["location"] == "/you/connections?error=invalid_state&provider=whoop"
    assert whoop_connection(other_client)["status"] == "not_connected"
    ana = callback(auth_client, code=fake_whoop.issue_code(WHOOP_USER), state=state)
    assert ana.headers["location"] == "/you/connections?connected=whoop"


def test_a_garmin_state_is_refused_on_the_whoop_callback_and_stays_usable(
    auth_client: TestClient,
    both: ProviderRegistry,
    fake_whoop: FakeWhoop,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
) -> None:
    res = gh.start(auth_client)
    query = gh.query_of(res.json()["authorize_url"])
    whoop = callback(auth_client, code=fake_whoop.issue_code(WHOOP_USER), state=query["state"])
    assert whoop.headers["location"] == "/you/connections?error=invalid_state&provider=whoop"
    assert fake_whoop.count("POST", "/oauth/oauth2/token") == 0
    code = fake_garmin.issue_code(GARMIN_USER, query["code_challenge"])
    garmin = gh.callback(auth_client, code=code, state=query["state"])
    assert garmin.headers["location"] == "/you/connections?connected=garmin"


@pytest.mark.parametrize(
    "state",
    ["", " ", "x" * 257, "étàt", "%00", "' OR 1=1 --"],
)
def test_odd_states_are_invalid_and_never_crash(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    state: str,
) -> None:
    out = callback(auth_client, code=fake_whoop.issue_code(WHOOP_USER), state=state)
    assert out.status_code == 303
    assert out.headers["location"] == "/you/connections?error=invalid_state&provider=whoop"
    assert fake_whoop.count("POST", "/oauth/oauth2/token") == 0


@pytest.mark.parametrize("code", [None, "", "c" * 2049])
def test_missing_empty_or_huge_codes_fail_without_an_exchange(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    code: str | None,
) -> None:
    res = start(auth_client)
    params = {"state": state_of(res.json()["authorize_url"])}
    if code is not None:
        params["code"] = code
    out = callback(auth_client, **params)
    assert out.headers["location"] == "/you/connections?error=exchange_failed&provider=whoop"
    assert fake_whoop.count("POST", "/oauth/oauth2/token") == 0


def test_a_state_expires_at_exactly_ten_minutes(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
) -> None:
    res = start(auth_client)
    state = state_of(res.json()["authorize_url"])
    clock.now += dt.timedelta(minutes=10)
    out = callback(auth_client, code=fake_whoop.issue_code(WHOOP_USER), state=state)
    assert out.headers["location"].endswith("error=invalid_state&provider=whoop")


# --- PKCE (Garmin) ----------------------------------------------------------------------------


def test_an_unreadable_stored_verifier_fails_without_calling_the_token_endpoint(
    auth_client: TestClient,
    both: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    res = gh.start(auth_client)
    query = gh.query_of(res.json()["authorize_url"])
    [row] = _rows(db_session, OAuthState)
    row.code_verifier_enc = "gAAAAA-not-a-fernet-token"
    db_session.commit()
    code = fake_garmin.issue_code(GARMIN_USER, query["code_challenge"])
    out = gh.callback(auth_client, code=code, state=query["state"])
    assert out.headers["location"] == "/you/connections?error=exchange_failed&provider=garmin"
    assert fake_garmin.count("POST", "/oauth/token") == 0
    assert _rows(db_session, ProviderConnection) == []


def test_a_missing_stored_verifier_fails_without_calling_the_token_endpoint(
    auth_client: TestClient,
    both: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    res = gh.start(auth_client)
    query = gh.query_of(res.json()["authorize_url"])
    [row] = _rows(db_session, OAuthState)
    row.code_verifier_enc = None
    db_session.commit()
    code = fake_garmin.issue_code(GARMIN_USER, query["code_challenge"])
    out = gh.callback(auth_client, code=code, state=query["state"])
    assert out.headers["location"] == "/you/connections?error=exchange_failed&provider=garmin"
    assert fake_garmin.count("POST", "/oauth/token") == 0


def test_a_code_issued_for_another_flows_challenge_is_refused(
    auth_client: TestClient,
    both: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    """An attacker's code (bound to the attacker's own challenge) injected into the victim's
    callback fails: the victim's verifier does not match the attacker's challenge."""
    victim = gh.query_of(gh.start(auth_client).json()["authorize_url"])
    attacker = gh.query_of(gh.start(auth_client).json()["authorize_url"])
    assert victim["code_challenge"] != attacker["code_challenge"]
    code = fake_garmin.issue_code(GARMIN_USER, attacker["code_challenge"])
    out = gh.callback(auth_client, code=code, state=victim["state"])
    assert out.headers["location"] == "/you/connections?error=exchange_failed&provider=garmin"
    assert _rows(db_session, ProviderConnection) == []


def test_every_start_has_its_own_verifier_and_state(
    auth_client: TestClient, both: ProviderRegistry, db_session: Session
) -> None:
    urls = [gh.start(auth_client).json()["authorize_url"] for _ in range(3)]
    queries = [gh.query_of(url) for url in urls]
    assert len({q["state"] for q in queries}) == 3
    assert len({q["code_challenge"] for q in queries}) == 3
    rows = _rows(db_session, OAuthState)
    verifiers = {both.cipher.decrypt(r.code_verifier_enc) for r in rows}
    assert len(verifiers) == 3
    for url in urls:
        for verifier in verifiers:
            assert verifier not in url  # only the S256 challenge leaves the server


# --- one provider account, one athlete --------------------------------------------------------


def test_account_in_use_refusal_does_not_revoke_the_owners_whoop_access(
    auth_client: TestClient,
    other_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
) -> None:
    """Fixed in J6. Bo connects the WHOOP account Ana already holds: refused with
    `account_in_use`, and Bo's new tokens are simply dropped, never revoked (a WHOOP
    revocation is account-wide and would end Ana's connection). Ana's connection keeps
    working."""
    connect(auth_client, fake_whoop)
    refused = connect(other_client, fake_whoop)
    assert refused.headers["location"] == "/you/connections?error=account_in_use&provider=whoop"
    assert WHOOP_USER not in fake_whoop.revoked
    res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
    assert res.status_code == 200, res.text
    assert whoop_connection(auth_client)["status"] == "active"


def test_account_in_use_refusal_does_not_deregister_the_owners_garmin_user(
    auth_client: TestClient,
    other_client: TestClient,
    both: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
) -> None:
    """Fixed in J6. Same as the WHOOP case: the refused second connect drops its tokens and
    does not call `DELETE /wellness-api/rest/user/registration`, so the owner's Garmin
    connection keeps working."""
    gh.connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    refused = gh.connect(other_client, fake_garmin, deliver=False)
    assert refused.headers["location"] == "/you/connections?error=account_in_use&provider=garmin"
    assert GARMIN_USER not in fake_garmin.deregistered
    res = auth_client.post(f"{CONNECTIONS}/garmin/sync")
    assert res.status_code == 200, res.text


def test_disconnecting_a_stale_row_does_not_deregister_another_athletes_live_account(
    auth_client: TestClient,
    other_client: TestClient,
    both: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    """Fixed in J6. Ana's Garmin row is `error` (`permissions_missing`), so the unique index
    lets Bo connect the same Garmin user. When Ana disconnects, `_revoke_quietly` skips the
    provider call because another athlete's connection to that account is `active`; Ana's row
    and tokens are deleted locally and Bo's connection keeps working."""
    gh.connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    withdrawn = {"userPermissionsChange": [{"userId": GARMIN_USER, "permissions": []}]}
    assert gh.post_notification(auth_client, withdrawn).status_code == 200
    assert gh.garmin_connection(auth_client)["status"] == "error"

    res = gh.connect(other_client, fake_garmin, deliver=False)
    assert res.headers["location"] == "/you/connections?connected=garmin"
    assert gh.garmin_connection(other_client)["status"] == "active"

    assert auth_client.delete(f"{CONNECTIONS}/garmin").status_code == 204
    assert GARMIN_USER not in fake_garmin.deregistered
    assert other_client.post(f"{CONNECTIONS}/garmin/sync").status_code == 200


def test_the_previous_holder_cannot_reconnect_while_another_athlete_holds_the_account(
    auth_client: TestClient,
    other_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    assert auth_client.delete(f"{CONNECTIONS}/whoop").status_code == 204
    assert connect(other_client, fake_whoop).headers["location"].endswith("connected=whoop")
    again = connect(auth_client, fake_whoop)
    assert again.headers["location"] == "/you/connections?error=account_in_use&provider=whoop"
    assert whoop_connection(auth_client)["status"] == "not_connected"
    [conn] = _rows(db_session, ProviderConnection)
    assert conn.status == "active"


# --- rate limits ------------------------------------------------------------------------------


def test_start_limit_is_per_user_across_providers_and_a_disabled_provider_costs_nothing(
    auth_client: TestClient,
    other_client: TestClient,
    both: ProviderRegistry,
    fastapi_app: FastAPI,
) -> None:
    limiters = rate_limiters(fastapi_app)
    limiters.connection_start = limiters.connection_start.replace(max_attempts=2)
    assert start(auth_client).status_code == 200
    assert gh.start(auth_client).status_code == 200
    res = start(auth_client)
    assert res.status_code == 429 and int(res.headers["retry-after"]) > 0
    assert gh.start(auth_client).status_code == 429
    assert start(other_client).status_code == 200  # another user has their own bucket


def test_a_disabled_provider_start_does_not_consume_the_limit(
    auth_client: TestClient, providers: ProviderRegistry, fastapi_app: FastAPI
) -> None:
    limiters = rate_limiters(fastapi_app)
    limiters.connection_start = limiters.connection_start.replace(max_attempts=1)
    for _ in range(3):
        res = gh.start(auth_client)  # Garmin is not configured in this registry
        assert res.status_code == 409 and res.json()["detail"]["code"] == "provider_disabled"
    assert start(auth_client).status_code == 200


def test_sync_limit_is_shared_by_both_providers_and_answers_429_with_retry_after(
    auth_client: TestClient,
    both: ProviderRegistry,
    fake_whoop: FakeWhoop,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    fastapi_app: FastAPI,
) -> None:
    connect(auth_client, fake_whoop)
    gh.connect(auth_client, fake_garmin)
    limiters = rate_limiters(fastapi_app)
    limiters.connection_sync = limiters.connection_sync.replace(max_attempts=2)
    assert auth_client.post(f"{CONNECTIONS}/whoop/sync").status_code == 200
    assert auth_client.post(f"{CONNECTIONS}/garmin/sync").status_code == 200
    calls = len(fake_whoop.calls)
    res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
    assert res.status_code == 429 and int(res.headers["retry-after"]) > 0
    assert res.json()["detail"]["code"] == "rate_limited"
    assert len(fake_whoop.calls) == calls  # refused before any provider call


# --- fake mode --------------------------------------------------------------------------------


@pytest.mark.parametrize("env", ["staging", "production"])
def test_fake_mode_is_refused_at_startup_in_deployed_environments(env: str) -> None:
    with pytest.raises(ValidationError, match="INTEGRATIONS_FAKE must be false"):
        Settings(app_env=env, integrations_fake=True)


def test_the_fake_consent_page_escapes_the_state(fake_mode_client: TestClient) -> None:
    client = fake_mode_client
    assert signup(client, email="xss@example.com").status_code == 201
    url = client.post(f"{CONNECTIONS}/whoop/start").json()["authorize_url"]
    query = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    query["state"] = "'><script>alert(1)</script><a href='"
    page = client.get(urlsplit(url).path, params=query)
    assert page.status_code == 200
    assert "<script>" not in page.text
    assert page.text.count("<a ") == 2  # only the Allow and Deny links
