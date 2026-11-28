from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_host: str = "localhost"
    database_port: int = Field(default=5432, ge=1, le=65535)
    database_name: str = "expense_tracker"
    database_user: str = ""
    database_password: str = ""
    database_url: str = ""
    app_secret: str = ""
    access_token_expire_minutes: int = Field(default=1440, ge=5, le=10080)
    jwt_issuer: str = "expense-tracker"
    jwt_audience: str = "expense-tracker-api"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    default_timezone: str = "Asia/Kolkata"
    default_currency: str = "INR"
    frontend_api_base_url: str = "http://127.0.0.1:8000"
    llm_provider: Literal["groq"] = "groq"
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = "openai/gpt-oss-20b"
    llm_temperature: float = Field(default=0.2, ge=0, le=2)
    llm_timeout: float = Field(default=30, gt=0)

    @field_validator("llm_provider", mode="before")
    @classmethod
    def migrate_legacy_provider(cls, value: str) -> str:
        return "groq" if value == "ollama" else value

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.database_url:
            if not self.database_url.startswith("postgresql+psycopg://"):
                raise ValueError("DATABASE_URL must use postgresql+psycopg://")
            host = make_url(self.database_url).host
            if host not in {"localhost", "127.0.0.1", "::1"}:
                raise ValueError("PostgreSQL must be configured on this computer's loopback interface.")
            return self.database_url
        if not self.database_user or not self.database_password:
            raise ValueError("Set DATABASE_URL or DATABASE_USER and DATABASE_PASSWORD.")
        if self.database_host not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("PostgreSQL must be configured on this computer's loopback interface.")
        return URL.create(
            "postgresql+psycopg",
            username=self.database_user,
            password=self.database_password,
            host=self.database_host,
            port=self.database_port,
            database=self.database_name,
        ).render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    return Settings()
