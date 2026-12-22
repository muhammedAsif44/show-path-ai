"""Settings read from environment variables (or a local .env file).

pydantic-settings turns env vars like SHOWPATH_API_ENV into typed Python fields.
Secrets use SecretStr so they never show up in logs or repr().
"""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SHOWPATH_API_", env_file=".env", extra="ignore")

    env: str = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://showpath:showpath@localhost:5434/showpath"
    redis_url: str = "redis://localhost:6380/0"

    # Browser origins allowed to call the API (meet and admin). In .env: comma separated.
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://localhost:5174",
    ]

    # LiveKit (server side only. The secret must never reach the browser.)
    livekit_url: str = "wss://your-project.livekit.cloud"
    livekit_api_key: SecretStr = SecretStr("")
    livekit_api_secret: SecretStr = SecretStr("")
    livekit_agent_name: str = "showpath-agent"
    livekit_token_ttl_minutes: int = 60

    # Invites: staff create personal join links. The admin key protects POST /invites until
    # staff login exists (Phase 4). Empty = that endpoint is switched off.
    admin_key: SecretStr = SecretStr("")
    meet_base_url: str = "http://localhost:5173"
    invite_default_days: int = 7

    # Private endpoints for the AI agent (/internal/...). Sent as "Authorization: Bearer <token>".
    # Empty = those endpoints are switched off.
    internal_token: SecretStr = SecretStr("")

    # Teach mode: which AI writes the drafts. groq (free) or anthropic (Claude).
    teach_llm_provider: Literal["gemini", "groq", "anthropic"] = "gemini"
    teach_llm_model: str = ""  # "" = the provider's default
    groq_api_key: SecretStr = SecretStr("")
    gemini_api_key: SecretStr = SecretStr("")
    anthropic_api_key: SecretStr = SecretStr("")

    # Staff sign-in (admin panel)
    session_days: int = 7
    admin_base_url: str = "http://localhost:5174"
    # From Google Cloud Console (OAuth client, type "Web"). Empty = Google sign-in is off.
    google_client_id: str = ""

    # File storage (MinIO locally, S3 in production)
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "showpath"
    minio_secret_key: SecretStr = SecretStr("showpath-secret")
    minio_bucket: str = "showpath"
    minio_secure: bool = False

    # Knowledge: embeddings run locally for free (no API key). 384 numbers per text.
    embedding_provider: Literal["fastembed"] = "fastembed"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    upload_max_mb: int = 20

    # Email. console = save each email as a .eml file in email_outbox_dir (nothing is sent).
    # smtp = send through an SMTP server: Mailpit locally (localhost:1025), Amazon SES in prod.
    email_provider: Literal["console", "smtp"] = "console"
    email_from: str = "Showpath <no-reply@showpath.local>"
    email_outbox_dir: str = "outbox"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_starttls: bool = False  # True for Amazon SES (port 587)

    # Booking: the personal link opens this many minutes before the start and closes after the end.
    booking_open_before_min: int = 10
    booking_open_after_min: int = 30
    booking_days_ahead: int = 14  # how far ahead customers can book
    booking_code_minutes: int = 15  # how long the email code is valid

    # Human join-in (handoff). Where the "please join this meeting" alert goes: a comma list of
    # "email" and/or "slack". Email goes to handoff_email, or (when empty) to every owner, admin
    # and support member of the company. The Slack webhook URL is a SECRET: .env only.
    handoff_channels: Annotated[list[str], NoDecode] = ["email"]
    handoff_email: str = ""
    slack_webhook_url: SecretStr = SecretStr("")
    staff_token_ttl_minutes: int = 10  # how long a staff "Join" pass can be used to enter

    # Insights (nightly question grouping, weekly summary email, cost estimate).
    insights_enabled: bool = True
    # Two questions count as "the same" when their embeddings are at least this similar (0 to 1).
    # Higher = smaller, stricter groups.
    insights_group_similarity: float = 0.78
    insights_window_days: int = 90  # the nightly job looks at questions of the last N days
    insights_hour_utc: int = 21  # nightly job time (21:00 UTC = 02:30 in India)
    insights_weekly_weekday: int = 0  # weekly email day: 0 = Monday ... 6 = Sunday
    insights_weekly_hour_utc: int = 3  # 03:30 UTC = 09:00 in India
    # Prices used to ESTIMATE the cost of a meeting (in USD). 0 = unknown: set your real prices.
    cost_avatar_per_minute: float = 0.0
    cost_stt_per_minute: float = 0.0
    cost_tts_per_1k_chars: float = 0.0
    cost_llm_per_1m_input_tokens: float = 0.0
    cost_llm_per_1m_output_tokens: float = 0.0

    # Demo data created by `python -m showpath_api.seed`
    seed_product_domain: str = "localhost:3000"

    @field_validator("cors_origins", "handoff_channels", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        """Allow "a,b" in .env as well as a real list."""
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
