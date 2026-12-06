"""Backend environment configuration."""

from functools import lru_cache
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="local", alias="APP_ENV")
    api_host: str = Field(default="0.0.0.0", alias="API_HOST")
    api_port: int = Field(default=8000, alias="API_PORT")
    cors_allowed_origins: str = Field(
        default="http://localhost:5173",
        alias="CORS_ALLOWED_ORIGINS",
    )

    supabase_url: str = Field(default="", alias="SUPABASE_URL")
    supabase_anon_key: str = Field(default="", alias="SUPABASE_ANON_KEY")
    supabase_service_role_key: str = Field(default="", alias="SUPABASE_SERVICE_ROLE_KEY")
    database_url: str = Field(default="sqlite:///./backend_local.db", alias="DATABASE_URL")

    ai_provider: str = Field(default="gemini", alias="AI_PROVIDER")
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_model: str = Field(default="openai/gpt-oss-120b", alias="GROQ_MODEL")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.8-flash", alias="GEMINI_MODEL")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", alias="OPENAI_MODEL")

    jwt_secret: str = Field(
        default="local-dev-jwt-secret-change-in-production",
        alias="JWT_SECRET",
    )
    device_token_signing_secret: str = Field(
        default="local-dev-device-token-secret-change-in-production",
        alias="DEVICE_TOKEN_SIGNING_SECRET",
    )
    access_token_ttl_minutes: int = Field(default=60, alias="ACCESS_TOKEN_TTL_MINUTES")
    refresh_token_ttl_days: int = Field(default=30, alias="REFRESH_TOKEN_TTL_DAYS")
    linking_code_ttl_minutes: int = Field(default=15, alias="LINKING_CODE_TTL_MINUTES")
    device_token_ttl_days: int = Field(default=30, alias="DEVICE_TOKEN_TTL_DAYS")
    sync_max_batch_bytes: int = Field(default=2_097_152, alias="SYNC_MAX_BATCH_BYTES")
    sync_request_timeout_seconds: int = Field(default=30, alias="SYNC_REQUEST_TIMEOUT_SECONDS")
    device_stale_after_seconds: int | None = Field(default=None, alias="DEVICE_STALE_AFTER_SECONDS")
    device_offline_after_seconds: int | None = Field(default=None, alias="DEVICE_OFFLINE_AFTER_SECONDS")
    reports_scheduler_enabled: bool = Field(default=False, alias="REPORTS_SCHEDULER_ENABLED")
    reports_scheduler_interval_seconds: int = Field(default=3600, alias="REPORTS_SCHEDULER_INTERVAL_SECONDS")

    @model_validator(mode="after")
    def validate_phase3_settings(self) -> "Settings":
        stale, offline = self.device_stale_after_seconds, self.device_offline_after_seconds
        if (stale is None) != (offline is None):
            raise ValueError("DEVICE_STALE_AFTER_SECONDS and DEVICE_OFFLINE_AFTER_SECONDS must be configured together")
        if stale is not None and (stale <= 0 or offline is None or offline <= stale):
            raise ValueError("device offline threshold must be greater than the positive stale threshold")
        if self.reports_scheduler_interval_seconds < 60:
            raise ValueError("REPORTS_SCHEDULER_INTERVAL_SECONDS must be at least 60")
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def use_supabase_remote(self) -> bool:
        """Use remote Supabase Auth/DB only when real credentials are configured."""
        return (
            bool(self.supabase_url)
            and "<project>" not in self.supabase_url
            and bool(self.supabase_anon_key)
            and "<public-anon-key>" not in self.supabase_anon_key
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
