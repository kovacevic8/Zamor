"""The development-only demo sign-in (`GET /api/v1/auth/demo`, `DEMO_LOGIN_ENABLED`)."""

import pytest
from fastapi.testclient import TestClient

from app.api.routes.demo import DEFAULT_NEXT, DEMO_EMAIL, safe_next
from app.core.config import Settings, get_settings
from app.main import create_app


def test_route_does_not_exist_by_default(client: TestClient) -> None:
    response = client.get("/api/v1/auth/demo", follow_redirects=False)
    assert response.status_code == 404
    assert "set-cookie" not in response.headers


def test_production_refuses_the_setting() -> None:
    with pytest.raises(ValueError, match="DEMO_LOGIN_ENABLED must be false"):
        Settings(
            _env_file=None,
            app_env="production",
            demo_login_enabled=True,
            jwt_secret="x" * 64,
            rate_limit_pepper="y" * 64,
        )


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        (None, DEFAULT_NEXT),
        ("", DEFAULT_NEXT),
        ("/body?start=2026-11-30", "/body?start=2026-11-30"),
        ("https://evil.example/", DEFAULT_NEXT),
        ("//evil.example/", DEFAULT_NEXT),
        ("/\\evil.example", DEFAULT_NEXT),
        ("/api/v1/account", DEFAULT_NEXT),
        ("today", DEFAULT_NEXT),
    ],
)
def test_next_is_only_ever_a_page_on_this_site(target: str | None, expected: str) -> None:
    assert safe_next(target) == expected


def test_enabled_it_signs_in_the_one_demo_athlete_and_redirects(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEMO_LOGIN_ENABLED", "true")
    get_settings.cache_clear()
    try:
        app = create_app()
        app.dependency_overrides = client.app.dependency_overrides  # type: ignore[attr-defined]
        with TestClient(app, base_url="https://testserver") as demo:
            first = demo.get("/api/v1/auth/demo?next=/trends", follow_redirects=False)
            assert first.status_code == 303
            assert first.headers["location"] == "/trends"
            me = demo.get("/api/v1/auth/me")
            assert me.status_code == 200
            body = me.json()
            assert body["user"]["email"] == DEMO_EMAIL
            assert body["user"]["email_verified"] is True
            assert body["athlete"]["is_minor"] is False
            # A second visit reuses the same account.
            demo.cookies.clear()
            again = demo.get("/api/v1/auth/demo", follow_redirects=False)
            assert again.status_code == 303
            assert again.headers["location"] == DEFAULT_NEXT
            assert demo.get("/api/v1/auth/me").json()["user"]["id"] == body["user"]["id"]
    finally:
        get_settings.cache_clear()
