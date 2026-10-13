"""Client IP resolution for the login rate limiter (docs/API.md "POST /auth/login").

`get_client_ip` decides which address the login limiter buckets by. In the documented topology
(browser -> Next.js server -> rewrite -> backend) every request arrives from the Next.js server's
address, so the peer address alone would put every athlete in one bucket: one attacker's
failures would lock everyone out. The TestClient's peer host is "testclient"; listing it in
`trusted_proxy_ips` makes the app honour `X-Forwarded-For` as it would behind an appending
reverse proxy (the Next.js rewrite alone does not append; see docs/API.md "Trusted proxies").
Clocks are frozen; no test depends on the wall clock.
"""

import logging
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_settings_dep
from app.core.config import Settings, get_settings
from app.core.rate_limit import DatabaseRateLimiter
from app.main import create_app
from tests.conftest import DEFAULT_PASSWORD, FakeClock, make_client, rate_limiters, signup

LOGIN = "/api/v1/auth/login"
LOGOUT = "/api/v1/auth/logout"
PROXY = "testclient"  # the TestClient's peer host


def _settings(**overrides: Any) -> Settings:
    return get_settings().model_copy(update=overrides)


def _request(peer: str | None, *forwarded: str) -> Request:
    """A bare request with the given peer host and zero or more `X-Forwarded-For` lines."""
    scope: dict[str, Any] = {
        "type": "http",
        "method": "POST",
        "path": LOGIN,
        "query_string": b"",
        "headers": [(b"x-forwarded-for", value.encode()) for value in forwarded],
    }
    if peer is not None:
        scope["client"] = (peer, 40000)
    return Request(scope)


# --- get_client_ip -----------------------------------------------------------------------------


def test_without_trusted_proxies_the_peer_is_the_client_and_the_header_is_ignored() -> None:
    settings = _settings(trusted_proxy_ips=[])
    assert get_client_ip(_request("203.0.113.9"), settings) == "203.0.113.9"
    assert get_client_ip(_request("203.0.113.9", "10.0.0.1"), settings) == "203.0.113.9"


def test_untrusted_peer_cannot_spoof_via_the_header() -> None:
    settings = _settings(trusted_proxy_ips=["127.0.0.1", "::1"])
    assert get_client_ip(_request("203.0.113.9", "10.0.0.1"), settings) == "203.0.113.9"


@pytest.mark.parametrize(
    ("forwarded", "expected"),
    [
        (("1.1.1.1, 2.2.2.2",), "2.2.2.2"),
        (("1.1.1.1,2.2.2.2",), "2.2.2.2"),
        (("1.1.1.1, 2.2.2.2, ",), "2.2.2.2"),  # a trailing empty entry is skipped
        (("  10.0.0.7  ",), "10.0.0.7"),
        (("1.1.1.1", "2.2.2.2"), "2.2.2.2"),  # two header lines: the last line's last entry
    ],
)
def test_trusted_proxy_uses_the_rightmost_forwarded_entry(
    forwarded: tuple[str, ...], expected: str
) -> None:
    """The rightmost entry is the address the trusted proxy itself saw; everything to its left
    was supplied by the client and is never used."""
    settings = _settings(trusted_proxy_ips=["127.0.0.1"])
    assert get_client_ip(_request("127.0.0.1", *forwarded), settings) == expected


def test_trusted_proxy_without_a_usable_header_is_unknown() -> None:
    settings = _settings(trusted_proxy_ips=["127.0.0.1"])
    assert get_client_ip(_request("127.0.0.1"), settings) is None
    assert get_client_ip(_request("127.0.0.1", ""), settings) is None
    assert get_client_ip(_request("127.0.0.1", " , "), settings) is None


@pytest.mark.parametrize(
    "forwarded",
    [
        ("garbage",),
        ("1.1.1.1, not-an-ip",),  # only the rightmost entry counts, and it is not an IP
        ("10.0.0.1:8080",),  # host:port is not an address either
        ("[::1]",),
        ("1.1.1.1", "not-an-ip"),  # last header line, last entry
    ],
)
def test_trusted_proxy_with_a_non_ip_forwarded_entry_is_unknown(
    forwarded: tuple[str, ...],
) -> None:
    """A forwarded entry that is not a valid IP address never becomes a bucket key: the result
    is None and the login service applies the per-email bucket alone."""
    settings = _settings(trusted_proxy_ips=["127.0.0.1"])
    assert get_client_ip(_request("127.0.0.1", *forwarded), settings) is None


def test_missing_peer_is_unknown() -> None:
    assert get_client_ip(_request(None, "10.0.0.1"), _settings(trusted_proxy_ips=[])) is None


