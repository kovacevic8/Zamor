import pytest
from pydantic import ValidationError

from app.core.config import DEV_JWT_SECRET, Settings


def make_settings() -> Settings:
    """Build settings from the process environment only (no .env file)."""
    return Settings(_env_file=None)  # type: ignore[call-arg]


REAL_SECRET = "a-real-secret-set-by-ops-0123456789"  # >= 32 bytes
REAL_PEPPER = "a-real-pepper-set-by-ops-0123456789"  # >= 32 bytes, differs from REAL_SECRET


def deployed_env(monkeypatch: pytest.MonkeyPatch, app_env: str = "production") -> None:
    """A deployed environment that passes every safety check; tests then break one thing."""
    monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.setenv("JWT_SECRET", REAL_SECRET)
    monkeypatch.setenv("RATE_LIMIT_PEPPER", REAL_PEPPER)
    monkeypatch.setenv("DB_AUTO_CREATE", "false")
    monkeypatch.setenv("COOKIE_SECURE", "true")
    monkeypatch.setenv("CORS_ORIGINS", '["https://zamor.example"]')
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "172.30.57.10")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@db:5432/athleteos")
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-a-real-key")
    # Launch final: production sends real email, and links are built from the public origin.
    monkeypatch.setenv("EMAIL_BACKEND", "smtp")
    monkeypatch.setenv("SMTP_HOST", "smtp.mail.example")
    monkeypatch.setenv("EMAIL_FROM", "Zamor <no-reply@zamor.example>")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://zamor.example")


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
    deployed_env(monkeypatch)
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValidationError, match="JWT_SECRET must be set to a non-default value"):
        make_settings()


def test_production_with_explicit_dev_secret_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    deployed_env(monkeypatch)
    monkeypatch.setenv("JWT_SECRET", DEV_JWT_SECRET.get_secret_value())
    with pytest.raises(ValidationError, match="JWT_SECRET must be set to a non-default value"):
        make_settings()


def test_production_with_empty_jwt_secret_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    deployed_env(monkeypatch)
    monkeypatch.setenv("JWT_SECRET", "")
    with pytest.raises(ValidationError, match="JWT_SECRET must be set to a non-default value"):
        make_settings()


def test_production_with_custom_jwt_secret_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    deployed_env(monkeypatch)
    settings = make_settings()
    assert settings.app_env == "production"
    assert settings.jwt_secret.get_secret_value() == REAL_SECRET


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
    deployed_env(monkeypatch)
    monkeypatch.setenv("DB_AUTO_CREATE", "true")
    with pytest.raises(
        ValidationError, match="DB_AUTO_CREATE must be false when APP_ENV=production"
    ):
        make_settings()


def test_production_with_db_auto_create_false_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    deployed_env(monkeypatch)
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


# --- TRUSTED_PROXY_IPS shape ----------------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        '{"proxy": "10.0.0.1"}',  # a JSON object
        '"10.0.0.1"',  # a JSON string
        "42",  # a JSON number
        "null",
    ],
)
def test_trusted_proxy_ips_rejects_json_that_is_not_a_list(
    monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    """Valid JSON that is not a list is a configuration mistake, not one address."""
    monkeypatch.setenv("TRUSTED_PROXY_IPS", raw)
    with pytest.raises(
        ValidationError, match="TRUSTED_PROXY_IPS must be a comma-separated string or a JSON list"
    ):
        make_settings()


def test_trusted_proxy_ips_malformed_json_list_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """Something that starts like a JSON list but does not parse fails loudly rather than being
    split on commas into bogus entries."""
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "[10.0.0.1, ::1]")
    with pytest.raises(ValidationError):
        make_settings()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("127.0.0.1", ["127.0.0.1"]),  # not JSON (extra data after `127.0`)
        ("::1", ["::1"]),
        ("proxy.internal, 10.0.0.2", ["proxy.internal", "10.0.0.2"]),
        ('["10.0.0.1", "::1"]', ["10.0.0.1", "::1"]),
    ],
)
def test_trusted_proxy_ips_addresses_and_json_lists_still_parse(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: list[str]
) -> None:
    monkeypatch.setenv("TRUSTED_PROXY_IPS", raw)
    assert make_settings().trusted_proxy_ips == expected


# --- deployed environments (staging, production) refuse unsafe settings (LR3) ------------------


@pytest.mark.parametrize("app_env", ["staging", "production"])
def test_valid_deployed_env_starts(monkeypatch: pytest.MonkeyPatch, app_env: str) -> None:
    deployed_env(monkeypatch, app_env)
    settings = make_settings()
    assert settings.app_env == app_env


