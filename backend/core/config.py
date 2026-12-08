from functools import lru_cache
import json
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        # `.env` also stores test-only variables (e.g., TEST_DATABASE_URL).
        extra="ignore",
    )

    database_url: str
    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    allowed_origins: Annotated[list[str], NoDecode] = ["http://127.0.0.1:5500"]

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_allowed_origins(cls, value: str | list[str]) -> list[str]:
        """Accept either a JSON array or comma-separated origins string."""
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                return [str(item).strip() for item in json.loads(stripped) if str(item).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance so `.env` is parsed once per process."""
    return Settings()


settings = get_settings()
