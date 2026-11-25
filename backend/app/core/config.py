"""Application settings, read from environment variables and backend/.env.

Every value has a development default, so the project starts without a .env.
Secrets (JWT_SECRET, passwords) must be overridden in production.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
DEV_JWT_SECRET = "dev-only-secret-change-me-0123456789abcdef"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Бренд: название и слоган меняются здесь (и в frontend/src/app/brand.ts).
    app_name: str = "Qadam"
    app_tagline: str = "Your SAT score, one step at a time."
    environment: str = "development"

    # Backend работает под ролью sat_app (только DML). Админский URL нужен лишь скриптам.
    database_url: str = "postgresql+psycopg://sat_app:sat_app_dev_password@localhost:5432/qadam"
    admin_database_url: str = "postgresql://postgres:postgres@localhost:5432/qadam"

    jwt_secret: str = DEV_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 14
    refresh_cookie_name: str = "qadam_refresh"
    refresh_cookie_path: str = "/api/v1/auth"
    cookie_secure: bool = False

    # Через запятую: http://localhost:5173,http://127.0.0.1:5173
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    login_rate_limit: int = Field(default=5, description="failed logins allowed per window")
    login_rate_window_sec: int = 300

    adaptive_threshold: float = 0.60
    test_grace_sec: int = 30
    leaderboard_ttl_sec: int = 300
    recently_correct_days: int = 14

    frontend_dist: Path = REPO_ROOT / "frontend" / "dist"
    import_mapping_path: Path = REPO_ROOT / "data" / "import_mapping.yaml"
    max_upload_mb: int = 5

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_production and settings.jwt_secret == DEV_JWT_SECRET:
        raise RuntimeError("JWT_SECRET must be set in production")
    return settings
