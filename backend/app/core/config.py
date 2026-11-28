"""
EGIIP Configuration
Environment-based settings using Pydantic Settings.
"""
from functools import lru_cache
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "EGIIP"
    APP_VERSION: str = "1.0.0-MVP"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    SECRET_KEY: str = "change-me-in-production-use-openssl-rand-hex-32"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours
    ALGORITHM: str = "HS256"

    # Database
    DATABASE_URL: str = "postgresql+psycopg2://egiip:egiip_secret@db:5432/egiip"
    DATABASE_URL_SYNC: str = "postgresql+psycopg2://egiip:egiip_secret@db:5432/egiip"

    # Redis / Celery
    REDIS_URL: str = "redis://redis:6379/0"
    CELERY_BROKER_URL: str = "redis://redis:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/1"

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:8000",
        "http://localhost:8001",
        "http://localhost:3000",
        "http://127.0.0.1:8000",
        "http://127.0.0.1:8001",
    ]

    # Collection
    COLLECTION_USER_AGENT: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 (compatible; EGIIP/1.0)"
    COLLECTION_RATE_LIMIT_SECONDS: float = 2.0
    COLLECTION_MAX_RETRIES: int = 3
    COLLECTION_TIMEOUT_SECONDS: int = 30
    MAX_CONTENT_LENGTH: int = 3_000
    MAX_SUMMARY_LENGTH: int = 1500
    AUTO_PUBLISH_MIN_RELEVANCE: float = 0.65
    AUTO_PUBLISH_MIN_CONFIDENCE: float = 0.78
    AUTO_PUBLISH_MIN_QUALITY: float = 0.65
    NEEDS_REVIEW_MIN_RELEVANCE: float = 0.35

    # Relevance thresholds
    RELEVANCE_THRESHOLD_DIRECT: float = 0.75
    RELEVANCE_THRESHOLD_INDIRECT: float = 0.45
    RELEVANCE_THRESHOLD_INCIDENTAL: float = 0.20

    # Admin seed
    ADMIN_EMAIL: str = "admin@egiip.local"
    ADMIN_PASSWORD: str = ""
    ADMIN_FULL_NAME: str = "EGIIP Administrator"

    # NLP
    SPACY_MODEL: str = "en_core_web_sm"
    USE_EXTERNAL_AI: bool = False  # Keep local for MVP

    # Pagination
    DEFAULT_PAGE_SIZE: int = 20
    MAX_PAGE_SIZE: int = 100


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
