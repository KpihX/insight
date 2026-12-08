"""Authenticated identity, members, WhatsApp and Google Workspace routes.

Public (unauthenticated) endpoints remain: /health, /api/auth/login,
/api/google/callback, /webhooks/* and /internal/*. Everything in this router
requires a valid Bearer token; admin-only routes additionally require role=admin.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from . import google, users, whats
from .auth import current_login, require_admin
from .errors import sanitize_error

router = APIRouter(tags=["identity"])


class LoginRequest(BaseModel):
    login: str
    password: str


class ProfileUpdate(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    birth_date: str | None = None
    login: str | None = None  # accepted only to reject attempts to change it


class PasswordChange(BaseModel):
    current_password: str
    new_password: str


class MemberCreate(BaseModel):
    login: str
    password: str
    role: str


class GoogleEventCreate(BaseModel):
    title: str | None = None
    summary: str | None = None
    date: str
    start_time: str | None = None
    end_time: str | None = None
    location: str | None = None
    description: str | None = None


Login = Annotated[str, Depends(current_login)]
Admin = Annotated[str, Depends(require_admin)]


# --- Authentication ----------------------------------------------------------

@router.post("/api/auth/login")
async def login(payload: LoginRequest) -> dict[str, Any]:
    from .auth import create_token

    user = await users.verify_credentials(payload.login, payload.password)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return {
        "token": create_token(str(user["login"]), str(user.get("role") or "student")),
        "user": users.public_user(user),
    }


@router.get("/api/auth/me")
async def me(login: Login) -> dict[str, Any]:
    user = await users.get_user(login)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return users.public_user(user)


# --- Self-service profile and password --------------------------------------

@router.patch("/api/me/profile")
async def update_profile(payload: ProfileUpdate, login: Login) -> dict[str, Any]:
    if payload.login is not None and payload.login != login:
        raise HTTPException(status_code=400, detail="login is immutable and cannot be changed")
    user = await users.get_user(login)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return await users.update_profile(
        login,
        first_name=payload.first_name if payload.first_name is not None else str(user.get("first_name") or ""),
        last_name=payload.last_name if payload.last_name is not None else str(user.get("last_name") or ""),
        birth_date=payload.birth_date if payload.birth_date is not None else str(user.get("birth_date") or ""),
    )


@router.post("/api/me/password")
async def change_password(payload: PasswordChange, login: Login) -> dict[str, str]:
    user = await users.get_user(login)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    from .auth import verify_password

    if not verify_password(payload.current_password, str(user.get("password_hash") or "")):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if not payload.new_password:
        raise HTTPException(status_code=400, detail="New password is required")
    await users.update_password(login, payload.new_password)
    return {"status": "ok"}


# --- Members (admin only) ----------------------------------------------------

@router.get("/api/admin/users")
async def list_members(_admin: Admin) -> list[dict[str, Any]]:
    return await users.list_users()


@router.post("/api/admin/users", status_code=status.HTTP_201_CREATED)
async def create_member(payload: MemberCreate, admin: Admin) -> dict[str, Any]:
    try:
        return await users.create_user(
            payload.login.strip(), payload.password, payload.role.strip().lower()
        )
    except ValueError as exc:
        code = status.HTTP_409_CONFLICT if "already exists" in str(exc) else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=str(exc)) from exc


@router.delete("/api/admin/users/{login}")
async def delete_member(login: str, admin: Admin) -> dict[str, str]:
    if login == admin or login == "admin":
        raise HTTPException(status_code=403, detail="The admin account cannot be deleted")
    if not await users.delete_user(login):
        raise HTTPException(status_code=404, detail="Member not found")
    return {"status": "deleted", "login": login}


# --- Per-user WhatsApp (proxy to the multi-session Baileys bridge) -----------

@router.get("/api/me/whatsapp/status")
async def whatsapp_status(login: Login) -> dict[str, Any]:
    try:
        return await whats.session_status(login)
    except (httpx.HTTPError, RuntimeError) as exc:
        return {
            "status": "unavailable",
            "phone": "",
            "qr_ready": False,
            "lastError": sanitize_error(exc),
        }


@router.post("/api/me/whatsapp/connect")
async def whatsapp_connect(login: Login) -> dict[str, Any]:
    try:
        return await whats.connect(login)
    except (httpx.HTTPError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=f"WhatsApp bridge unavailable: {sanitize_error(exc)}") from exc


@router.get("/api/me/whatsapp/qr")
async def whatsapp_qr(login: Login) -> dict[str, Any]:
    try:
        return await whats.session_qr(login)
    except (httpx.HTTPError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=f"WhatsApp bridge unavailable: {sanitize_error(exc)}") from exc


@router.post("/api/me/whatsapp/disconnect")
async def whatsapp_disconnect(login: Login) -> dict[str, Any]:
    try:
        return await whats.disconnect(login)
    except (httpx.HTTPError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=f"WhatsApp bridge unavailable: {sanitize_error(exc)}") from exc


# --- Per-user Google Workspace ------------------------------------------------

@router.get("/api/me/google/status")
async def google_status(login: Login) -> dict[str, Any]:
    user = await users.get_user(login)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return {
        "connected": bool(user.get("google_tokens_enc")),
        "email": user.get("google_email") or None,
        "configured": google.configured(),
    }


@router.get("/api/me/google/auth-url")
async def google_auth_url(login: Login) -> dict[str, str]:
    if not google.configured():
        raise HTTPException(status_code=503, detail="Google OAuth is not configured")
    return {"url": google.auth_url(login)}


@router.get("/api/google/callback")
async def google_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
) -> RedirectResponse:
    base = google.frontend_url()
    if error or not code or not state:
        return RedirectResponse(f"{base}/?tab=settings&google=error", status_code=302)
    try:
        login = google.verify_state(state)
    except ValueError:
        return RedirectResponse(f"{base}/?tab=settings&google=error", status_code=302)
    try:
        tokens = await google.exchange_code(code)
        email = await google.user_email(str(tokens.get("access_token") or ""))
        tokens["expiry"] = (
            datetime.now(UTC) + timedelta(seconds=int(tokens.get("expires_in", 3600)))
        ).timestamp()
        await users.set_google(login, email, google.encrypt_tokens(tokens))
    except Exception as exc:  # noqa: BLE001 - never leak a token in an error message
        return RedirectResponse(f"{base}/?tab=settings&google=error", status_code=302)
    return RedirectResponse(f"{base}/?tab=settings&google=connected", status_code=302)


@router.post("/api/me/google/disconnect")
async def google_disconnect(login: Login) -> dict[str, str]:
    await users.clear_google(login)
    return {"status": "disconnected"}


@router.get("/api/me/google/calendar")
async def google_calendar(login: Login) -> dict[str, Any]:
    user = await users.get_user(login)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if not user.get("google_tokens_enc"):
        return {"connected": False, "items": []}
    try:
        return {"connected": True, "items": await google.calendar_events(user)}
    except Exception as exc:  # noqa: BLE001 - calendar is an optional overlay
        return {"connected": True, "items": [], "error": sanitize_error(exc)}


@router.post("/api/me/google/calendar/events")
async def google_calendar_event(payload: GoogleEventCreate, login: Login) -> dict[str, Any]:
    user = await users.get_user(login)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    body = payload.model_dump(exclude_none=True)
    body["title"] = payload.title or payload.summary or "Sapient-AI meeting"
    try:
        return await google.create_calendar_event(user, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=sanitize_error(exc)) from exc
