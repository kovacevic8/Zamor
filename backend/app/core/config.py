"""Application settings from environment variables / .env (never hard-code secrets)."""

from functools import lru_cache
from typing import Literal, Self

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = SecretStr("dev-only-insecure-jwt-secret-change-me-0000")
"""Development-only fallback (>= 32 bytes so PyJWT does not warn about a short HS256 key).
The app refuses to start with it when APP_ENV=production."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+psycopg://athleteos:athleteos@localhost:5432/athleteos"
    db_auto_create: bool = False
    """When true the app runs `Base.metadata.create_all` at startup (SQLite local dev, e2e)."""

    anthropic_api_key: SecretStr | None = None
    parser_model: str = "claude-haiku-4-5-20251001"
    parser_fallback_model: str = "claude-sonnet-5"
    llm_provider: Literal["anthropic", "stub"] = "anthropic"
    parser_timeout_seconds: float = 30.0
    cors_origins: list[str] = ["http://localhost:3000"]

    jwt_secret: SecretStr = DEV_JWT_SECRET
    jwt_expire_minutes: int = 10080  # 7 days
    cookie_name: str = "athleteos_access"
    cookie_secure: bool = True
    login_rate_limit_attempts: int = 10
    login_rate_limit_window_seconds: int = 900

    @field_validator("anthropic_api_key", mode="before")
    @classmethod
    def _empty_key_is_none(cls, value: object) -> object:
        return None if value in ("", None) else value

    @field_validator("jwt_secret", mode="before")
    @classmethod
    def _empty_secret_is_default(cls, value: object) -> object:
        """An empty JWT_SECRET env value counts as "missing" (falls back to the dev default)."""
        return DEV_JWT_SECRET if value in ("", None) else value

    @model_validator(mode="after")
    def _production_requires_real_jwt_secret(self) -> Self:
        if self.app_env == "production":
            secret = self.jwt_secret.get_secret_value()
            if not secret or secret == DEV_JWT_SECRET.get_secret_value():
                raise ValueError(
                    "JWT_SECRET must be set to a non-default value when APP_ENV=production"
                )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