# --- get_client_ip: canonical addresses (dual-stack binds, IPv4-mapped IPv6) -------------------


def test_ipv4_mapped_peer_matches_an_ipv4_trusted_proxy() -> None:
    """A dual-stack `::` bind reports an IPv4 peer as `::ffff:a.b.c.d`; `TRUSTED_PROXY_IPS=
    127.0.0.1` still matches it, so the header is honoured."""
    settings = _settings(trusted_proxy_ips=["127.0.0.1"])
    assert get_client_ip(_request("::ffff:127.0.0.1", "10.0.0.1"), settings) == "10.0.0.1"


def test_ipv4_mapped_trusted_entry_matches_an_ipv4_peer() -> None:
    settings = _settings(trusted_proxy_ips=["::ffff:127.0.0.1"])
    assert get_client_ip(_request("127.0.0.1", "10.0.0.1"), settings) == "10.0.0.1"


@pytest.mark.parametrize(
    ("forwarded", "expected"),
    [
        ("::ffff:9.9.9.9", "9.9.9.9"),
        ("2001:0DB8:0000:0000:0000:0000:0000:0001", "2001:db8::1"),  # one form per address
        ("::FFFF:203.0.113.9", "203.0.113.9"),
    ],
)
def test_forwarded_entry_is_returned_in_canonical_form(forwarded: str, expected: str) -> None:
    """One client, one bucket: every spelling of an address maps to the same key."""
    settings = _settings(trusted_proxy_ips=["127.0.0.1"])
    assert get_client_ip(_request("127.0.0.1", forwarded), settings) == expected


def test_untrusted_peer_is_returned_in_canonical_form() -> None:
    settings = _settings(trusted_proxy_ips=["127.0.0.1"])
    assert get_client_ip(_request("::ffff:203.0.113.9", "10.0.0.1"), settings) == "203.0.113.9"
    assert get_client_ip(_request("203.0.113.9", "10.0.0.1"), settings) == "203.0.113.9"
    assert get_client_ip(_request("2001:DB8::1"), settings) == "2001:db8::1"


def test_non_ip_peer_is_returned_unchanged_and_can_still_be_trusted() -> None:
    """The TestClient's peer host is "testclient": not an address, but still the bucket key
    when untrusted and still matchable in `trusted_proxy_ips`."""
    assert get_client_ip(_request(PROXY, "10.0.0.1"), _settings(trusted_proxy_ips=[])) == PROXY
    trusted = _settings(trusted_proxy_ips=[PROXY])
    assert get_client_ip(_request(PROXY, "10.0.0.1"), trusted) == "10.0.0.1"


# --- settings parsing ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("127.0.0.1, ::1", ["127.0.0.1", "::1"]),
        ("127.0.0.1,::1", ["127.0.0.1", "::1"]),
        ('["10.0.0.1"]', ["10.0.0.1"]),
        ('["10.0.0.1", " 10.0.0.2 "]', ["10.0.0.1", "10.0.0.2"]),
        ("", []),
        ("   ", []),
        (" , ", []),
    ],
)
def test_trusted_proxy_ips_env_parsing(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: list[str]
) -> None:
    monkeypatch.setenv("TRUSTED_PROXY_IPS", raw)
    assert Settings(_env_file=None).trusted_proxy_ips == expected  # type: ignore[call-arg]


def test_trusted_proxy_ips_default_is_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TRUSTED_PROXY_IPS", raising=False)
    assert Settings(_env_file=None).trusted_proxy_ips == []  # type: ignore[call-arg]


# --- login-level: independent buckets behind the rewrite ---------------------------------------


@pytest.fixture()
def limited_app(fastapi_app: FastAPI) -> Iterator[tuple[FastAPI, DatabaseRateLimiter]]:
    """An app with a 3-attempt limiter, a frozen clock and one signed-up athlete (ana)."""
    limiters = rate_limiters(fastapi_app)
    limiter = limiters.login.replace(max_attempts=3, window_seconds=60, clock=FakeClock())
    limiters.login = limiter
    with make_client(fastapi_app) as c:
        assert signup(c).status_code == 201
    yield fastapi_app, limiter


@contextmanager
def _trusting(app: FastAPI, *proxies: str) -> Iterator[None]:
    """Serve settings whose `trusted_proxy_ips` is exactly `proxies` (whatever the environment
    says) inside the block, and remove the override on the way out."""
    app.dependency_overrides[get_settings_dep] = lambda: _settings(trusted_proxy_ips=list(proxies))
    try:
        yield
    finally:
        del app.dependency_overrides[get_settings_dep]


