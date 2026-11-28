"""Application configuration via pydantic-settings.

Settings are loaded from environment variables and the backend/.env file.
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

    # Database
    database_url: str = "sqlite:///./codesentinel.db"

    # Gemini (backend only)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    # CORS
    frontend_origin: str = "http://localhost:5173"

    # Resource controls
    max_source_bytes: int = 524_288          # 512 KiB
    analyzer_timeout_seconds: int = 30
    ai_timeout_seconds: int = 60
    max_analyzer_output_bytes: int = 1_048_576  # 1 MiB


settings = Settings()