@pytest.mark.parametrize("app_env", ["staging", "production"])
@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("JWT_SECRET", "x" * 31, "JWT_SECRET must be at least 32"),
        ("JWT_SECRET", "", "JWT_SECRET must be set to a non-default value"),
        ("DB_AUTO_CREATE", "true", "DB_AUTO_CREATE must be false"),
        ("COOKIE_SECURE", "false", "COOKIE_SECURE must be true"),
        ("CORS_ORIGINS", '["*"]', "CORS_ORIGINS must not contain"),
        ("CORS_ORIGINS", '["https://zamor.example", "*"]', "CORS_ORIGINS must not contain"),
        ("TRUSTED_PROXY_IPS", "", "TRUSTED_PROXY_IPS must list"),
        ("DATABASE_URL", "sqlite+pysqlite:///:memory:", "DATABASE_URL must be a PostgreSQL"),
        # Placeholders from deploy/env.production.example are never accepted as secrets.
        ("JWT_SECRET", "REPLACE_ME", "JWT_SECRET must be at least 32"),
        ("JWT_SECRET", "REPLACE_ME_" + "x" * 32, "JWT_SECRET must not be a placeholder"),
        ("RATE_LIMIT_PEPPER", "REPLACE_ME", "RATE_LIMIT_PEPPER must not be a placeholder"),
        (
            "RATE_LIMIT_PEPPER",
            "x" * 32 + "REPLACE_ME",
            "RATE_LIMIT_PEPPER must not be a placeholder",
        ),
        ("RATE_LIMIT_PEPPER", "p" * 31, "RATE_LIMIT_PEPPER must be at least 32"),
        ("RATE_LIMIT_PEPPER", REAL_SECRET, "RATE_LIMIT_PEPPER must differ from JWT_SECRET"),
        ("ANTHROPIC_API_KEY", "REPLACE_ME", "ANTHROPIC_API_KEY must not be a placeholder"),
    ],
)
def test_deployed_env_refuses_unsafe_setting(
    monkeypatch: pytest.MonkeyPatch, app_env: str, name: str, value: str, message: str
) -> None:
    deployed_env(monkeypatch, app_env)
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError, match=message):
        make_settings()


def test_deployed_env_reports_every_problem_without_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deployed_env(monkeypatch)
    monkeypatch.setenv("JWT_SECRET", "tooshort-secret-value")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "")
    with pytest.raises(ValidationError) as excinfo:
        make_settings()
    text = str(excinfo.value)
    for fragment in ("JWT_SECRET must be at least", "COOKIE_SECURE", "TRUSTED_PROXY_IPS"):
        assert fragment in text
    assert "tooshort-secret-value" not in text


def test_production_refuses_stub_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    deployed_env(monkeypatch)
    monkeypatch.setenv("LLM_PROVIDER", "stub")
    with pytest.raises(ValidationError, match="LLM_PROVIDER=stub is not allowed"):
        make_settings()


def test_production_requires_anthropic_key(monkeypatch: pytest.MonkeyPatch) -> None:
    deployed_env(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    with pytest.raises(ValidationError, match="ANTHROPIC_API_KEY must be set"):
        make_settings()


def test_production_requires_rate_limit_pepper(monkeypatch: pytest.MonkeyPatch) -> None:
    deployed_env(monkeypatch)
    monkeypatch.setenv("RATE_LIMIT_PEPPER", "")
    with pytest.raises(ValidationError, match="RATE_LIMIT_PEPPER must be set"):
        make_settings()


def test_staging_may_derive_the_pepper(monkeypatch: pytest.MonkeyPatch) -> None:
    """Staging may leave RATE_LIMIT_PEPPER unset (derived from JWT_SECRET, with a startup
    warning: test_client_ip.py)."""
    deployed_env(monkeypatch, "staging")
    monkeypatch.setenv("RATE_LIMIT_PEPPER", "")
    assert make_settings().rate_limit_pepper is None


def test_placeholder_problems_never_echo_values(monkeypatch: pytest.MonkeyPatch) -> None:
    deployed_env(monkeypatch)
    monkeypatch.setenv("JWT_SECRET", "REPLACE_ME-jwt-0123456789abcdef0123456789")
    monkeypatch.setenv("RATE_LIMIT_PEPPER", "REPLACE_ME-pepper-0123456789abcdef01234")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "REPLACE_ME-key")
    with pytest.raises(ValidationError) as excinfo:
        make_settings()
    text = str(excinfo.value)
    for name in ("JWT_SECRET", "RATE_LIMIT_PEPPER", "ANTHROPIC_API_KEY"):
        assert f"{name} must not be a placeholder" in text
    for value in ("0123456789abcdef0123456789", "REPLACE_ME-key", "pepper-0123"):
        assert value not in text


