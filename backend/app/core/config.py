"""Application configuration via pydantic-settings.

All settings load from environment variables or backend/.env.
No secrets are hard-coded here.
"""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    log_level: str = "INFO"

    # Persistence & local storage
    database_url: str = "sqlite:///./codesentinel.db"
    chroma_persist_dir: str = "./.data/chroma"
    temp_repository_root: str = "./.data/repos"

    # Gemini (backend only)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    embedding_model: str = "gemini-embedding-001"

    # CORS
    frontend_origin: str = "http://localhost:5173"

    # Resource & investigation limits
    max_repository_bytes: int = 500_000_000
    max_file_bytes: int = 2_000_000
    max_file_count: int = 20_000
    max_total_source_bytes: int = 300_000_000
    review_timeout_seconds: int = 1800
    max_investigations: int = 100
    max_retrieval_expansions: int = 2
    max_llm_calls_per_finding: int = 3
    max_concurrent_reviews: int = 1
    analyzer_timeout_seconds: int = 30
    ai_timeout_seconds: int = 60
    max_analyzer_output_bytes: int = 1_048_576


settings = Settings()
