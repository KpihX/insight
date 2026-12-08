"""Normalization, enrichment and persistence of incoming school events.

The pipeline mirrors the shipped n8n Code nodes so the FastAPI service and the
n8n workflows produce the same storage contract:

    source -> normalize -> pre-classify -> inference -> finalize -> MongoDB
"""

from __future__ import annotations

import os
import re
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from . import db
from .classifier import classify

_MONTHS = {
    "january": "01", "february": "02", "march": "03", "april": "04",
    "may": "05", "june": "06", "july": "07", "august": "08",
    "september": "09", "october": "10", "november": "11", "december": "12",
    # French month names (accented and ASCII forms) for live FR messages.
    "janvier": "01", "février": "02", "fevrier": "02", "mars": "03",
    "avril": "04", "mai": "05", "juin": "06", "juillet": "07",
    "août": "08", "aout": "08", "septembre": "09", "octobre": "10",
    "novembre": "11", "décembre": "12", "decembre": "12",
}
_WEEKDAYS = {
    "monday": 0, "lundi": 0, "tuesday": 1, "mardi": 1,
    "wednesday": 2, "mercredi": 2, "thursday": 3, "jeudi": 3,
    "friday": 4, "vendredi": 4, "saturday": 5, "samedi": 5,
    "sunday": 6, "dimanche": 6,
}
_MONTH_NAMES = "|".join(sorted(_MONTHS, key=len, reverse=True))
_WEEKDAY_NAMES = "|".join(sorted(_WEEKDAYS, key=len, reverse=True))
_TIME_24H = re.compile(r"^(\d{1,2})(?::(\d{2}))?\s*(AM|PM)$", re.IGNORECASE)
_TIME_TOKEN = re.compile(
    r"(?<!\d)(?:(?P<ampm>\d{1,2})(?::(?P<ampm_min>\d{2}))?\s*(?P<period>[ap]\.?m\.?)"
    r"|(?P<hour24>\d{1,2})\s*[:hH]\s*(?P<min24>\d{2})"
    r"|(?P<hour_h>\d{1,2})\s*[hH])(?!\d)",
    re.IGNORECASE,
)
_RANGE_CONNECTOR = re.compile(
    r"^\s*(?:to|à|a|au|jusqu'?à|until|through|[-–—])\s*$", re.IGNORECASE
)
_DATE_MONTH_FIRST = re.compile(
    rf"\b(?:(?P<wd1>{_WEEKDAY_NAMES})\s*,?\s+)?(?P<month1>{_MONTH_NAMES})\s+"
    rf"(?P<day1>\d{{1,2}})(?:,?\s+(?P<year1>\d{{4}}))?\b",
    re.IGNORECASE,
)
_DATE_DAY_FIRST = re.compile(
    rf"\b(?:(?P<wd2>{_WEEKDAY_NAMES})\s*,?\s+)?(?P<day2>\d{{1,2}})\s+"
    rf"(?P<month2>{_MONTH_NAMES})(?:\s+(?P<year2>\d{{4}}))?\b",
    re.IGNORECASE,
)
_DATE_ISO = re.compile(r"\b(?P<iso_year>\d{4})-(?P<iso_month>\d{2})-(?P<iso_day>\d{2})\b")
_DATE_WEEKDAY = re.compile(rf"\b(?P<weekday>{_WEEKDAY_NAMES})\b", re.IGNORECASE)
_DATE_RELATIVE = re.compile(
    r"\b(?P<relative>day after tomorrow|après-demain|apres-demain|aujourd'?hui|"
    r"tomorrow|demain|tonight|ce soir|today)\b",
    re.IGNORECASE,
)
_SCHEDULE_SIGNAL = re.compile(
    r"\b(meetings?|rendez[- ]?vous|rdv|réunions?|reunions?|sync(?:s|ing)?|"
    r"reviews?|revues?|calls?|classes?|exams?|examen|appointments?|entretiens?|cours|"
    r"démo|demo|point|appel|lessons?|le[çc]on|s[ée]ances?|conf[ée]rences?|"
    r"workshops?|seminars?|interviews?|timetables?|schedules?|planning|"
    r"emploi du temps|briefings?)\b",
    re.IGNORECASE,
)
_CHANGE_SIGNAL = re.compile(
    r"\b(changes?|changed|reschedul\w*|postpon\w*|cancel\w*|moved?|"
    r"switch\w*|replac\w*|updat\w*|shift\w*|report\w*|d[ée]cal\w*|"
    r"annul\w*|modifi\w*|remplac\w*|changement|horaires?|timetables?)\b",
    re.IGNORECASE,
)
_LOCATION_LABEL = re.compile(
    r"\b(Google Meet|Microsoft Teams|Zoom|Teams|Meet|Skype|"
    r"Amphithéâtre|Amphitheatre|Amphi|Salle|Room|Lab|Library|Hall|Office|Online)\b",
    re.IGNORECASE,
)
_ROOM_CODE = re.compile(r"^\s+([A-Z0-9][A-Z0-9#-]*)")
_GENERIC_LOCATIONS = {
    "amphi", "amphithéâtre", "amphitheatre", "hall", "lab",
    "library", "office", "room", "salle",
}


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


