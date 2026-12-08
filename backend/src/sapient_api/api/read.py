"""Read-side projections for the published dashboard API.

The deduplication rule (archived > handled > new, then latest timestamp) and
the calendar_patch fallback mirror the shipped n8n Code nodes exactly so the
frontend sees the same contract regardless of which runtime serves it.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from .ingest import resolve_calendar_patch

_STATUS_RANK = {"archived": 3, "handled": 2, "new": 1}


def _timestamp_score(event: dict[str, Any]) -> float:
    scores: list[float] = []
    for key in ("archived_at", "handled_at", "received_at", "classified_at", "timestamp"):
        value = event.get(key)
        if not value:
            continue
        try:
            scores.append(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp())
        except ValueError:
            continue
    return max(scores) if scores else 0.0


def _better(current: dict[str, Any] | None, candidate: dict[str, Any]) -> dict[str, Any]:
    if current is None:
        return candidate
    current_rank = _STATUS_RANK.get(str(current.get("status") or "new"), 0)
    candidate_rank = _STATUS_RANK.get(str(candidate.get("status") or "new"), 0)
    if current_rank != candidate_rank:
        return candidate if candidate_rank > current_rank else current
    return candidate if _timestamp_score(candidate) >= _timestamp_score(current) else current


def dedupe(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for event in events:
        key = str(event.get("original_id") or "")
        if key:
            by_id[key] = _better(by_id.get(key), event)
    return list(by_id.values())


def _visible(events: list[dict[str, Any]], staff_id: str | None) -> list[dict[str, Any]]:
    return [
        event
        for event in dedupe(events)
        if str(event.get("status") or "new") != "archived"
        and (
            not staff_id
            or not event.get("receivers")
            or staff_id in (event.get("receivers") or [])
            or str(event.get("source_system") or "") in {"whatsapp", "imap", "gmail"}
        )
    ]


def _local_time(value: Any) -> str:
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return ""
    return moment.astimezone(ZoneInfo("Europe/Paris")).strftime("%I:%M %p")


def build_brief(
    events: list[dict[str, Any]],
    staff: list[dict[str, Any]],
    role: str | None,
    staff_id: str | None,
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    relevant = _visible(events, staff_id)
    active = [e for e in relevant if str(e.get("status") or "new") == "new"]
    urgent = sum(1 for e in active if e.get("urgent") is True)
    important = sum(1 for e in active if e.get("important") is True)
    deadlines = sum(
        1 for e in active if e.get("category") in {"deadline_or_form", "schedule_change"}
    )
    count = len(active)
    focus: list[str] = []
    if urgent:
        focus.append(f"{urgent} urgent item{'s' if urgent > 1 else ''} need attention.")
    if deadlines:
        focus.append(
            f"{deadlines} deadline or schedule item{'s' if deadlines > 1 else ''} require review."
        )
    if important > urgent:
        extra = important - urgent
        focus.append(f"{extra} additional important item{'s' if extra > 1 else ''} should stay visible today.")
    if user is not None:
        full_name = (
            f"{str(user.get('first_name') or '').strip()} "
            f"{str(user.get('last_name') or '').strip()}"
        ).strip()
        name = full_name or str(user.get("login") or "").strip() or "Admin"
    else:
        # Legacy callers without an authenticated account keep the staff label.
        person = next((s for s in staff if s.get("staff_id") == staff_id), None)
        name = person.get("name") if person else ("Admin" if role == "admin" else None)
    reference = max((e.get("timestamp") for e in relevant), default=None)
    try:
        moment = datetime.fromisoformat(str(reference).replace("Z", "+00:00"))
        date_label = moment.strftime("%A, %B ") + str(moment.day)
    except (ValueError, TypeError):
        moment = datetime.now(UTC)
        date_label = moment.strftime("%A, %B ") + str(moment.day)
    return {
        "greeting": f"Good morning, {name}." if name else "Good morning.",
        "date_label": date_label,
        "summary": f"{count} item{'s' if count != 1 else ''} need your attention today.",
        "stats": {"urgent": urgent, "important": important, "deadlines": deadlines},
        "focus": focus[:3],
    }


def build_feed(
    events: list[dict[str, Any]],
    staff_id: str | None,
    role: str | None,
    categories: list[str] | None,
    action_required: bool | None,
    limit: int,
) -> list[dict[str, Any]]:
    relevant = _visible(events, staff_id)
    if categories:
        relevant = [e for e in relevant if e.get("category") in categories]
    if action_required is not None:
        relevant = [e for e in relevant if bool(e.get("action_required")) is action_required]
    relevant.sort(key=_timestamp_score, reverse=True)
    items: list[dict[str, Any]] = []
    for event in relevant[: max(1, min(limit, 200))]:
        stored = (event.get("assist") or {}).get("calendar_patch") or {}
        patch = resolve_calendar_patch(
            stored,
            f"{event.get('subject') or ''}\n{event.get('content') or ''}",
            event.get("timestamp"),
        )
        sender_group = event.get("sender_group")
        sender_label = (
            "Parent Channel"
            if sender_group == "parent"
            else str(event.get("sender_name") or role or "School Channel")
        )
        items.append(
            {
                "id": event.get("original_id"),
                "category": event.get("category") or "general",
                "urgent": bool(event.get("urgent")),
                "important": bool(event.get("important")),
                "action_required": bool(event.get("action_required")),
                "title": event.get("subject")
                or f"{event.get('sender_name') or 'Unknown sender'} — {event.get('category')}",
                "summary": event.get("summary") or "",
                "sender_label": sender_label,
                "time_label": _local_time(event.get("timestamp") or event.get("received_at")),
                "status": event.get("status") or "new",
                "primary_action": "Handled",
                "secondary_action": "Archive",
                "assist": {"calendar_patch": patch},
            }
        )
    return items


def build_detail(event: dict[str, Any]) -> dict[str, Any]:
    stored = (event.get("assist") or {}).get("calendar_patch") or {}
    patch = resolve_calendar_patch(
        stored,
        f"{event.get('subject') or ''}\n{event.get('content') or ''}",
        event.get("timestamp"),
    )
    status = event.get("status") or "new"
    return {
        "id": event.get("original_id"),
        "category": event.get("category") or "general",
        "urgent": bool(event.get("urgent")),
        "important": bool(event.get("important")),
        "action_required": bool(event.get("action_required")),
        "status": status,
        "title": event.get("subject")
        or f"{event.get('sender_name') or 'Unknown sender'} — {event.get('category')}",
        "summary": event.get("summary") or "",
        "sender": {
            "name": str(event.get("sender_name") or "Unknown"),
            "group": str(event.get("sender_group") or "unknown"),
            "contact": str(event.get("sender_contact") or ""),
        },
        "receivers": event.get("receivers") or [],
        "subject": event.get("subject"),
        "content": event.get("content") or "",
        "timestamp": event.get("timestamp"),
        "suggested_reply": event.get("suggested_reply"),
        "assist": {"calendar_patch": patch},
        "history": ["Event received", "AI classified", f"Current status: {status}"],
    }