def _login(
    client: TestClient, email: str, password: str = "wrong", forwarded: str | None = None
) -> Any:
    headers = {"X-Forwarded-For": forwarded} if forwarded is not None else {}
    return client.post(LOGIN, json={"email": email, "password": password}, headers=headers)


def test_forwarded_addresses_get_independent_buckets_behind_a_trusted_proxy(
    limited_app: tuple[FastAPI, DatabaseRateLimiter],
    db_session: Session,
) -> None:
    app, limiter = limited_app
    with _trusting(app, PROXY), make_client(app) as client:
        for i in range(3):
            res = _login(client, f"guess{i}@example.com", forwarded="10.0.0.1")
            assert res.status_code == 401
        # 10.0.0.1 is blocked, even with the right password for an unrelated account...
        blocked = _login(client, "ana@example.com", DEFAULT_PASSWORD, forwarded="10.0.0.1")
        assert blocked.status_code == 429
        assert blocked.json()["detail"]["code"] == "rate_limited"
        # ...while another client behind the same proxy is not.
        ok = _login(client, "ana@example.com", DEFAULT_PASSWORD, forwarded="10.0.0.2")
        assert ok.status_code == 200
    assert get_settings_dep not in app.dependency_overrides
    assert limiter.check(db_session, "ip:10.0.0.1") is not None
    assert limiter.check(db_session, "ip:10.0.0.2") is None
    assert (
        limiter.check(db_session, f"ip:{PROXY}") is None
    )  # the proxy's own address is never a bucket


def test_rightmost_forwarded_entry_is_the_bucket_behind_a_trusted_proxy(
    limited_app: tuple[FastAPI, DatabaseRateLimiter],
    db_session: Session,
) -> None:
    app, limiter = limited_app
    with _trusting(app, PROXY), make_client(app) as client:
        for i in range(3):
            res = _login(client, f"guess{i}@example.com", forwarded="1.1.1.1, 2.2.2.2")
            assert res.status_code == 401
        assert limiter.check(db_session, "ip:2.2.2.2") is not None
        assert limiter.check(db_session, "ip:1.1.1.1") is None
        # A client-supplied entry on the left buys nothing: the proxy's own entry decides.
        blocked = _login(client, "ana@example.com", DEFAULT_PASSWORD, forwarded="9.9.9.9, 2.2.2.2")
        assert blocked.status_code == 429
        ok = _login(client, "ana@example.com", DEFAULT_PASSWORD, forwarded="2.2.2.2, 1.1.1.1")
        assert ok.status_code == 200


def test_header_is_ignored_when_the_peer_is_not_a_trusted_proxy(
    limited_app: tuple[FastAPI, DatabaseRateLimiter],
    db_session: Session,
) -> None:
    """No trusted proxies: the peer host is the bucket and `X-Forwarded-For` cannot split it."""
    app, limiter = limited_app
    with _trusting(app), make_client(app) as client:  # explicitly none, whatever the env says
        for i in range(3):
            res = _login(client, f"guess{i}@example.com", forwarded=f"10.0.0.{i}")
            assert res.status_code == 401
        blocked = _login(client, "ana@example.com", DEFAULT_PASSWORD, forwarded="10.0.0.99")
        assert blocked.status_code == 429
    assert limiter.check(db_session, f"ip:{PROXY}") is not None
    for i in range(3):
        assert limiter.check(db_session, f"ip:10.0.0.{i}") is None


def test_trusted_proxy_without_the_header_applies_only_the_email_bucket(
    fastapi_app: FastAPI,
    db_session: Session,
) -> None:
    """A trusted proxy that does not forward the client address leaves the IP unknown. There is
    no shared "unknown" bucket: 11 failures across 11 emails (more than the 10-attempt limit)
    do not lock out an unrelated 12th email, while the per-email limit still applies."""
    limiters = rate_limiters(fastapi_app)
    limiter = limiters.login.replace(max_attempts=10, window_seconds=60, clock=FakeClock())
    limiters.login = limiter
    with _trusting(fastapi_app, PROXY), make_client(fastapi_app) as client:
        assert signup(client).status_code == 201
        client.post(LOGOUT)
        for i in range(11):
            assert _login(client, f"guess{i}@example.com").status_code == 401
        assert _login(client, "ana@example.com", DEFAULT_PASSWORD).status_code == 200
        client.post(LOGOUT)
        for _ in range(10):
            assert _login(client, "bo@example.com").status_code == 401
        blocked = _login(client, "bo@example.com")
        assert blocked.status_code == 429
        assert blocked.headers["retry-after"].isdigit()
    for key in (f"ip:{PROXY}", "ip:None", "ip:unknown", "ip:"):
        assert limiter.check(db_session, key) is None


