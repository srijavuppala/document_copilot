from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Header, HTTPException, status
from supabase import Client
from supabase_auth.errors import AuthError

from app.database.supabase import create_user_supabase_client


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    email: str
    access_token: str
    supabase: Client


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _parse_bearer_token(authorization: str | None) -> str:
    if authorization is None:
        raise _unauthorized("Missing bearer token")

    scheme, separator, token = authorization.strip().partition(" ")
    if separator == "" or scheme.lower() != "bearer" or token.strip() == "":
        raise _unauthorized("Invalid bearer token")

    return token.strip()


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
) -> CurrentUser:
    access_token = _parse_bearer_token(authorization)
    supabase = create_user_supabase_client(access_token)

    try:
        response = supabase.auth.get_user(access_token)
    except AuthError as exc:
        raise _unauthorized("Invalid bearer token") from exc

    if response is None:
        raise _unauthorized("Invalid bearer token")

    user = response.user
    email = user.email
    if email is None or email.strip() == "":
        raise _unauthorized("Authenticated user is missing an email")

    try:
        user_id = UUID(user.id)
    except ValueError as exc:
        raise _unauthorized("Authenticated user id is invalid") from exc

    return CurrentUser(
        id=user_id,
        email=email,
        access_token=access_token,
        supabase=supabase,
    )
