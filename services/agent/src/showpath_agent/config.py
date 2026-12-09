"""Settings read from environment variables (or a local .env file)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SHOWPATH_AGENT_", env_file=".env", extra="ignore"
    )

    env: str = "development"
    api_base_url: str = "http://localhost:8000"


def get_settings() -> Settings:
    return Settings()
