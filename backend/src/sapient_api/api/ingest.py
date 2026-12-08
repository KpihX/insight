"""Normalization, enrichment and persistence of incoming school events.

The pipeline mirrors the shipped n8n Code nodes so the FastAPI service and the
n8n workflows produce the same storage contract:

    source -> normalize -> pre-classify -> inference -> finalize -> MongoDB
"""

from __future__ import annotations

import os
import re
import uuid
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from . import db
from .classifier import classify

_MONTHS = {
    "january": "01", "february": "02", "march": "03", "april": "04",
    "may": "05", "june": "06", "july": "07", "august": "08",
    "september": "09", "october": "10", "november": "11", "december": "12",
}
_TIME_24H = re.compile(r"^(\d{1,2})(?::(\d{2}))?\s*(AM|PM)$", re.IGNORECASE)
_DATE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|"
    r"October|November|December)\s+(\d{1,2}),\s*(\d{4})\b",
    re.IGNORECASE,
)
_RANGE = re.compile(
    r"\bfrom\s+(\d{1,2}(?::\d{2})?\s*(?:AM|PM))\s+to\s+"
    r"(\d{1,2}(?::\d{2})?\s*(?:AM|PM))\b",
    re.IGNORECASE,
)
_AT = re.compile(r"\bat\s+(\d{1,2}(?::\d{2})?\s*(?:AM|PM))\b", re.IGNORECASE)


def _norm(value: Any) -> str:
    return str(value or "").strip().lower()


def _as_iso(value: Any) -> str:
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, UTC).isoformat().replace("+00:00", "Z")
    text = str(value or "").strip()
    if not text:
        return datetime.now(UTC).isoformat().replace("+00:00", "Z")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC).isoformat().replace("+00:00", "Z")
    except ValueError:
        return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def normalize_wa(payload: dict[str, Any]) -> dict[str, Any]:
    body = str(payload.get("body") or payload.get("text") or "").strip()
    group = bool(payload.get("groupId"))
    return {
        "source_system": "whatsapp",
        "source_channel": "group_messaging" if group else "direct",
        "sender_name": str(payload.get("fromName") or payload.get("from_name") or "Unknown"),
        "sender_contact": str(payload.get("from") or payload.get("sender_contact") or ""),
        "receivers": payload.get("receivers") or [],
        "subject": payload.get("subject"),
        "content": body,
        "timestamp": _as_iso(payload.get("timestamp")),
        "original_id": str(payload.get("messageId") or payload.get("original_id") or ""),
        "owner_login": str(payload.get("owner_login") or "admin"),
    }


def normalize_email(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "source_system": "imap",
        "source_channel": "mailbox",
        "sender_name": str(payload.get("from_name") or payload.get("sender_name") or "Unknown"),
        "sender_contact": str(payload.get("from_address") or payload.get("sender_contact") or ""),
        "receivers": payload.get("to") or payload.get("receivers") or [],
        "subject": payload.get("subject"),
        "content": str(payload.get("body") or payload.get("content") or ""),
        "timestamp": _as_iso(payload.get("timestamp")),
        "original_id": str(payload.get("message_id") or payload.get("original_id") or ""),
        "owner_login": str(payload.get("owner_login") or "admin"),
    }


def normalize_webhook(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "source_system": str(payload.get("source_system") or "school_portal"),
        "source_channel": str(payload.get("source_channel") or "webhook"),
        "sender_name": str(payload.get("sender_name") or "School Channel"),
        "sender_contact": str(payload.get("sender_contact") or ""),
        "receivers": payload.get("receivers") or [],
        "subject": payload.get("subject"),
        "content": str(payload.get("content") or payload.get("body") or ""),
        "timestamp": _as_iso(payload.get("timestamp")),
        "original_id": str(payload.get("original_id") or payload.get("message_id") or ""),
        "owner_login": str(payload.get("owner_login") or "admin"),
    }