def _reference_date(reference: Any = None) -> date:
    """Resolve relative words against the event timestamp, not wall-clock now."""
    moment: datetime | None = None
    if isinstance(reference, datetime):
        moment = reference
    elif isinstance(reference, date):
        moment = datetime(reference.year, reference.month, reference.day, tzinfo=UTC)
    else:
        text = str(reference or "").strip()
        if text:
            try:
                moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                moment = None
        if moment is None:
            moment = datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    try:
        return moment.astimezone(
            ZoneInfo(os.environ.get("SAPIENT_TIMEZONE", "Europe/Paris"))
        ).date()
    except Exception:  # noqa: BLE001 - an unknown timezone must not drop an event
        return moment.date()


def _time_value(match: re.Match[str]) -> str | None:
    period = match.group("period")
    if period:
        hour = int(match.group("ampm"))
        minute = int(match.group("ampm_min") or 0)
        period = period.replace(".", "").upper()
        if period == "AM" and hour == 12:
            hour = 0
        elif period == "PM" and hour != 12:
            hour += 12
    else:
        hour = int(match.group("hour24") or match.group("hour_h") or "0")
        minute = int(match.group("min24") or 0)
    if hour > 23 or minute > 59:
        return None
    return f"{hour:02d}:{minute:02d}"


def _times(haystack: str) -> list[tuple[re.Match[str], str]]:
    found: list[tuple[re.Match[str], str]] = []
    for match in _TIME_TOKEN.finditer(haystack):
        value = _time_value(match)
        if value:
            found.append((match, value))
    return found


def _plus_hour(value: str) -> str:
    hour, minute = (int(part) for part in value.split(":"))
    total = (hour * 60 + minute + 60) % (24 * 60)
    return f"{total // 60:02d}:{total % 60:02d}"


def _is_range(first: re.Match[str], second: re.Match[str], haystack: str) -> bool:
    between = haystack[first.end() : second.start()]
    return len(between) <= 24 and bool(_RANGE_CONNECTOR.match(between))


def _find_date(haystack: str, reference: date) -> tuple[str | None, bool]:
    """Return (YYYY-MM-DD, weekday_was_explicit) from EN or FR text."""
    for pattern, day_key, month_key, year_key, weekday_key in (
        (_DATE_MONTH_FIRST, "day1", "month1", "year1", "wd1"),
        (_DATE_DAY_FIRST, "day2", "month2", "year2", "wd2"),
    ):
        match = pattern.search(haystack)
        if not match:
            continue
        month = _MONTHS.get(match.group(month_key).lower())
        if not month:
            continue
        day = int(match.group(day_key))
        year = int(match.group(year_key)) if match.group(year_key) else reference.year
        try:
            resolved = date(year, int(month), day)
        except ValueError:
            continue
        return resolved.isoformat(), bool(match.group(weekday_key))
    match = _DATE_ISO.search(haystack)
    if match:
        try:
            return (
                date(
                    int(match.group("iso_year")),
                    int(match.group("iso_month")),
                    int(match.group("iso_day")),
                ).isoformat(),
                False,
            )
        except ValueError:
            pass
    match = _DATE_RELATIVE.search(haystack)
    if match:
        word = str(match.group("relative")).lower()
        offset = 0
        if word.startswith("tomorrow") or word == "demain":
            offset = 1
        elif word.startswith("apr"):
            offset = 2
        return (reference + timedelta(days=offset)).isoformat(), False
    match = _DATE_WEEKDAY.search(haystack)
    if match:
        target = _WEEKDAYS[str(match.group("weekday")).lower()]
        return (reference + timedelta(days=(target - reference.weekday()) % 7)).isoformat(), True
    return None, False


