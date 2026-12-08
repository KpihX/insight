"""Per-user Google OAuth2 (Gmail + Calendar) and the background Gmail poller.

Tokens are Fernet-encrypted with a key derived from JWT_SECRET and stored on
the user document. No token value is ever returned by the API.
"""

from __future__ import annotations

import asyncio
import base64
import html
import json
import logging
import os
import re
import secrets
from datetime import UTC, datetime, timedelta
from email.utils import parseaddr
from typing import Any
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

import httpx
import jwt

from . import db, ingest, users
from .auth import ALGORITHM, jwt_key
from .crypto import decrypt, encrypt

log = logging.getLogger("sapient_api.google")

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"
CALENDAR_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
GMAIL_URL = "https://gmail.googleapis.com/gmail/v1/users/me"
SCOPES = (
    "openid email"
    " https://www.googleapis.com/auth/gmail.readonly"
    " https://www.googleapis.com/auth/calendar.readonly"
    " https://www.googleapis.com/auth/calendar.events"
)
STATE_TTL_SECONDS = 600


def frontend_url() -> str:
    return (os.environ.get("SAPIENT_FRONTEND_URL") or "http://localhost:3000").rstrip("/")


def redirect_uri() -> str:
    return os.environ.get("GOOGLE_REDIRECT_URI") or f"{frontend_url()}/api/google/callback"


def email_webhook() -> str:
    return os.environ.get("SAPIENT_N8N_EMAIL_WEBHOOK") or "http://n8n:5678/webhook/email-event"


def client_id() -> str:
    return os.environ.get("GOOGLE_CLIENT_ID") or ""


def client_secret() -> str:
    return os.environ.get("GOOGLE_CLIENT_SECRET") or ""


def configured() -> bool:
    return bool(client_id() and client_secret())


def timezone_name() -> str:
    return os.environ.get("SAPIENT_TIMEZONE") or "Europe/Paris"


def poll_interval_seconds() -> int:
    """Gmail polling cadence for live demos (12s by default, tunable)."""
    raw = (
        os.environ.get("GMAIL_POLL_SECONDS")
        or os.environ.get("SAPIENT_GMAIL_POLL_SECONDS")
        or "12"
    )
    try:
        return max(2, int(raw))
    except (TypeError, ValueError):
        return 12


def make_state(login: str) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": login,
            "nonce": secrets.token_hex(8),
            "iat": now,
            "exp": now + timedelta(seconds=STATE_TTL_SECONDS),
            "type": "google_oauth_state",
        },
        jwt_key(),
        algorithm=ALGORITHM,
    )


def verify_state(state: str) -> str:
    try:
        payload = jwt.decode(state, jwt_key(), algorithms=[ALGORITHM])
    except jwt.PyJWTError as exc:
        raise ValueError("Invalid or expired Google OAuth state") from exc
    if payload.get("type") != "google_oauth_state" or not payload.get("sub"):
        raise ValueError("Invalid Google OAuth state")
    return str(payload["sub"])


def auth_url(login: str) -> str:
    params = {
        "client_id": client_id(),
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "scope": SCOPES,
        "state": make_state(login),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
    }
    return f"{AUTH_URL}?{urlencode(params)}"


async def exchange_code(code: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            TOKEN_URL,
            data={
                "code": code,
                "client_id": client_id(),
                "client_secret": client_secret(),
                "redirect_uri": redirect_uri(),
                "grant_type": "authorization_code",
            },
        )
        response.raise_for_status()
        return dict(response.json())