def normalize(payload: dict[str, Any], source: str | None = None) -> dict[str, Any]:
    kind = (source or str(payload.get("source") or "webhook")).lower()
    if kind in {"whatsapp", "wa", "baileys"}:
        event = normalize_wa(payload)
    elif kind in {"email", "mail", "imap"}:
        event = normalize_email(payload)
    else:
        event = normalize_webhook(payload)
    if not event["original_id"]:
        event["original_id"] = f"{kind}-{uuid.uuid4().hex[:12]}"
    return event


def _staff_tokens(staff: dict[str, Any]) -> list[str]:
    return [
        staff.get("staff_id"),
        *(staff.get("contacts") or []),
        *(staff.get("aliases") or []),
    ]


def _family_tokens(family: dict[str, Any]) -> list[str]:
    return [
        family.get("family_id"),
        *(family.get("parent_names") or []),
        *(family.get("student_names") or []),
        *(family.get("parent_contacts") or []),
        *(family.get("aliases") or []),
    ]


def preclassify(
    event: dict[str, Any],
    staff_directory: list[dict[str, Any]],
    family_directory: list[dict[str, Any]],
) -> dict[str, Any]:
    sender_tokens = [event.get("sender_contact"), event.get("sender_name")]
    sender_group = "unknown"
    for token in sender_tokens:
        if not token:
            continue
        needle = _norm(token)
        staff_matches = [s for s in staff_directory if needle in {_norm(t) for t in _staff_tokens(s)}]
        if staff_matches:
            roles = {s.get("role") for s in staff_matches}
            sender_group = "teacher" if "teacher" in roles else "admin"
            break
        family_matches = [f for f in family_directory if needle in {_norm(t) for t in _family_tokens(f)}]
        if family_matches:
            sender_group = "parent"
            break
    if sender_group == "unknown" and any(sender_tokens):
        sender_group = "external"

    receivers: set[str] = set()
    for token in event.get("receivers") or []:
        needle = _norm(token)
        if needle == "*":
            receivers.update(str(s.get("staff_id")) for s in staff_directory if s.get("staff_id"))
            continue
        if needle == "teachers":
            receivers.update(
                str(s.get("staff_id"))
                for s in staff_directory
                if s.get("role") == "teacher" and s.get("staff_id")
            )
            continue
        if needle == "admin":
            receivers.update(
                str(s.get("staff_id"))
                for s in staff_directory
                if s.get("role") == "admin" and s.get("staff_id")
            )
            continue
        matches = [s for s in staff_directory if needle in {_norm(t) for t in _staff_tokens(s)}]
        if matches:
            receivers.update(str(s.get("staff_id")) for s in matches if s.get("staff_id"))
        else:
            receivers.add(str(token))

    timezone_name = os.environ.get("SAPIENT_TIMEZONE", "Europe/Paris")
    try:
        moment = datetime.fromisoformat(str(event["timestamp"]).replace("Z", "+00:00"))
        local = moment.astimezone(ZoneInfo(timezone_name))
    except Exception:  # noqa: BLE001 - a bad timestamp must not drop an event
        local = datetime.now(UTC).astimezone(ZoneInfo(timezone_name))
    temporal_context = {
        "message_timestamp_utc": event["timestamp"],
        "message_timestamp_local": local.strftime("%Y-%m-%d %H:%M ") + timezone_name,
        "reference_date": local.strftime("%Y-%m-%d"),
        "reference_weekday": local.strftime("%A"),
        "timezone": timezone_name,
    }
    enriched = dict(event)
    enriched.update(
        receivers=sorted(receivers),
        sender_group=sender_group,
        received_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        temporal_context=temporal_context,
        staff_directory=staff_directory,
    )
    return enriched


def to_24h(raw: str | None) -> str | None:
    if not raw:
        return None
    match = _TIME_24H.match(str(raw).strip())
    if not match:
        return None
    hour = int(match.group(1))
    minute = match.group(2) or "00"
    period = match.group(3).upper()
    if period == "AM" and hour == 12:
        hour = 0
    if period == "PM" and hour != 12:
        hour += 12
    return f"{hour:02d}:{minute}"


