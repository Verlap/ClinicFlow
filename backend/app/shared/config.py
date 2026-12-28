"""Application settings loaded from environment variables (and an optional ``.env`` file).

The variable names mirror ``backend/.env.example``. Defaults allow the app and the unit
tests to start without a ``.env`` file; production must provide its values explicitly.
"""

from functools import lru_cache
from typing import Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import NonNegativeInt, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

type AppEnv = Literal["local", "test", "production"]

# No credentials here: user and password come from DATABASE_URL in the environment, or
# from libpq defaults (PGUSER / PGPASSWORD) when this fallback is used locally.
_DEFAULT_DATABASE_URL = "postgresql+asyncpg://localhost:5432/clinicflow"


class Settings(BaseSettings):
    """Typed runtime configuration. Field names match the environment variable names."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: AppEnv = "local"
    API_V1_PREFIX: str = "/api/v1"
    DATABASE_URL: str = _DEFAULT_DATABASE_URL
    TEST_DATABASE_URL: str | None = None
    DB_DISABLE_PREPARED_STATEMENTS: bool = False
    # Complex types are decoded from JSON by pydantic-settings: CORS_ORIGINS='["http://a"]'.
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]
    DEFAULT_TIMEZONE: str = "America/Bogota"
    # Requests per minute and client IP; 0 turns the limit off.
    RATE_LIMIT_READS_PER_MINUTE: NonNegativeInt = 60
    RATE_LIMIT_WRITES_PER_MINUTE: NonNegativeInt = 10

    @property
    def client_ip_header(self) -> str | None:
        """Header with the visitor's IP. Only production runs behind a proxy (Railway)."""
        return "X-Real-IP" if self.APP_ENV == "production" else None

    @field_validator("DEFAULT_TIMEZONE")
    @classmethod
    def _validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
            # OSError: with the tzdata package a region such as "America" is a directory.
            msg = f"DEFAULT_TIMEZONE must be a valid IANA time zone name, got {value!r}"
            raise ValueError(msg) from exc
        return value

    @model_validator(mode="after")
    def _require_explicit_database_url_in_production(self) -> Self:
        if self.APP_ENV == "production" and "DATABASE_URL" not in self.model_fields_set:
            msg = "DATABASE_URL must be set explicitly when APP_ENV=production"
            raise ValueError(msg)
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings instance (cached; clear with ``cache_clear()``)."""
    return Settings()
