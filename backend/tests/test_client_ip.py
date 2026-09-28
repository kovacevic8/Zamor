"""Client IP resolution for the login rate limiter (docs/API.md "POST /auth/login").

`get_client_ip` decides which address the login limiter buckets by. In the documented topology
(browser -> Next.js server -> rewrite -> backend) every request arrives from the Next.js server's
address, so the peer address alone would put every athlete in one bucket: one attacker's
failures would lock everyone out. The TestClient's peer host is "testclient"; listing it in
`trusted_proxy_ips` makes the app honour `X-Forwarded-For` exactly as it does behind the rewrite.
Clocks are frozen; no test depends on the wall clock.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.api.deps import get_client_ip, get_settings_dep
from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowRateLimiter
from tests.conftest import DEFAULT_PASSWORD, make_client, signup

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


def test_missing_peer_is_unknown() -> None:
    assert get_client_ip(_request(None, "10.0.0.1"), _settings(trusted_proxy_ips=[])) is None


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
def limited_app(fastapi_app: FastAPI) -> Iterator[tuple[FastAPI, SlidingWindowRateLimiter]]:
    """An app with a 3-attempt limiter, a frozen clock and one signed-up athlete (ana)."""
    limiter = SlidingWindowRateLimiter(max_attempts=3, window_seconds=60, clock=lambda: 1_000.0)
    fastapi_app.state.login_rate_limiter = limiter
    with make_client(fastapi_app) as c:
        assert signup(c).status_code == 201
    yield fastapi_app, limiter


def _trust(app: FastAPI, *proxies: str) -> None:
    """Serve settings whose `trusted_proxy_ips` is exactly `proxies` (whatever the env says)."""
    app.dependency_overrides[get_settings_dep] = lambda: _settings(trusted_proxy_ips=list(proxies))


def _login(
    client: TestClient, email: str, password: str = "wrong", forwarded: str | None = None
) -> Any:
    headers = {"X-Forwarded-For": forwarded} if forwarded is not None else {}
    return client.post(LOGIN, json={"email": email, "password": password}, headers=headers)


def test_forwarded_addresses_get_independent_buckets_behind_a_trusted_proxy(
    limited_app: tuple[FastAPI, SlidingWindowRateLimiter],
) -> None:
    app, limiter = limited_app
    _trust(app, PROXY)
    with make_client(app) as client:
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
    assert limiter.check("ip:10.0.0.1") is not None
    assert limiter.check("ip:10.0.0.2") is None
    assert limiter.check(f"ip:{PROXY}") is None  # the proxy's own address is never a bucket


def test_rightmost_forwarded_entry_is_the_bucket_behind_a_trusted_proxy(
    limited_app: tuple[FastAPI, SlidingWindowRateLimiter],
) -> None:
    app, limiter = limited_app
    _trust(app, PROXY)
    with make_client(app) as client:
        for i in range(3):
            res = _login(client, f"guess{i}@example.com", forwarded="1.1.1.1, 2.2.2.2")
            assert res.status_code == 401
        assert limiter.check("ip:2.2.2.2") is not None
        assert limiter.check("ip:1.1.1.1") is None
        # A client-supplied entry on the left buys nothing: the proxy's own entry decides.
        blocked = _login(client, "ana@example.com", DEFAULT_PASSWORD, forwarded="9.9.9.9, 2.2.2.2")
        assert blocked.status_code == 429
        ok = _login(client, "ana@example.com", DEFAULT_PASSWORD, forwarded="2.2.2.2, 1.1.1.1")
        assert ok.status_code == 200


def test_header_is_ignored_when_the_peer_is_not_a_trusted_proxy(
    limited_app: tuple[FastAPI, SlidingWindowRateLimiter],
) -> None:
    """No trusted proxies: the peer host is the bucket and `X-Forwarded-For` cannot split it."""
    app, limiter = limited_app
    _trust(app)  # explicitly none, whatever the environment says
    with make_client(app) as client:
        for i in range(3):
            res = _login(client, f"guess{i}@example.com", forwarded=f"10.0.0.{i}")
            assert res.status_code == 401
        blocked = _login(client, "ana@example.com", DEFAULT_PASSWORD, forwarded="10.0.0.99")
        assert blocked.status_code == 429
    assert limiter.check(f"ip:{PROXY}") is not None
    for i in range(3):
        assert limiter.check(f"ip:10.0.0.{i}") is None


def test_trusted_proxy_without_the_header_applies_only_the_email_bucket(
    fastapi_app: FastAPI,
) -> None:
    """A trusted proxy that does not forward the client address leaves the IP unknown. There is
    no shared "unknown" bucket: 11 failures across 11 emails (more than the 10-attempt limit)
    do not lock out an unrelated 12th email, while the per-email limit still applies."""
    limiter = SlidingWindowRateLimiter(max_attempts=10, window_seconds=60, clock=lambda: 1_000.0)
    fastapi_app.state.login_rate_limiter = limiter
    _trust(fastapi_app, PROXY)
    with make_client(fastapi_app) as client:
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
        assert limiter.check(key) is None
