from functools import lru_cache
from typing import Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Ledgerlane API"
    app_version: str = "0.1.0"
    environment: str = "development"  # development | staging | production
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    cors_origins: list[str] = ["http://localhost:3000"]
    database_url: str = "postgresql+psycopg://ledgerlane:change-me@localhost:5433/ledgerlane"

    secret_key: str = "change-me-set-a-long-random-value-in-env"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    email_backend: str = "console"  # console (log only) | smtp (really sends)
    email_from: str = "Ledgerlane <no-reply@ledgerlane.local>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_use_tls: bool = True

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @model_validator(mode="after")
    def reject_default_secret_in_production(self) -> Self:
        if self.is_production and self.secret_key.startswith("change-me"):
            raise ValueError("SECRET_KEY must be a strong random value in production")
        return self

    @model_validator(mode="after")
    def check_email_settings(self) -> Self:
        if self.email_backend not in ("console", "smtp"):
            raise ValueError("EMAIL_BACKEND must be console or smtp")
        if self.email_backend == "smtp" and not self.smtp_host:
            raise ValueError("SMTP_HOST is required when EMAIL_BACKEND is smtp")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()