@pytest.mark.parametrize("app_env", ["development", "test"])
def test_local_envs_ignore_placeholders(monkeypatch: pytest.MonkeyPatch, app_env: str) -> None:
    monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.setenv("RATE_LIMIT_PEPPER", "REPLACE_ME")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "REPLACE_ME")
    assert make_settings().app_env == app_env


def test_staging_allows_stub_llm_without_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """The local production smoke test (deploy/smoke.sh) runs APP_ENV=staging with the stub."""
    deployed_env(monkeypatch, "staging")
    monkeypatch.setenv("LLM_PROVIDER", "stub")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    settings = make_settings()
    assert settings.llm_provider == "stub"


@pytest.mark.parametrize("app_env", ["development", "test"])
def test_local_envs_keep_permissive_defaults(monkeypatch: pytest.MonkeyPatch, app_env: str) -> None:
    monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "")
    monkeypatch.setenv("LLM_PROVIDER", "stub")
    monkeypatch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
    assert make_settings().app_env == app_env


# --- validation errors never echo values (startup errors land in logs) ---------------------------

# Each sentinel is a full secret value; the tail fragment also catches pydantic's truncated
# `input_value` repr, which keeps the start and the end of the input dict.
SENTINELS = {
    "JWT_SECRET": "jwt-sentinel-0123456789abcdefghij-TAILJWT",
    "RATE_LIMIT_PEPPER": "pepper-sentinel-0123456789abcdefgh-TAILPEP",
    "ANTHROPIC_API_KEY": "sk-sentinel-anthropic-TAILANT",
    "WHOOP_CLIENT_SECRET": "whoop-sentinel-secret-TAILWHO",
    "GARMIN_CLIENT_SECRET": "garmin-sentinel-secret-TAILGAR",
    "GARMIN_WEBHOOK_PATH_SECRET": "garminpathsentinel0123456789abcdefTAILGPS",
}
DB_PASSWORD_SENTINEL = "dbpw-sentinel-TAILDBP"


def _set_sentinel_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in SENTINELS.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("WHOOP_CLIENT_ID", "whoop-client-id")
    monkeypatch.setenv("GARMIN_CLIENT_ID", "garmin-client-id")
    monkeypatch.setenv(
        "DATABASE_URL", f"postgresql+psycopg://u:{DB_PASSWORD_SENTINEL}@db:5432/athleteos"
    )


def _assert_no_secret_in(exc: ValidationError) -> None:
    rendered = str(exc) + repr(exc)
    assert "input_value" not in rendered
    for value in (*SENTINELS.values(), DB_PASSWORD_SENTINEL):
        assert value not in rendered
        assert value[-7:] not in rendered  # TAILxxx: survives pydantic's truncation


def test_field_error_never_echoes_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    _set_sentinel_secrets(monkeypatch)
    monkeypatch.setenv("PARSER_TIMEOUT_SECONDS", "not-a-number")
    with pytest.raises(ValidationError, match="parser_timeout_seconds") as info:
        make_settings()
    _assert_no_secret_in(info.value)
    assert "not-a-number" not in str(info.value)  # the invalid value itself is hidden too


def test_production_refusal_never_echoes_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    deployed_env(monkeypatch)
    _set_sentinel_secrets(monkeypatch)
    monkeypatch.setenv("PROVIDER_TOKEN_KEY", "not-a-fernet-key-TAILPTK")
    monkeypatch.setenv("COOKIE_SECURE", "false")  # one more refusal, so the model check fails
    with pytest.raises(ValidationError, match="COOKIE_SECURE must be true") as info:
        make_settings()
    _assert_no_secret_in(info.value)
    assert "TAILPTK" not in str(info.value) + repr(info.value)
    assert "PROVIDER_TOKEN_KEY must be one or more" in str(info.value)  # named, not echoed


def test_placeholder_refusal_never_echoes_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    deployed_env(monkeypatch)
    monkeypatch.setenv("JWT_SECRET", "REPLACE_ME-jwt-placeholder-0123456789-TAILPLH")
    with pytest.raises(ValidationError, match="JWT_SECRET must not be a placeholder") as info:
        make_settings()
    rendered = str(info.value) + repr(info.value)
    assert "TAILPLH" not in rendered
    assert "input_value" not in rendered
