"""Application configuration loaded from environment variables and .env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql://brd_user:brd_secure_password@localhost:5432/brd_db"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    jwt_secret_key: str = "dev-secret-change-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 720
    require_admin_mfa: bool = True
    bootstrap_admin_email: str = "admin@brd.org.bd"
    bootstrap_admin_password: str = "BrdAdmin!2026#National"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    brd_contact_email: str = "directory-ops@brd.org.bd"
    openalex_api_key: str = ""
    ncbi_api_key: str = ""
    public_rate_limit_per_minute: int = 180
    write_rate_limit_per_minute: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
