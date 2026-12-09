"""Settings read from environment variables (or a local .env file).

pydantic-settings turns env vars like SHOWPATH_API_ENV into typed Python fields.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SHOWPATH_API_", env_file=".env", extra="ignore")

    env: str = "development"
    database_url: str = "postgresql+asyncpg://showpath:showpath@localhost:5434/showpath"
    redis_url: str = "redis://localhost:6380/0"


def get_settings() -> Settings:
    return Settings()
