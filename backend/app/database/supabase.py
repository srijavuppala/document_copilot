from __future__ import annotations

from functools import lru_cache

from supabase import Client, ClientOptions, create_client

from app.config import settings


def _server_client_options(headers: dict[str, str] | None = None) -> ClientOptions:
    return ClientOptions(
        headers=headers or {},
        auto_refresh_token=False,
        persist_session=False,
    )


def _bearer_authorization(access_token: str) -> str:
    token = access_token.strip()
    if not token:
        msg = "access_token must not be empty"
        raise ValueError(msg)
    if token.lower().startswith("bearer "):
        return token
    return f"Bearer {token}"


@lru_cache(maxsize=1)
def get_supabase_admin_client() -> Client:
    """Return the backend-only service-role client."""

    return create_client(
        settings.supabase_url,
        settings.supabase_service_role_key_value,
        options=_server_client_options(),
    )


def create_user_supabase_client(access_token: str) -> Client:
    """Return a request-scoped client that applies Supabase RLS as the user."""

    return create_client(
        settings.supabase_url,
        settings.supabase_anon_key_value,
        options=_server_client_options(
            {"Authorization": _bearer_authorization(access_token)}
        ),
    )
