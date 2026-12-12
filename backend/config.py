"""Centralized Pydantic settings for CampusIQ.

Loads configuration from environment variables and `campusiq/.env`.
Never stores or defaults real database passwords, JWT secrets, or API tokens.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote_plus

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    APP_NAME: str = "CampusIQ"
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"
    API_BASE_URL: str = "http://127.0.0.1:8000"

    # MySQL configuration
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_NAME: str = "campusiq_db"
    DATABASE_URL: str = ""

    # Auth / JWT
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Admin bootstrap (CLI only)
    BOOTSTRAP_ADMIN_EMAIL: str = ""
    BOOTSTRAP_ADMIN_PASSWORD: str = ""
    BOOTSTRAP_ADMIN_NAME: str = "System Administrator"

    # LLM Provider ("auto" | "huggingface" | "ollama")
    LLM_PROVIDER: str = "auto"
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_MODEL: str = ""

    # Hugging Face LLM
    HF_TOKEN: str = ""
    HF_MODEL_ID: str = "Qwen/Qwen3-4B-Instruct-2507"
    HF_PROVIDER: str = "auto"
    HF_BASE_URL: str = ""
    HF_LOCAL_FALLBACK_MODEL: str = ""
    LLM_TEMPERATURE: float = 0.2
    LLM_MAX_TOKENS: int = 1024
    LLM_TIMEOUT_SECONDS: float = 90.0
    LLM_MAX_RETRIES: int = 2

    # ML & Dataset
    HF_DATASET_ID: str = "surya5678/Campus_Recruitment_CSV"
    ML_MODEL_DIR: Path = Field(default=BASE_DIR / "models")

    # Search & RAG
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    FAISS_INDEX_DIR: Path = Field(default=BASE_DIR / "data" / "processed" / "faiss")
    UPLOAD_DIR: Path = Field(default=BASE_DIR / "data" / "uploads")
    MAX_UPLOAD_MB: int = 15
    CHUNK_SIZE_WORDS: int = 400
    CHUNK_OVERLAP_WORDS: int = 60
    RAG_TOP_K: int = 5

    # CORS
    CORS_ORIGINS: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:8501",
            "http://127.0.0.1:8501",
        ]
    )

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def effective_database_url(self) -> str:
        """Return explicit DATABASE_URL or build a PyMySQL connection string."""
        if self.DATABASE_URL.strip():
            return self.DATABASE_URL.strip()
        encoded_user = quote_plus(self.DB_USER)
        encoded_pw = quote_plus(self.DB_PASSWORD)
        auth = f"{encoded_user}:{encoded_pw}" if self.DB_PASSWORD else encoded_user
        return (
            f"mysql+pymysql://{auth}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
            "?charset=utf8mb4"
        )

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_MB * 1024 * 1024

    def ensure_runtime_dirs(self) -> None:
        """Create non-secret runtime directories safely."""
        for path in (
            BASE_DIR / "data" / "raw",
            BASE_DIR / "data" / "processed",
            BASE_DIR / "data" / "sample",
            self.UPLOAD_DIR,
            self.FAISS_INDEX_DIR,
            self.ML_MODEL_DIR,
            BASE_DIR / "reports" / "generated",
        ):
            path.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_runtime_dirs()
