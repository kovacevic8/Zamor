import pytest
from pydantic import ValidationError

from app.core.config import DEV_JWT_SECRET, Settings


def make_settings() -> Settings:
    """Build settings from the process environment only (no .env file)."""
    return Settings(_env_file=None)  # type: ignore[call-arg]


def test_empty_api_key_is_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    assert make_settings().anthropic_api_key is None


def test_api_key_is_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    settings = make_settings()
    assert settings.anthropic_api_key is not None
    assert "sk-test" not in repr(settings)
    assert settings.anthropic_api_key.get_secret_value() == "sk-test"


def test_phase1_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("APP_ENV", "JWT_SECRET", "LLM_PROVIDER", "DB_AUTO_CREATE", "TRUSTED_PROXY_IPS"):
        monkeypatch.delenv(name, raising=False)
    settings = make_settings()
    assert settings.app_env == "development"
    assert settings.jwt_secret.get_secret_value() == DEV_JWT_SECRET.get_secret_value()
    assert settings.jwt_expire_minutes == 10080
    assert settings.cookie_name == "athleteos_access"
    assert settings.cookie_secure is True
    assert settings.llm_provider == "anthropic"
    assert settings.parser_timeout_seconds == 30.0
    assert settings.login_rate_limit_attempts == 10
    assert settings.login_rate_limit_window_seconds == 900
    assert settings.db_auto_create is False
    assert settings.trusted_proxy_ips == []


def test_production_with_default_jwt_secret_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValidationError, match="JWT_SECRET must be set to a non-default value"):
        make_settings()


def test_production_with_explicit_dev_secret_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET", DEV_JWT_SECRET.get_secret_value())
    with pytest.raises(ValidationError, match="JWT_SECRET must be set to a non-default value"):
        make_settings()


def test_production_with_empty_jwt_secret_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET", "")
    with pytest.raises(ValidationError, match="JWT_SECRET must be set to a non-default value"):
        make_settings()


def test_production_with_custom_jwt_secret_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET", "a-real-secret-set-by-ops")
    settings = make_settings()
    assert settings.app_env == "production"
    assert settings.jwt_secret.get_secret_value() == "a-real-secret-set-by-ops"


def test_development_with_default_jwt_secret_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("JWT_SECRET", raising=False)
    settings = make_settings()
    assert settings.jwt_secret.get_secret_value() == DEV_JWT_SECRET.get_secret_value()


def test_jwt_secret_never_appears_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("JWT_SECRET", "super-secret-value-123")
    settings = make_settings()
    assert "super-secret-value-123" not in repr(settings)
    assert "super-secret-value-123" not in str(settings)
    assert "super-secret-value-123" not in str(settings.model_dump())


def test_llm_provider_rejects_unknown_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(ValidationError):
        make_settings()


def test_production_with_db_auto_create_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """Production schemas come from Alembic; `create_all` at startup must never run there."""
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET", "a-real-secret-set-by-ops")
    monkeypatch.setenv("DB_AUTO_CREATE", "true")
    with pytest.raises(
        ValidationError, match="DB_AUTO_CREATE must be false when APP_ENV=production"
    ):
        make_settings()


def test_production_with_db_auto_create_false_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET", "a-real-secret-set-by-ops")
    monkeypatch.setenv("DB_AUTO_CREATE", "false")
    assert make_settings().db_auto_create is False


@pytest.mark.parametrize("app_env", ["development", "test"])
def test_non_production_with_db_auto_create_ok(
    monkeypatch: pytest.MonkeyPatch, app_env: str
) -> None:
    monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.setenv("DB_AUTO_CREATE", "true")
    settings = make_settings()
    assert settings.app_env == app_env
    assert settings.db_auto_create is True
