"""Application settings, loaded from environment variables (and an optional .env file)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_DEFAULT_SECRET = "dev-only-insecure-secret-change-me-please-0123456789"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"  # development | test | production
    database_url: str = "postgresql+psycopg://agenthub:agenthub@localhost:5432/agenthub"
    redis_url: str = "redis://localhost:6379/0"

    # Auth
    secret_key: str = _INSECURE_DEFAULT_SECRET  # signs JWT access tokens
    fernet_key: str = ""  # master key used to encrypt provider API keys
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    cookie_secure: bool = False  # set true behind HTTPS
    rate_limit_enabled: bool = True

    # CORS (only needed if the frontend is served from another origin)
    cors_origins: str = "http://localhost:5173"

    # Celery / execution
    celery_task_always_eager: bool = False  # tests run tasks inline
    max_step_executions_per_run: int = 50
    default_run_timeout_seconds: int = 900
    max_run_timeout_seconds: int = 3600
    stale_run_seconds: int = 300  # a "running" run with no heartbeat for this long is re-queued
    stuck_queue_seconds: int = 120  # a pending/queued run older than this is re-enqueued
    max_step_attempts: int = 5
    max_retry_backoff_seconds: int = 30

    # Tools
    http_tool_max_bytes: int = 100_000
    http_tool_timeout_seconds: float = 10.0

    @property
    def psycopg_url(self) -> str:
        """Plain libpq-style URL (used by the LangGraph Postgres checkpointer)."""
        return self.database_url.replace("postgresql+psycopg://", "postgresql://")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def validate_for_runtime(self) -> None:
        """Fail fast on unsafe production configuration."""
        if self.app_env == "production":
            if self.secret_key == _INSECURE_DEFAULT_SECRET or len(self.secret_key) < 32:
                raise RuntimeError("SECRET_KEY must be set to a long random value in production")
            if not self.fernet_key:
                raise RuntimeError("FERNET_KEY must be set in production")
            if not self.cookie_secure:
                raise RuntimeError("COOKIE_SECURE must be true in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()
