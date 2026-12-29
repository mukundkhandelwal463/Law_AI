"""Application configuration loaded exclusively from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings for BharatLaw AI."""

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    APP_NAME: str = "BharatLaw AI"
    APP_ENV: Literal["development", "test", "staging", "production"] = "development"
    APP_MODE: Literal["online", "offline"] = "online"
    OFFLINE_DATA_DIR: str = "./data/offline"
    APP_VERSION: str = "0.1.0"
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"

    SECRET_KEY: str = Field(default="dev-only-change-this-secret-key-min-32-chars")  # noqa: S105
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://localhost:8080,http://127.0.0.1:5173"
    SESSION_COOKIE_NAME: str = "bharatlaw_session"
    CSRF_COOKIE_NAME: str = "bharatlaw_csrf"
    SESSION_TTL_HOURS: int = 24
    COOKIE_SECURE: bool | None = None
    AUTH_RATE_LIMIT_MAX: int = 10
    AUTH_RATE_LIMIT_WINDOW_SECONDS: int = 60
    PUBLIC_APP_URL: str = "http://localhost:8080"

    DATABASE_URL: str = "sqlite+pysqlite:///./bharatlaw_dev.db"
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_API_KEY: str = ""

    OBJECT_STORAGE_BACKEND: Literal["local", "s3"] = "s3"
    S3_ENDPOINT: str = "http://localhost:9000"
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""
    S3_BUCKET: str = "bharatlaw-dev"
    S3_REGION: str = "ap-south-1"
    LOCAL_STORAGE_PATH: str = "./data/local_storage"
    MAX_INGESTION_FILE_BYTES: int = 50 * 1024 * 1024
    INGESTION_RUN_SYNC: bool = True
    OCR_CONFIDENCE_THRESHOLD: float = 75.0

    LLM_PROVIDER: Literal["ollama", "vllm", "llama_cpp"] = "ollama"
    LLM_BASE_URL: str = "http://localhost:11434"
    LLM_MODEL: str = "qwen2.5:7b-instruct"
    LLM_TIMEOUT_SECONDS: float = 120.0
    EMBEDDING_PROVIDER: str = "bge-m3"
    EMBEDDING_URL: str = ""
    RERANK_PROVIDER: str = "bge-reranker"
    RERANK_URL: str = ""
    RETRIEVAL_MIN_SCORE: float = 0.20

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "no-reply@bharatlaw.local"

    PACKAGE_SIGNING_PRIVATE_KEY_B64: str = ""
    SOURCE_UPDATE_POLL_INTERVAL_SECONDS: int = 86400
    SOURCE_UPDATE_RATE_LIMIT_DELAY_SECONDS: float = 0.0

    @model_validator(mode="after")
    def validate_production_secret(self) -> "Settings":
        """Normalize Postgres URLs for psycopg3 and reject weak secrets in staging/prod."""
        if self.DATABASE_URL.startswith("postgres://"):
            self.DATABASE_URL = "postgresql+psycopg://" + self.DATABASE_URL[len("postgres://") :]
        elif self.DATABASE_URL.startswith("postgresql://"):
            self.DATABASE_URL = "postgresql+psycopg://" + self.DATABASE_URL[len("postgresql://") :]
        if self.APP_ENV in ("staging", "production"):
            if len(self.SECRET_KEY) < 32 or self.SECRET_KEY.startswith("dev-only"):
                raise ValueError(
                    "SECRET_KEY must be >= 32 chars and non-default in staging/production"
                )
            if self.OBJECT_STORAGE_BACKEND == "s3" and (
                not self.S3_ACCESS_KEY or not self.S3_SECRET_KEY
            ):
                raise ValueError("S3 credentials must be set in staging/production")
        return self

    @property
    def cors_origins(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]

    @property
    def is_sqlite(self) -> bool:
        """Return True when configured with a SQLite database URL."""
        return self.DATABASE_URL.startswith("sqlite")

    @property
    def cookie_secure_enabled(self) -> bool:
        """Determine whether Secure flag is set on session/CSRF cookies."""
        if self.COOKIE_SECURE is not None:
            return self.COOKIE_SECURE
        return self.APP_ENV in ("staging", "production")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