async def refresh_tokens(tokens: dict[str, Any]) -> dict[str, Any] | None:
    refresh_token = tokens.get("refresh_token")
    if not refresh_token:
        return None
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            TOKEN_URL,
            data={
                "client_id": client_id(),
                "client_secret": client_secret(),
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        if response.status_code >= 400:
            return None
        refreshed = dict(response.json())
    merged = dict(tokens)
    merged["access_token"] = refreshed.get("access_token", tokens.get("access_token"))
    merged["refresh_token"] = refreshed.get("refresh_token", refresh_token)
    merged["expiry"] = (
        datetime.now(UTC) + timedelta(seconds=int(refreshed.get("expires_in", 3600)))
    ).timestamp()
    return merged


def encrypt_tokens(tokens: dict[str, Any]) -> str:
    return encrypt(json.dumps(tokens))


def decrypt_tokens(encrypted: str | None) -> dict[str, Any] | None:
    raw = decrypt(encrypted) if encrypted else None
    if not raw:
        return None
    try:
        tokens = json.loads(raw)
        return tokens if isinstance(tokens, dict) else None
    except ValueError:
        return None


async def user_email(access_token: str) -> str:
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(
            USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"}
        )
        response.raise_for_status()
        return str(dict(response.json()).get("email") or "")


async def valid_access_token(user: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Return a usable access token, refreshing (and persisting) when needed."""
    tokens = decrypt_tokens(user.get("google_tokens_enc"))
    if not tokens or not tokens.get("access_token"):
        raise RuntimeError("Google account is not connected")
    expiry = float(tokens.get("expiry") or 0)
    if expiry > (datetime.now(UTC).timestamp() + 60):
        return str(tokens["access_token"]), tokens
    refreshed = await refresh_tokens(tokens)
    if not refreshed or not refreshed.get("access_token"):
        raise RuntimeError("Google access token could not be refreshed")
    encrypted = encrypt_tokens(refreshed)
    await users.set_google(
        str(user["login"]), str(user.get("google_email") or ""), encrypted
    )
    return str(refreshed["access_token"]), refreshed


def _week_bounds() -> tuple[str, str]:
    tz = ZoneInfo(timezone_name())
    now = datetime.now(tz)
    monday = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    end = monday + timedelta(days=14)
    return monday.isoformat(), end.isoformat()


def _event_time(value: dict[str, Any]) -> str:
    return str(value.get("dateTime") or value.get("date") or "")


async def calendar_events(user: dict[str, Any]) -> list[dict[str, Any]]:
    token, _ = await valid_access_token(user)
    time_min, time_max = _week_bounds()
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(
            CALENDAR_URL,
            headers={"Authorization": f"Bearer {token}"},
            params={
                "timeMin": time_min,
                "timeMax": time_max,
                "singleEvents": "true",
                "orderBy": "startTime",
                "maxResults": 100,
            },
        )
        response.raise_for_status()
        items = dict(response.json()).get("items") or []
    events: list[dict[str, Any]] = []
    for item in items:
        start, end = item.get("start") or {}, item.get("end") or {}
        events.append(
            {
                "id": str(item.get("id") or ""),
                "title": str(item.get("summary") or "(No title)"),
                "start": _event_time(start),
                "end": _event_time(end),
                "all_day": "date" in start,
                "location": str(item.get("location") or ""),
                "description": str(item.get("description") or ""),
                "html_link": str(item.get("htmlLink") or ""),
                "source": "google",
            }
        )
    return events


async def create_calendar_event(user: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    if not user.get("google_tokens_enc"):
        return {"success": False, "skipped": True, "detail": "Google is not connected"}
    token, _ = await valid_access_token(user)
    title = str(payload.get("title") or payload.get("summary") or "Sapient-AI meeting").strip()
    date = str(payload.get("date") or "").strip()
    start_time = str(payload.get("start_time") or "").strip()
    end_time = str(payload.get("end_time") or "").strip()
    tz = timezone_name()
    if date and start_time:
        start: dict[str, Any] = {"dateTime": f"{date}T{start_time[:5]}:00", "timeZone": tz}
        if not end_time:
            hour, minute = (int(part) for part in start_time[:5].split(":"))
            end_time = f"{(hour + 1) % 24:02d}:{minute:02d}"
        end: dict[str, Any] = {"dateTime": f"{date}T{end_time[:5]}:00", "timeZone": tz}
    elif date:
        start = {"date": date}
        end = {"date": (datetime.fromisoformat(date) + timedelta(days=1)).strftime("%Y-%m-%d")}
    else:
        raise ValueError("date is required to create a calendar event")
    body = {
        "summary": title,
        "location": str(payload.get("location") or ""),
        "description": str(payload.get("description") or "Created by Sapient-AI"),
        "start": start,
        "end": end,
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            CALENDAR_URL,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json=body,
        )
        response.raise_for_status()
        created = dict(response.json())
    return {
        "success": True,
        "skipped": False,
        "id": str(created.get("id") or ""),
        "html_link": str(created.get("htmlLink") or ""),
        "title": title,
    }


async def delete_calendar_event(user: dict[str, Any], event_id: str) -> dict[str, Any]:
    """Remove a single calendar event so demo fixtures can be cleaned up."""
    if not user.get("google_tokens_enc"):
        return {"success": False, "skipped": True, "detail": "Google is not connected"}
    safe_id = quote(str(event_id or "").strip(), safe="")
    if not safe_id:
        raise ValueError("event_id is required")
    token, _ = await valid_access_token(user)
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.delete(
            f"{CALENDAR_URL}/{safe_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        if response.status_code == 404:
            return {"success": False, "event_id": event_id, "detail": "Event not found"}
        response.raise_for_status()
    return {"success": True, "deleted": True, "event_id": event_id}


def _decode_body(payload: dict[str, Any]) -> str:
    body_obj = payload.get("body")
    data = (body_obj.get("data") if isinstance(body_obj, dict) else None) or payload.get("data")
    if not data:
        return ""
    try:
        return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode(
            "utf-8", errors="replace"
        )
    except Exception:  # noqa: BLE001 - malformed MIME must not drop the event
        return ""


def _strip_html(raw_html: str) -> str:
    cleaned = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw_html)
    cleaned = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</tr>", "\n", cleaned)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    return re.sub(r"[ \t\r\f\v]+", " ", cleaned).strip()


def _extract_mime(payload: dict[str, Any], target_mime: str) -> str:
    if str(payload.get("mimeType") or "").lower() == target_mime:
        text = _decode_body(payload).strip()
        if text:
            return text
    for part in payload.get("parts") or []:
        text = _extract_mime(part, target_mime)
        if text:
            return text
    return ""


def _extract_text(payload: dict[str, Any]) -> str:
    plain = _extract_mime(payload, "text/plain")
    if plain:
        return plain
    raw_html = _extract_mime(payload, "text/html")
    if raw_html:
        return _strip_html(raw_html)
    return _decode_body(payload).strip()


def _headers(message: dict[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    for header in (message.get("payload") or {}).get("headers") or []:
        name = str(header.get("name") or "").lower()
        if name in {"subject", "from", "to", "date"}:
            result[name] = str(header.get("value") or "")
    return result


async def _fetch_message(token: str, message_id: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(
            f"{GMAIL_URL}/messages/{message_id}",
            headers={"Authorization": f"Bearer {token}"},
            params={"format": "full"},
        )
        response.raise_for_status()
        message = dict(response.json())
    headers = _headers(message)
    from_name, from_address = parseaddr(headers.get("from", ""))
    to_line = headers.get("to", "")
    receivers = [parseaddr(item)[1] for item in to_line.split(",") if parseaddr(item)[1]]
    body = _extract_text(message.get("payload") or {}) or html.unescape(
        str(message.get("snippet") or "")
    ).strip()
    timestamp = headers.get("date") or ""
    try:
        moment = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        timestamp = moment.astimezone(UTC).isoformat().replace("+00:00", "Z")
    except ValueError:
        timestamp = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    return {
        "source": "email",
        "message_id": message_id,
        "from_name": from_name or from_address or "Unknown",
        "from_address": from_address,
        "to": receivers,
        "subject": headers.get("subject") or "(No subject)",
        "body": body,
        "timestamp": timestamp,
    }


async def poll_once() -> int:
    """Poll unread Gmail for every connected user; returns the ingest count."""
    count = 0
    for user in await users.users_with_google():
        login = str(user.get("login") or "")
        try:
            token, _ = await valid_access_token(user)
            async with httpx.AsyncClient(timeout=20.0) as client:
                response = await client.get(
                    f"{GMAIL_URL}/messages",
                    headers={"Authorization": f"Bearer {token}"},
                    params={"labelIds": "UNREAD", "maxResults": 10, "q": "newer_than:2d"},
                )
                response.raise_for_status()
                message_ids = [
                    str(item.get("id") or "")
                    for item in dict(response.json()).get("messages") or []
                ]
            for message_id in message_ids:
                if not message_id:
                    continue
                names = db.collection_names()
                seen_key = f"{login}:{message_id}"
                if await db.store().get(names["gmail_seen"], "message_id", seen_key):
                    continue
                payload = await _fetch_message(token, message_id)
                payload["owner_login"] = login
                await db.store().upsert(
                    names["gmail_seen"],
                    "message_id",
                    {
                        "message_id": seen_key,
                        "gmail_id": message_id,
                        "owner_login": login,
                        "seen_at": datetime.now(UTC).isoformat(),
                    },
                )
                try:
                    async with httpx.AsyncClient(timeout=20.0) as client:
                        forwarded = await client.post(
                            email_webhook(),
                            headers={"Content-Type": "application/json"},
                            json=payload,
                        )
                        forwarded.raise_for_status()
                except httpx.HTTPError:
                    log.warning("Gmail webhook unavailable; using local ingest for %s", message_id)
                    await ingest.process_event(payload, "email")
                count += 1
        except Exception as exc:  # noqa: BLE001 - one broken account must not stop the poller
            log.warning("Gmail poll failed for %s: %s", login, exc)
    return count


async def poll_forever(stop: asyncio.Event) -> None:
    interval = poll_interval_seconds()
    # Let the API finish bootstrapping, but keep the first live poll fast.
    try:
        await asyncio.wait_for(stop.wait(), timeout=min(5, interval))
        return
    except asyncio.TimeoutError:
        pass
    while not stop.is_set():
        try:
            await poll_once()
        except Exception as exc:  # noqa: BLE001 - the poller must never die
            log.warning("Gmail poller iteration failed: %s", exc)
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue
