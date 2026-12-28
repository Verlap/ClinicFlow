import pytest
from pydantic import ValidationError
from pydantic_settings import SettingsError

from app.shared.config import Settings, get_settings

SETTINGS_ENV_VARS = (
    "APP_ENV",
    "API_V1_PREFIX",
    "DATABASE_URL",
    "TEST_DATABASE_URL",
    "DB_DISABLE_PREPARED_STATEMENTS",
    "CORS_ORIGINS",
    "DEFAULT_TIMEZONE",
    "RATE_LIMIT_READS_PER_MINUTE",
    "RATE_LIMIT_WRITES_PER_MINUTE",
)


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Remove every settings variable from the process environment."""
    for name in SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_defaults_allow_starting_without_env_file(clean_env: pytest.MonkeyPatch) -> None:
    settings = Settings(_env_file=None)

    assert settings.APP_ENV == "local"
    assert settings.API_V1_PREFIX == "/api/v1"
    assert settings.DATABASE_URL.startswith("postgresql+asyncpg://")
    assert settings.TEST_DATABASE_URL is None
    assert settings.DB_DISABLE_PREPARED_STATEMENTS is False
    assert settings.CORS_ORIGINS == ["http://localhost:5173"]
    assert settings.DEFAULT_TIMEZONE == "America/Bogota"
    assert settings.RATE_LIMIT_READS_PER_MINUTE == 60
    assert settings.RATE_LIMIT_WRITES_PER_MINUTE == 10
    assert settings.client_ip_header is None


def test_cors_origins_is_parsed_as_json_list(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("CORS_ORIGINS", '["https://clinicflow.vercel.app", "http://localhost:5173"]')

    settings = Settings(_env_file=None)

    assert settings.CORS_ORIGINS == ["https://clinicflow.vercel.app", "http://localhost:5173"]


def test_cors_origins_rejects_non_json_value(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("CORS_ORIGINS", "http://localhost:5173")

    with pytest.raises(SettingsError, match="CORS_ORIGINS"):
        Settings(_env_file=None)


def test_values_are_read_from_environment(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("APP_ENV", "production")
    clean_env.setenv("DATABASE_URL", "postgresql+asyncpg://user:secret@db.example:5432/app")
    clean_env.setenv("TEST_DATABASE_URL", "postgresql+asyncpg://user:secret@localhost/app_test")
    clean_env.setenv("DB_DISABLE_PREPARED_STATEMENTS", "true")
    clean_env.setenv("DEFAULT_TIMEZONE", "Europe/Madrid")

    settings = Settings(_env_file=None)

    assert settings.APP_ENV == "production"
    assert settings.DATABASE_URL == "postgresql+asyncpg://user:secret@db.example:5432/app"
    assert settings.TEST_DATABASE_URL == "postgresql+asyncpg://user:secret@localhost/app_test"
    assert settings.DB_DISABLE_PREPARED_STATEMENTS is True
    assert settings.DEFAULT_TIMEZONE == "Europe/Madrid"


def test_app_env_rejects_unknown_value(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("APP_ENV", "staging")

    with pytest.raises(ValidationError, match="APP_ENV"):
        Settings(_env_file=None)


# "America" is a directory inside the tzdata package: ZoneInfo raises IsADirectoryError.
@pytest.mark.parametrize("zone", ["Mars/Olympus_Mons", "America"])
def test_default_timezone_must_be_valid_iana_name(clean_env: pytest.MonkeyPatch, zone: str) -> None:
    clean_env.setenv("DEFAULT_TIMEZONE", zone)

    with pytest.raises(ValidationError, match="IANA"):
        Settings(_env_file=None)


def test_production_requires_explicit_database_url(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("APP_ENV", "production")

    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(_env_file=None)


def test_get_settings_is_cached() -> None:
    assert get_settings() is get_settings()
