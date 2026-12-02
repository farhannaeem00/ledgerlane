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

    # template = fixed email templates, openai_compatible = any OpenAI-style chat API
    # (Groq, Gemini, a local Ollama server, and so on)
    llm_provider: str = "template"
    llm_base_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = ""
    llm_timeout_seconds: float = 30.0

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

    @model_validator(mode="after")
    def check_llm_settings(self) -> Self:
        if self.llm_provider not in ("template", "openai_compatible"):
            raise ValueError("LLM_PROVIDER must be template or openai_compatible")
        if self.llm_provider == "openai_compatible":
            if not self.llm_base_url or not self.llm_model:
                raise ValueError("LLM_BASE_URL and LLM_MODEL are required for openai_compatible")
            is_local = self.llm_base_url.startswith(("http://localhost", "http://127.0.0.1"))
            if not (self.llm_base_url.startswith("https://") or is_local):
                raise ValueError("LLM_BASE_URL must use https unless it points to localhost")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()