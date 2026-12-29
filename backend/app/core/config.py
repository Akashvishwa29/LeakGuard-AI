"""LeakGuard AI — Core configuration (zero-cost local-first defaults)."""
from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from dotenv import dotenv_values
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "LeakGuard AI"
    app_env: str = "development"
    app_secret_key: str = secrets.token_urlsafe(48)
    database_url: str = f"sqlite:///{ROOT_DIR / 'data' / 'leakguard.db'}"
    upload_dir: str = str(ROOT_DIR / "data" / "uploads")
    sample_docs_dir: str = str(ROOT_DIR / "data" / "sample_docs")
    max_upload_mb: int = 15

    # Optional Gemini free-tier API
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    # Future AGI Cloud (OTLP HTTP)
    future_agi_enabled: bool = False
    fi_https_proxy: str = ""
    trajectdb_url: str = ""
    trajectdb_api_key: str = ""
    fi_api_key: str = ""
    fi_secret_key: str = ""
    fi_project_name: str = "leakguard-ai"

    # Auth / Rate limiting
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 24
    rate_limit_per_minute: int = 120

    @field_validator("app_secret_key")
    @classmethod
    def avoid_default_signing_key(cls, value: str) -> str:
        # Old development copies shipped a fixed key in the template.
        template = dotenv_values(ROOT_DIR / ".env.example").get("APP_SECRET_KEY")
        if len(value.strip()) < 32 or value == template:
            return secrets.token_urlsafe(48)
        return value

    @property
    def upload_path(self) -> Path:
        p = Path(self.upload_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def sample_docs_path(self) -> Path:
        p = Path(self.sample_docs_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
