"""HTTP client for the Baileys WhatsApp bridge.

The bridge owns the WhatsApp protocol and exposes a tiny HTTP surface
(`/health`, `/status`, `/send`). This module only sends outbound messages and
reports bridge health; it never imports Baileys itself.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

from .errors import sanitize_error


def bridge_url() -> str:
    return os.environ.get("SAPIENT_WA_URL", "http://localhost:3001").rstrip("/")


async def send_message(jid: str, text: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{bridge_url()}/send", json={"jid": jid, "text": text}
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
