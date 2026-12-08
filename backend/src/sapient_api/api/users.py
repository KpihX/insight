"""Multi-user account store backed by the MongoDB ``users`` collection.

A login is the immutable business key: it is chosen once at account creation,
never updated by any route, and used as the tenant key for events, WhatsApp
sessions and Google integrations.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from . import db
from .auth import admin_password, hash_password, verify_password

ROLES = ("admin", "teacher", "student")
LOGIN_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def valid_login(login: str) -> bool:
    return bool(LOGIN_RE.match(str(login or "")))


def collection() -> str:
    return db.collection_names()["users"]


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def public_user(user: dict[str, Any]) -> dict[str, Any]:
    """Never expose password hashes or encrypted OAuth tokens."""
    return {
        "login": user.get("login"),
        "role": user.get("role"),
        "first_name": user.get("first_name") or "",
        "last_name": user.get("last_name") or "",
        "birth_date": user.get("birth_date") or "",
        "google_email": user.get("google_email") or None,
        "google_connected": bool(user.get("google_tokens_enc")),
        "created_at": user.get("created_at"),
    }


async def get_user(login: str) -> dict[str, Any] | None:
    return await db.store().get(collection(), "login", login)


async def list_users() -> list[dict[str, Any]]:
    users = await db.store().all(collection())
    return [public_user(user) for user in sorted(users, key=lambda u: str(u.get("login") or ""))]


async def bootstrap_admin() -> None:
    """Ensure the default admin exists; never reset an existing password."""
    if await get_user("admin") is None:
        await create_user("admin", admin_password(), "admin")


async def create_user(
    login: str,
    password: str,
    role: str,
    *,
    first_name: str = "",
    last_name: str = "",
    birth_date: str = "",
) -> dict[str, Any]:
    name = str(login or "").strip()
    if not valid_login(name):
        raise ValueError("login must be 1-64 characters: letters, digits, dot, dash or underscore")
    if not str(password or ""):
        raise ValueError("password is required")
    if role not in ROLES:
        raise ValueError(f"role must be one of: {', '.join(ROLES)}")
    if await get_user(name) is not None:
        raise ValueError(f"login '{name}' already exists")
    user = {
        "login": name,
        "password_hash": hash_password(str(password)),
        "role": role,
        "first_name": str(first_name or ""),
        "last_name": str(last_name or ""),
        "birth_date": str(birth_date or ""),
        "google_email": None,
        "google_tokens_enc": None,
        "created_at": _now(),
    }
    await db.store().upsert(collection(), "login", user)
    return public_user(user)


async def verify_credentials(login: str, password: str) -> dict[str, Any] | None:
    user = await get_user(str(login or "").strip())
    if user is None or not verify_password(str(password or ""), str(user.get("password_hash") or "")):
        return None
    return user


async def update_profile(login: str, *, first_name: str, last_name: str, birth_date: str) -> dict[str, Any]:
    user = await get_user(login)
    if user is None:
        return {}
    user.update(
        first_name=str(first_name),
        last_name=str(last_name),
        birth_date=str(birth_date),
    )
    await db.store().upsert(collection(), "login", user)
    return public_user(user)


async def update_password(login: str, password: str) -> None:
    user = await get_user(login)
    if user is None:
        return
    user["password_hash"] = hash_password(str(password))
    await db.store().upsert(collection(), "login", user)


async def set_google(login: str, email: str, encrypted_tokens: str) -> None:
    user = await get_user(login)
    if user is None:
        return
    user["google_email"] = str(email or "") or None
    user["google_tokens_enc"] = encrypted_tokens
    await db.store().upsert(collection(), "login", user)


async def clear_google(login: str) -> None:
    user = await get_user(login)
    if user is None:
        return
    user["google_email"] = None
    user["google_tokens_enc"] = None
    await db.store().upsert(collection(), "login", user)


async def delete_user(login: str) -> bool:
    return await db.store().delete(collection(), "login", login)


async def users_with_google() -> list[dict[str, Any]]:
    users = await db.store().all(collection())
    return [user for user in users if user.get("google_tokens_enc")]