def _find_location(haystack: str) -> str | None:
    """Extract a room label or platform (Room B204, Salle A101, Zoom, ...)."""
    for match in _LOCATION_LABEL.finditer(haystack):
        label = match.group(1)
        code = _ROOM_CODE.match(haystack[match.end() :])
        suffix = f" {code.group(1)}" if code else ""
        generic = label.lower() in _GENERIC_LOCATIONS
        if generic and not suffix:
            preceding = haystack[max(0, match.start() - 14) : match.start()].lower()
            if not label[:1].isupper() or not re.search(
                r"\b(?:in|at|en|dans|au|à|the)\s*$", preceding
            ):
                continue
        return f"{label}{suffix}"
    return None


def calendar_patch_from_text(text: str, reference: Any = None) -> dict[str, Any]:
    """Deterministic EN/FR calendar extraction used as the model safety net.

    A model can omit ``assist.calendar_patch`` or set ``should_render=false`` on
    a perfectly clear scheduling message. This parser keeps the live WhatsApp,
    Gmail and n8n flows demo-ready by recovering the patch from the message
    itself, including relative dates resolved against the event timestamp.
    """
    haystack = str(text or "").strip()
    if not haystack:
        return {"should_render": False}
    found_date, weekday_explicit = _find_date(haystack, _reference_date(reference))
    times = _times(haystack)
    if not found_date or not times:
        return {"should_render": False}
    location = _find_location(haystack)
    explicit_range = len(times) > 1 and _is_range(times[0][0], times[1][0], haystack)
    if not (
        _SCHEDULE_SIGNAL.search(haystack)
        or location
        or weekday_explicit
        or explicit_range
    ):
        return {"should_render": False}
    start = times[0][1]
    patch: dict[str, Any] = {
        "should_render": True,
        "patch_type": "schedule_change" if _CHANGE_SIGNAL.search(haystack) else "meeting",
        "date": found_date,
        "start_time": start,
        "end_time": times[1][1] if explicit_range else _plus_hour(start),
        "title": haystack.split("\n")[0].strip()[:160] or "Meeting",
    }
    if location:
        patch["location"] = location
    return patch


def _coerce_time(value: Any) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    converted = to_24h(text)
    if converted:
        return converted
    match = _TIME_TOKEN.fullmatch(text)
    return _time_value(match) if match else None


def _coerce_date(value: Any, reference: Any = None) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    if _DATE_ISO.fullmatch(text):
        return text
    found, _ = _find_date(text, _reference_date(reference))
    return found


def resolve_calendar_patch(
    base: dict[str, Any] | None,
    text: str,
    reference: Any = None,
) -> dict[str, Any]:
    """Validate and complete a model patch with deterministic extraction.

    Model values win when valid, but a missing/invalid/should_render=false patch
    on a clear scheduling message is replaced by the deterministic result.
    """
    fallback = calendar_patch_from_text(text, reference)
    usable = isinstance(base, dict) and base.get("should_render") is True
    source: dict[str, Any] = dict(base) if usable else dict(fallback)
    date_value = _coerce_date(source.get("date"), reference) or _coerce_date(
        fallback.get("date"), reference
    )
    start = _coerce_time(source.get("start_time")) or _coerce_time(fallback.get("start_time"))
    if not date_value or not start:
        return {"should_render": False}
    end = _coerce_time(source.get("end_time")) or _coerce_time(fallback.get("end_time"))
    patch_type = str(source.get("patch_type") or "meeting").lower()
    return {
        "should_render": True,
        "patch_type": "schedule_change" if patch_type == "schedule_change" else "meeting",
        "date": date_value,
        "start_time": start,
        "end_time": end or _plus_hour(start),
        "title": str(source.get("title") or fallback.get("title") or "Meeting").strip()[:160],
        "location": str(source.get("location") or fallback.get("location") or "").strip(),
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
    resolved = resolve_calendar_patch(patch, text, enriched.get("timestamp"))
    patch = {
        "should_render": bool(resolved.get("should_render")),
        "patch_type": resolved.get("patch_type") or "meeting",
        "date": resolved.get("date"),
        "start_time": resolved.get("start_time"),
        "end_time": resolved.get("end_time"),
        "title": resolved.get("title") or enriched.get("subject") or "Meeting",
        "location": resolved.get("location") or "",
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
