from __future__ import annotations

import os
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """Application settings loaded once from env and `backend/.env`."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    supabase_url: str = Field(validation_alias="SUPABASE_URL")
    supabase_anon_key: SecretStr = Field(validation_alias="SUPABASE_ANON_KEY")
    supabase_service_role_key: SecretStr = Field(
        validation_alias="SUPABASE_SERVICE_ROLE_KEY"
    )

    database_url: str = Field(validation_alias="DATABASE_URL")
    database_password: SecretStr | None = Field(
        default=None,
        validation_alias="DATABASE_PASSWORD",
    )

    openai_api_key: SecretStr = Field(validation_alias="OPENAI_API_KEY")
    openai_embedding_model: str = Field(validation_alias="OPENAI_EMBEDDING_MODEL")
    openai_embedding_dimensions: int = Field(
        validation_alias="OPENAI_EMBEDDING_DIMENSIONS"
    )

    allowed_origins_raw: str = Field(validation_alias="ALLOWED_ORIGINS")

    @field_validator("supabase_url")
    @classmethod
    def validate_supabase_url(cls, value: str) -> str:
        if not value.startswith("https://"):
            msg = "SUPABASE_URL must start with https://"
            raise ValueError(msg)
        if not value.endswith(".supabase.co"):
            msg = "SUPABASE_URL must be a Supabase project URL"
            raise ValueError(msg)
        return value.rstrip("/")

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        if "pooler.supabase.com" in value:
            msg = "DATABASE_URL must use the direct Supabase database host, not the pooler"
            raise ValueError(msg)
        if "db." not in value or ".supabase.co" not in value:
            msg = "DATABASE_URL must use the direct Supabase host: db.<ref>.supabase.co"
            raise ValueError(msg)
        return value

    @field_validator("openai_embedding_dimensions")
    @classmethod
    def validate_embedding_dimensions(cls, value: int) -> int:
        if value <= 0:
            msg = "OPENAI_EMBEDDING_DIMENSIONS must be positive"
            raise ValueError(msg)
        return value

    @field_validator("allowed_origins_raw")
    @classmethod
    def validate_allowed_origins(cls, value: str) -> str:
        if not cls._parse_allowed_origins(value):
            msg = "ALLOWED_ORIGINS must include at least one browser origin"
            raise ValueError(msg)
        return value

    @property
    def allowed_origins(self) -> tuple[str, ...]:
        return self._parse_allowed_origins(self.allowed_origins_raw)

    @staticmethod
    def _parse_allowed_origins(value: str) -> tuple[str, ...]:
        origins = tuple(origin.strip() for origin in value.split(",") if origin.strip())
        return origins

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace(
                "postgresql://", "postgresql+psycopg://", 1
            )
        return self.database_url

    @property
    def supabase_anon_key_value(self) -> str:
        return self.supabase_anon_key.get_secret_value()

    @property
    def supabase_service_role_key_value(self) -> str:
        return self.supabase_service_role_key.get_secret_value()

    @property
    def openai_api_key_value(self) -> str:
        return self.openai_api_key.get_secret_value()

    def mirror_sdk_environment(self) -> None:
        """Keep SDKs that read env directly using the validated settings value."""

        os.environ["OPENAI_API_KEY"] = self.openai_api_key_value


settings = Settings()
settings.mirror_sdk_environment()
