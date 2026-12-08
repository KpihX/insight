"""Deterministic demo seed and reset.

Following the stock-ai demo philosophy: a reset always returns the system to a
known baseline (seed directories + baseline events), never to an empty,
undefined state. The sapient-ai contract keeps the three MongoDB collections and
the idempotent business keys used by the original n8n workflows.
"""

from __future__ import annotations

import json
from typing import Any

from ..config import get_config, seed_path
from . import db


def _read_json(path: Any) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, list) else []


def seed_files() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    cfg = get_config().get("seed", {})
    directory = seed_path("directory_path")
    staff = _read_json(directory / "staff_directory.json")
    family = _read_json(directory / "family_directory.json")
    events = _read_json(seed_path("events_file") or directory.parent / "school_events.json")
    return staff, family, events


def _event_key(original_id: str, owner_login: str) -> str:
    """Tenant-safe storage key; the admin baseline keeps the published ids."""
    return original_id if owner_login == "admin" else f"{original_id}-{owner_login}"


def _owned(events: list[dict[str, Any]], owner_login: str) -> list[dict[str, Any]]:
    return [e for e in events if str(e.get("owner_login") or "admin") == owner_login]


async def seed(owner_login: str = "admin") -> dict[str, int]:
    names = db.collection_names()
    store = db.store()
    staff, family, events = seed_files()
    for collection, key, rows in (
        (names["staff"], "staff_id", staff),
        (names["family"], "family_id", family),
    ):
        for row in rows:
            await store.upsert(collection, key, row)
    for row in events:
        document = dict(row)
        document["owner_login"] = owner_login
        original_id = str(document.get("original_id") or "")
        document["original_id"] = _event_key(original_id, owner_login)
        await store.upsert(names["events"], "original_id", document)
    return {"staff": len(staff), "families": len(family), "events": len(events)}


async def reset(*, with_seed: bool = True, owner_login: str = "admin") -> dict[str, int]:
    """Reset only the caller's events; directories and other tenants stay intact."""
    names = db.collection_names()
    store = db.store()
    for event in _owned(await store.all(names["events"]), owner_login):
        await store.delete(names["events"], "original_id", str(event.get("original_id") or ""))
    if with_seed:
        return await seed(owner_login)
    return {"staff": 0, "families": 0, "events": 0}


async def ensure_seeded() -> dict[str, int] | None:
    """Seed the admin baseline only when the admin has no events (at startup)."""
    names = db.collection_names()
    if _owned(await db.store().all(names["events"]), "admin"):
        return None
    return await seed("admin")
