from __future__ import annotations

import importlib
import sys

import pytest
from pydantic import ValidationError

VALID_ENV = {
    "SUPABASE_URL": "https://demo-ref.supabase.co",
    "SUPABASE_ANON_KEY": "anon-key",
    "SUPABASE_SERVICE_ROLE_KEY": "service-role-key",
    "DATABASE_URL": "postgresql://postgres:password@db.demo-ref.supabase.co:5432/postgres",
    "OPENAI_API_KEY": "sk-test",
    "OPENAI_EMBEDDING_MODEL": "text-embedding-3-small",
    "OPENAI_EMBEDDING_DIMENSIONS": "1536",
    "ALLOWED_ORIGINS": "http://localhost:5173, https://app.example.com",
}


def load_config(monkeypatch: pytest.MonkeyPatch):
    for key, value in VALID_ENV.items():
        monkeypatch.setenv(key, value)

    sys.modules.pop("app.config", None)
    return importlib.import_module("app.config")


def test_settings_parse_allowed_origins(monkeypatch: pytest.MonkeyPatch) -> None:
    config = load_config(monkeypatch)

    assert config.settings.allowed_origins == (
        "http://localhost:5173",
        "https://app.example.com",
    )


def test_settings_use_psycopg_driver_for_sqlalchemy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = load_config(monkeypatch)

    assert config.settings.sqlalchemy_database_url.startswith("postgresql+psycopg://")


def test_settings_reject_pooler_database_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = load_config(monkeypatch)
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://postgres:password@aws-0-us-east-1.pooler.supabase.com:5432/postgres",
    )

    with pytest.raises(ValidationError, match="direct Supabase database host"):
        config.Settings(_env_file=None)


def test_settings_require_env_values(monkeypatch: pytest.MonkeyPatch) -> None:
    config = load_config(monkeypatch)

    for key in VALID_ENV:
        monkeypatch.delenv(key, raising=False)

    with pytest.raises(ValidationError, match="SUPABASE_URL"):
        config.Settings(_env_file=None)