def calendar_patch_from_text(text: str) -> dict[str, Any]:
    haystack = str(text or "")
    if not re.search(r"\b(meeting|reunion|appointment)\b", haystack, re.IGNORECASE):
        return {"should_render": False}
    date_match = _DATE.search(haystack)
    if not date_match:
        return {"should_render": False}
    range_match = _RANGE.search(haystack)
    at_match = _AT.search(haystack)
    start = to_24h(range_match.group(1) if range_match else (at_match.group(1) if at_match else None))
    if not date_match or not start:
        return {"should_render": False}
    month = _MONTHS.get(date_match.group(1).lower())
    if not month:
        return {"should_render": False}
    end = to_24h(range_match.group(2)) if range_match else None
    return {
        "should_render": True,
        "patch_type": "meeting",
        "date": f"{date_match.group(3)}-{month}-{int(date_match.group(2)):02d}",
        "start_time": start,
        "end_time": end,
        "title": haystack.strip().split("\n")[0][:160] or "Meeting",
    }


def finalize(
    enriched: dict[str, Any],
    classification: dict[str, Any],
    staff_directory: list[dict[str, Any]],
) -> dict[str, Any]:
    explicit = [str(r) for r in (enriched.get("receivers") or []) if r]
    inferred = [str(r) for r in (classification.get("inferred_receivers") or []) if r]
    if explicit:
        receivers = explicit
    else:
        receivers = []
        for token in inferred:
            needle = _norm(token)
            matches = [
                str(s["staff_id"])
                for s in staff_directory
                if s.get("staff_id") and needle in {_norm(t) for t in _staff_tokens(s)}
            ]
            receivers.extend(matches or [token])

    text = f"{enriched.get('subject') or ''}\n{enriched.get('content') or ''}"
    meeting_signal = bool(re.search(r"\b(meeting|reunion)\b", text, re.IGNORECASE))
    mandatory_signal = bool(re.search(r"\b(mandatory|required|please attend)\b", text, re.IGNORECASE))
    category = str(classification.get("category") or "general")
    if category == "general" and meeting_signal:
        category = "administrative_notice"

    assist = classification.get("assist") or {}
    patch = assist.get("calendar_patch") if isinstance(assist, dict) else None
    if not isinstance(patch, dict) or patch.get("should_render") is not True:
        patch = calendar_patch_from_text(text)
    patch = {
        "should_render": bool(patch.get("should_render")),
        "patch_type": patch.get("patch_type") or "meeting",
        "date": patch.get("date"),
        "start_time": patch.get("start_time"),
        "end_time": patch.get("end_time"),
        "title": patch.get("title") or enriched.get("subject") or "Meeting",
    }

    classified = dict(enriched)
    classified.pop("staff_directory", None)
    classified.update(
        receivers=sorted(set(receivers)),
        category=category,
        urgent=bool(classification.get("urgent")),
        important=bool(classification.get("important")) or meeting_signal,
        action_required=bool(classification.get("action_required")) or (meeting_signal and mandatory_signal),
        status="new",
        handled_by=None,
        handled_at=None,
        archived_by=None,
        archived_at=None,
        action_note=None,
        summary=str(classification.get("summary") or "No summary returned by classifier."),
        classified_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        classifier_backend=str(classification.get("classifier_backend") or "unknown"),
        assist={"calendar_patch": patch},
    )
    return classified


async def process_event(payload: dict[str, Any], source: str | None = None) -> dict[str, Any]:
    names = db.collection_names()
    store = db.store()
    event = normalize(payload, source)
    staff, family = await store.all(names["staff"]), await store.all(names["family"])
    enriched = preclassify(event, staff, family)
    classification = await classify(enriched)
    record = finalize(enriched, classification, staff)
    await store.upsert(names["events"], "original_id", record)
    return record
