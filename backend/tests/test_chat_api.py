from __future__ import annotations

import importlib
import json
import sys
from dataclasses import dataclass
from uuid import UUID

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
    "ALLOWED_ORIGINS": "http://localhost:5173",
}


@dataclass(frozen=True)
class FakeCurrentUser:
    id: UUID
    email: str
    access_token: str
    supabase: object


def load_app(monkeypatch: MonkeyPatch):
    for key, value in VALID_ENV.items():
        monkeypatch.setenv(key, value)

    for module_name in [
        "app.main",
        "app.api.chat",
        "app.auth.dependencies",
        "app.config",
    ]:
        sys.modules.pop(module_name, None)

    return importlib.import_module("app.main")


def decode_sse_payloads(body: str) -> list[dict[str, object] | str]:
    payloads: list[dict[str, object] | str] = []

    for line in body.splitlines():
        if not line.startswith("data: "):
            continue
        data = line.removeprefix("data: ")
        payloads.append(data if data == "[DONE]" else json.loads(data))

    return payloads


def test_chat_stream_rejects_missing_token(monkeypatch: MonkeyPatch) -> None:
    main = load_app(monkeypatch)
    client = TestClient(main.app)

    response = client.post("/chat/stream", json={"messages": []})

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_chat_stream_returns_ai_sdk_ui_message_stream(
    monkeypatch: MonkeyPatch,
) -> None:
    main = load_app(monkeypatch)
    chat_api = importlib.import_module("app.api.chat")

    main.app.dependency_overrides[chat_api.get_current_user] = lambda: FakeCurrentUser(
        id=UUID("3d608d40-f6cb-4473-b0b3-5b41090b2e09"),
        email="analyst@example.com",
        access_token="verified-access-token",
        supabase=object(),
    )
    client = TestClient(main.app)

    response = client.post(
        "/chat/stream",
        headers={"Authorization": "Bearer verified-access-token"},
        json={"messages": []},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["x-vercel-ai-ui-message-stream"] == "v1"

    payloads = decode_sse_payloads(response.text)
    payload_types = [
        payload["type"] for payload in payloads if isinstance(payload, dict)
    ]
    deltas = [
        payload["delta"]
        for payload in payloads
        if isinstance(payload, dict) and payload["type"] == "text-delta"
    ]

    assert payload_types == [
        "start",
        "start-step",
        "text-start",
        "text-delta",
        "text-delta",
        "text-delta",
        "text-delta",
        "text-delta",
        "text-delta",
        "text-delta",
        "text-delta",
        "text-end",
        "finish-step",
        "finish",
    ]
    assert "".join(str(delta) for delta in deltas) == (
        "Hello analyst@example.com. Document Copilot auth and streaming are connected."
    )
    assert payloads[-1] == "[DONE]"
