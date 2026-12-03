from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env.local", extra="ignore")

    auth_url: str = Field(min_length=1)
    database_url: SecretStr


class IngestionSettings(BaseSettings):
    """All optional: without them the API runs, and uploads wait to be processed."""

    model_config = SettingsConfigDict(env_file=".env.local", extra="ignore")

    worker_database_url: SecretStr | None = None
    inngest_dev: bool = False
    inngest_base_url: str | None = None
    inngest_event_key: SecretStr | None = None
    inngest_signing_key: SecretStr | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_ingestion_settings() -> IngestionSettings:
    return IngestionSettings()
