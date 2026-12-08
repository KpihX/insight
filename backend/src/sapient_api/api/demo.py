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


async def seed() -> dict[str, int]:
    names = db.collection_names()
    store = db.store()
    staff, family, events = seed_files()
    for collection, key, rows in (
        (names["staff"], "staff_id", staff),
        (names["family"], "family_id", family),
        (names["events"], "original_id", events),
    ):
        for row in rows:
            await store.upsert(collection, key, row)
    return {"staff": len(staff), "families": len(family), "events": len(events)}


async def reset(*, with_seed: bool = True) -> dict[str, int]:
    names = db.collection_names()
    store = db.store()
    for collection in names.values():
        await store.clear(collection)
    if with_seed:
        return await seed()
    return {"staff": 0, "families": 0, "events": 0}


async def ensure_seeded() -> dict[str, int] | None:
    """Seed only when the event collection is empty (used at startup)."""
    names = db.collection_names()
    if await db.store().all(names["events"]):
        return None
    return await seed()
