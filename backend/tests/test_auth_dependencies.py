from __future__ import annotations

import importlib
import sys
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from supabase_auth.errors import AuthApiError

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
class FakeUser:
    id: str
    email: str | None


@dataclass(frozen=True)
class FakeUserResponse:
    user: FakeUser


class FakeAuth:
    def __init__(
        self,
        response: FakeUserResponse | None = None,
        error: Exception | None = None,
    ) -> None:
        self.response = response
        self.error = error
        self.tokens: list[str] = []

    def get_user(self, jwt: str | None = None) -> FakeUserResponse | None:
        assert jwt is not None
        self.tokens.append(jwt)
        if self.error is not None:
            raise self.error
        return self.response


@dataclass(frozen=True)
class FakeSupabaseClient:
    auth: FakeAuth


def load_auth_dependencies(monkeypatch: MonkeyPatch):
    for key, value in VALID_ENV.items():
        monkeypatch.setenv(key, value)

    sys.modules.pop("app.auth.dependencies", None)
    sys.modules.pop("app.config", None)
    return importlib.import_module("app.auth.dependencies")


def make_app(auth_dependencies: Any) -> FastAPI:
    app = FastAPI()
    current_user_dependency = Depends(auth_dependencies.get_current_user)

    @app.get("/private")
    def private_route(
        current_user: auth_dependencies.CurrentUser = current_user_dependency,
    ) -> dict[str, str]:
        return {
            "email": current_user.email,
            "id": str(current_user.id),
            "token": current_user.access_token,
        }

    return app


def test_get_current_user_returns_verified_user(
    monkeypatch: MonkeyPatch,
) -> None:
    auth_dependencies = load_auth_dependencies(monkeypatch)
    fake_auth = FakeAuth(
        FakeUserResponse(
            FakeUser(
                id="3d608d40-f6cb-4473-b0b3-5b41090b2e09",
                email="analyst@example.com",
            )
        )
    )
    fake_client = FakeSupabaseClient(fake_auth)

    monkeypatch.setattr(
        auth_dependencies,
        "create_user_supabase_client",
        lambda access_token: fake_client,
    )

    current_user = auth_dependencies.get_current_user("Bearer verified-access-token")

    assert current_user.id == UUID("3d608d40-f6cb-4473-b0b3-5b41090b2e09")
    assert current_user.email == "analyst@example.com"
    assert current_user.access_token == "verified-access-token"
    assert current_user.supabase is fake_client
    assert fake_auth.tokens == ["verified-access-token"]


@pytest.mark.parametrize(
    "authorization",
    [None, "", "Basic token", "Bearer", "Bearer   "],
)
def test_get_current_user_rejects_missing_or_malformed_header(
    monkeypatch: MonkeyPatch,
    authorization: str | None,
) -> None:
    auth_dependencies = load_auth_dependencies(monkeypatch)

    with pytest.raises(auth_dependencies.HTTPException) as exc_info:
        auth_dependencies.get_current_user(authorization)

    assert exc_info.value.status_code == 401
    assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}


def test_get_current_user_rejects_supabase_auth_errors(
    monkeypatch: MonkeyPatch,
) -> None:
    auth_dependencies = load_auth_dependencies(monkeypatch)
    fake_client = FakeSupabaseClient(
        FakeAuth(error=AuthApiError("invalid token", 401, "invalid_token"))
    )
    monkeypatch.setattr(
        auth_dependencies,
        "create_user_supabase_client",
        lambda access_token: fake_client,
    )

    with pytest.raises(auth_dependencies.HTTPException) as exc_info:
        auth_dependencies.get_current_user("Bearer invalid-access-token")

    assert exc_info.value.status_code == 401


def test_get_current_user_rejects_users_without_email(
    monkeypatch: MonkeyPatch,
) -> None:
    auth_dependencies = load_auth_dependencies(monkeypatch)
    fake_client = FakeSupabaseClient(
        FakeAuth(
            FakeUserResponse(
                FakeUser(
                    id="3d608d40-f6cb-4473-b0b3-5b41090b2e09",
                    email=None,
                )
            )
        )
    )
    monkeypatch.setattr(
        auth_dependencies,
        "create_user_supabase_client",
        lambda access_token: fake_client,
    )

    with pytest.raises(auth_dependencies.HTTPException) as exc_info:
        auth_dependencies.get_current_user("Bearer token")

    assert exc_info.value.status_code == 401


def test_get_current_user_rejects_invalid_user_id(
    monkeypatch: MonkeyPatch,
) -> None:
    auth_dependencies = load_auth_dependencies(monkeypatch)
    fake_client = FakeSupabaseClient(
        FakeAuth(FakeUserResponse(FakeUser(id="not-a-uuid", email="a@example.com")))
    )
    monkeypatch.setattr(
        auth_dependencies,
        "create_user_supabase_client",
        lambda access_token: fake_client,
    )

    with pytest.raises(auth_dependencies.HTTPException) as exc_info:
        auth_dependencies.get_current_user("Bearer token")

    assert exc_info.value.status_code == 401


def test_dependency_returns_401_before_route_handler(
    monkeypatch: MonkeyPatch,
) -> None:
    auth_dependencies = load_auth_dependencies(monkeypatch)
    client = TestClient(make_app(auth_dependencies))

    response = client.get("/private")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