def test_non_ip_forwarded_entry_applies_only_the_email_bucket_behind_a_trusted_proxy(
    limited_app: tuple[FastAPI, DatabaseRateLimiter],
    db_session: Session,
) -> None:
    """Garbage in the header from a trusted proxy is not a bucket anyone shares."""
    app, limiter = limited_app
    with _trusting(app, PROXY), make_client(app) as client:
        for i in range(3):
            res = _login(client, f"guess{i}@example.com", forwarded="not-an-ip")
            assert res.status_code == 401
        ok = _login(client, "ana@example.com", DEFAULT_PASSWORD, forwarded="not-an-ip")
        assert ok.status_code == 200
    for key in ("ip:not-an-ip", "ip:None", f"ip:{PROXY}"):
        assert limiter.check(db_session, key) is None


# --- startup: deployed environments without trusted proxies ------------------------------------
# LR3: what used to be a startup warning is now a refusal to start (app.core.config
# `_deployed_settings_are_safe`); the RATE_LIMIT_PEPPER warning took its place in the lifespan.

DEPLOYED_ENV: dict[str, str] = {
    "DB_AUTO_CREATE": "false",
    "JWT_SECRET": "a-real-secret-set-by-ops-0123456789",
    "DATABASE_URL": "postgresql+psycopg://u:p@db:5432/athleteos",
    "LLM_PROVIDER": "anthropic",
    "ANTHROPIC_API_KEY": "sk-test-not-a-real-key",
    # Launch final: production sends real email and serves final legal documents.
    "EMAIL_BACKEND": "smtp",
    "SMTP_HOST": "smtp.mail.example",
    "EMAIL_FROM": "Zamor <no-reply@zamor.example>",
    "PUBLIC_BASE_URL": "https://zamor.example",
}

PEPPER_WARNING = "RATE_LIMIT_PEPPER is not set"


def _startup_warnings(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, **env: str
) -> list[str]:
    """Build the app from `env` (on top of a valid deployed environment) and run its lifespan
    once via a `TestClient` context, then return the warning messages it logged. The lifespan
    never touches the database (`DB_AUTO_CREATE=false`); the settings cache is cleared again on
    the way out so the next test reads the restored environment."""
    legal_dir = Path(tempfile.mkdtemp())
    for name in ("privacy.md", "terms.md"):
        (legal_dir / name).write_text(f"# {name}\nFinal text.\n", encoding="utf-8")
    for name, value in {**DEPLOYED_ENV, "LEGAL_DIR": str(legal_dir), **env}.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    try:
        with caplog.at_level(logging.WARNING), make_client(create_app()):
            pass
    finally:
        get_settings.cache_clear()
        shutil.rmtree(legal_dir, ignore_errors=True)
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


@pytest.mark.parametrize("app_env", ["production", "staging"])
def test_deployed_env_without_trusted_proxies_refuses_to_start(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, app_env: str
) -> None:
    with pytest.raises(ValidationError, match="TRUSTED_PROXY_IPS must list"):
        _startup_warnings(monkeypatch, caplog, APP_ENV=app_env, TRUSTED_PROXY_IPS="")


def test_staging_without_pepper_warns_once_at_startup(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.delenv("RATE_LIMIT_PEPPER", raising=False)
    warnings = _startup_warnings(
        monkeypatch, caplog, APP_ENV="staging", TRUSTED_PROXY_IPS="172.30.57.10"
    )
    assert len([m for m in warnings if PEPPER_WARNING in m]) == 1


def test_production_without_pepper_refuses_to_start(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.delenv("RATE_LIMIT_PEPPER", raising=False)
    with pytest.raises(ValidationError, match="RATE_LIMIT_PEPPER must be set"):
        _startup_warnings(
            monkeypatch, caplog, APP_ENV="production", TRUSTED_PROXY_IPS="172.30.57.10"
        )


@pytest.mark.parametrize(
    ("app_env", "trusted", "pepper"),
    [
        ("development", "", ""),
        ("test", "", ""),
        ("production", "::1", "a-pepper-set-by-ops-0123456789abcd"),
    ],
)
def test_no_pepper_warning_outside_deployed_envs_or_with_a_pepper(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    app_env: str,
    trusted: str,
    pepper: str,
) -> None:
    warnings = _startup_warnings(
        monkeypatch, caplog, APP_ENV=app_env, TRUSTED_PROXY_IPS=trusted, RATE_LIMIT_PEPPER=pepper
    )
    assert not [m for m in warnings if PEPPER_WARNING in m]
