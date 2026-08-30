from __future__ import annotations

import importlib
import sys

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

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


def load_main(monkeypatch: MonkeyPatch):
    for key, value in VALID_ENV.items():
        monkeypatch.setenv(key, value)

    sys.modules.pop("app.main", None)
    sys.modules.pop("app.config", None)
    return importlib.import_module("app.main")


def test_health_route(monkeypatch: MonkeyPatch) -> None:
    main = load_main(monkeypatch)
    client = TestClient(main.app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_cors_uses_configured_origins(monkeypatch: MonkeyPatch) -> None:
    main = load_main(monkeypatch)
    client = TestClient(main.app)

    response = client.options(
        "/health",
        headers={
            "Origin": "https://app.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://app.example.com"
