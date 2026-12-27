from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    APP_NAME: str = "KNOVI-AI"
    APP_ENV: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    MAX_UPLOAD_SIZE_MB: int = 10
    DATA_DIR: str = "./data"

    # Security & JWT
    JWT_SECRET_KEY: str = "knovi-ai-dev-secret-change-in-production-min-32-chars"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database (MongoDB Atlas)
    MONGODB_URI: str = ""
    MONGODB_DB_NAME: str = "knovi_ai"
    MONGODB_MIN_POOL_SIZE: int = 5
    MONGODB_MAX_POOL_SIZE: int = 50

    # Redis & Background Workers
    REDIS_URL: str = ""
    CELERY_ALWAYS_EAGER: bool = False
    MAX_CONCURRENT_JOBS: int = 4

    # Groq LLM
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    GROQ_WHISPER_MODEL: str = "whisper-large-v3-turbo"
    GROQ_TIMEOUT_SECONDS: int = 45
    GROQ_MAX_RETRIES: int = 3
    LLM_MAX_CONCURRENCY: int = 6

    # Embeddings & RAG
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_AUTO_DOWNLOAD: bool = False
    RAG_TOP_K: int = 6
    RAG_MIN_SIMILARITY: float = 0.15

    # OCR
    TESSERACT_CMD: str = ""

    # Audio / TTS
    TTS_PROVIDER: str = "auto"
    TTS_VOICE_EN: str = "en-US-AriaNeural"
    TTS_VOICE_TE: str = "te-IN-ShrutiNeural"

    # Rate Limiting
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_DEFAULT: str = "120/minute"
    RATE_LIMIT_AUTH: str = "30/minute"
    RATE_LIMIT_AI: str = "30/minute"

        # Monitoring
    PROMETHEUS_ENABLED: bool = True
    METRICS_USERNAME: str = ""
    METRICS_PASSWORD: str = ""
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_HOST: str = "https://cloud.langfuse.com"

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        return origins or ["http://localhost:5173"]

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def data_path(self) -> Path:
        base = Path(self.DATA_DIR)
        if not base.is_absolute():
            # Resolve relative to backend directory
            base = Path(__file__).resolve().parents[2] / base
        base.mkdir(parents=True, exist_ok=True)
        return base

    @property
    def uploads_path(self) -> Path:
        p = self.data_path / "uploads"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def faiss_path(self) -> Path:
        p = self.data_path / "faiss"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def audio_path(self) -> Path:
        p = self.data_path / "audio"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def atlas_configured(self) -> bool:
        return bool(self.MONGODB_URI and self.MONGODB_URI.strip())

    @property
    def redis_configured(self) -> bool:
        return bool(self.REDIS_URL and self.REDIS_URL.strip())

    @property
    def groq_configured(self) -> bool:
        return bool(self.GROQ_API_KEY and self.GROQ_API_KEY.strip())

    @property
    def langfuse_configured(self) -> bool:
        return bool(
            self.LANGFUSE_PUBLIC_KEY.strip() and self.LANGFUSE_SECRET_KEY.strip()
        )


@lru_cache()
def get_settings() -> Settings:
    return Settings()

