from __future__ import annotations

import importlib
import sys
from typing import Any

import pytest
from pytest import MonkeyPatch

VALID_ENV = {
    "SUPABASE_URL": "https://demo-ref.supabase.co",
    "SUPABASE_ANON_KEY": "anon-key",
    "SUPABASE_SERVICE_ROLE_KEY": "service-role-key",
    "DATABASE_URL": "postgresql://postgres:password@db.demo-ref.supabase.co:5432/postgres",
    "OPENAI_API_KEY": "sk-test",
    "OPENAI_EMBEDDING_MODEL": "text-embedding-3-small",
    "OPENAI_EMBEDDING_DIMENSIONS": "1536",
    "ALLOWED_ORIGINS": "http://localhost:5173",
}


def load_supabase_module(monkeypatch: MonkeyPatch):
    for key, value in VALID_ENV.items():
        monkeypatch.setenv(key, value)

    sys.modules.pop("app.database.supabase", None)
    sys.modules.pop("app.config", None)
    return importlib.import_module("app.database.supabase")


def test_get_supabase_admin_client_uses_service_role_key(
    monkeypatch: MonkeyPatch,
) -> None:
    supabase_module = load_supabase_module(monkeypatch)
    calls: list[dict[str, Any]] = []
    fake_client = object()

    def fake_create_client(
        supabase_url: str,
        supabase_key: str,
        options: Any,
    ) -> object:
        calls.append({"url": supabase_url, "key": supabase_key, "options": options})
        return fake_client

    monkeypatch.setattr(supabase_module, "create_client", fake_create_client)
    supabase_module.get_supabase_admin_client.cache_clear()

    first_client = supabase_module.get_supabase_admin_client()
    second_client = supabase_module.get_supabase_admin_client()

    assert first_client is fake_client
    assert second_client is fake_client
    assert len(calls) == 1
    assert calls[0]["url"] == "https://demo-ref.supabase.co"
    assert calls[0]["key"] == "service-role-key"
    assert calls[0]["options"].persist_session is False
    assert calls[0]["options"].auto_refresh_token is False


def test_create_user_supabase_client_uses_anon_key_and_user_token(
    monkeypatch: MonkeyPatch,
) -> None:
    supabase_module = load_supabase_module(monkeypatch)
    calls: list[dict[str, Any]] = []
    fake_client = object()

    def fake_create_client(
        supabase_url: str,
        supabase_key: str,
        options: Any,
    ) -> object:
        calls.append({"url": supabase_url, "key": supabase_key, "options": options})
        return fake_client

    monkeypatch.setattr(supabase_module, "create_client", fake_create_client)

    client = supabase_module.create_user_supabase_client("user-access-token")

    assert client is fake_client
    assert calls[0]["url"] == "https://demo-ref.supabase.co"
    assert calls[0]["key"] == "anon-key"
    assert calls[0]["options"].headers["Authorization"] == "Bearer user-access-token"
    assert calls[0]["options"].persist_session is False
    assert calls[0]["options"].auto_refresh_token is False


def test_create_user_supabase_client_preserves_existing_bearer_prefix(
    monkeypatch: MonkeyPatch,
) -> None:
    supabase_module = load_supabase_module(monkeypatch)
    calls: list[Any] = []

    def fake_create_client(
        supabase_url: str,
        supabase_key: str,
        options: Any,
    ) -> object:
        calls.append(options)
        return object()

    monkeypatch.setattr(supabase_module, "create_client", fake_create_client)

    supabase_module.create_user_supabase_client("Bearer user-access-token")

    assert calls[0].headers["Authorization"] == "Bearer user-access-token"


def test_create_user_supabase_client_rejects_blank_token(
    monkeypatch: MonkeyPatch,
) -> None:
    supabase_module = load_supabase_module(monkeypatch)

    with pytest.raises(ValueError, match="access_token"):
        supabase_module.create_user_supabase_client(" ")
