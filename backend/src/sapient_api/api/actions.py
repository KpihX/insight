"""Action API: handled / archive lifecycle for school events."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from . import db

_ALLOWED = {"handled", "archive"}


async def apply_action(
    event_id: str,
    action: str,
    actor_id: str,
    note: str,
    owner_login: str | None = None,
) -> dict[str, Any] | None:
    if action not in _ALLOWED:
        raise ValueError(f"Unsupported action '{action}'")
    names = db.collection_names()
    store = db.store()
    events = await store.all(names["events"])
    match = next(
        (
            e
            for e in events
            if str(e.get("original_id")) == event_id
            and (owner_login is None or str(e.get("owner_login") or "admin") == owner_login)
        ),
        None,
    )
    if match is None:
        return None
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    if action == "handled":
        match.update(status="handled", handled_by=actor_id or None, handled_at=now)
    else:
        match.update(status="archived", archived_by=actor_id or None, archived_at=now)
    if note:
        match["action_note"] = note
    await store.upsert(names["events"], "original_id", match)
    return match
