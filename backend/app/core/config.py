"""Application settings from environment variables / .env (never hard-code secrets)."""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+psycopg://athleteos:athleteos@localhost:5432/athleteos"
    anthropic_api_key: SecretStr | None = None
    parser_model: str = "claude-haiku-4-5-20251001"
    parser_fallback_model: str = "claude-sonnet-5"
    cors_origins: list[str] = ["http://localhost:3000"]

    @field_validator("anthropic_api_key", mode="before")
    @classmethod
    def _empty_key_is_none(cls, value: object) -> object:
        return None if value in ("", None) else value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
