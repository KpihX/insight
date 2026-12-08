"""HTTP client for the Baileys WhatsApp bridge.

The bridge owns the WhatsApp protocol and exposes a tiny HTTP surface
(`/health`, `/status`, `/send`). This module only sends outbound messages and
reports bridge health; it never imports Baileys itself.
"""

from __future__ import annotations

import os
import re
from typing import Any

import httpx

from .errors import sanitize_error


def bridge_url() -> str:
    return os.environ.get("SAPIENT_WA_URL", "http://localhost:3001").rstrip("/")


def safe_login(login: str) -> str:
    """Mirror the bridge's path-sanitisation so URLs always match state dirs."""
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", str(login or "admin"))[:64]
    return safe or "admin"


def session_url(login: str, action: str) -> str:
    return f"{bridge_url()}/sessions/{safe_login(login)}/{action}"


async def session_status(login: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=6.0) as client:
        response = await client.get(session_url(login, "status"))
        response.raise_for_status()
        return dict(response.json())


async def connect(login: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(session_url(login, "connect"), json={})
        response.raise_for_status()
        return dict(response.json())


async def session_qr(login: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=6.0) as client:
        response = await client.get(session_url(login, "qr"))
        response.raise_for_status()
        return dict(response.json())


async def disconnect(login: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(session_url(login, "disconnect"), json={})
        response.raise_for_status()
        return dict(response.json())


async def send_message(jid: str, text: str, owner_login: str = "admin") -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            session_url(owner_login, "send"), json={"jid": jid, "text": text}
        )
        response.raise_for_status()
        return dict(response.json())


async def health() -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(f"{bridge_url()}/health")
            response.raise_for_status()
            return dict(response.json())
    except Exception as exc:  # noqa: BLE001 - health must never raise
        return {"status": "unavailable", "error": sanitize_error(exc)}
