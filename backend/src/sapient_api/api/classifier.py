"""NVIDIA NIM inference through its OpenAI-compatible chat endpoint.

The model never touches storage. It receives one normalized event plus bounded
directory context and returns a strict classification object. If the key is
missing or the call fails, a deterministic heuristic keeps the demo flow alive;
the chosen backend is recorded on the event for transparency.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

from openai import AsyncOpenAI

from .. import config
from .errors import sanitize_error

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)

# Config is the primary source of prompts; this inline copy keeps the same
# bilingual calendar contract when config.jsonc is not mounted (e.g. a bare
# editable install used for a live demo).
_SYSTEM_PROMPT_FALLBACK = (
    "You classify school communication into a strict JSON object. Keys: category "
    "(absence_report, deadline_or_form, schedule_change, administrative_notice, "
    "action_request, general), urgent, important, action_required, summary, "
    "inferred_receivers, assist (object with calendar_patch object). "
    "CALENDAR EXTRACTION (French and English, highest priority): ANY message mentioning "
    "a scheduled meeting, sync, review, call, class, exam, appointment or timetable "
    "change (reunion/reunion, point, entretien, cours, examen, appel, demo, meeting, "
    "review, class, exam) with a date or time MUST return assist.calendar_patch with "
    "should_render=true, patch_type='meeting' or 'schedule_change', date='YYYY-MM-DD', "
    "start_time='HH:MM', end_time='HH:MM' (24-hour clock, default start_time + 1 hour), "
    "title='a concise clean title' and location='...' when a room or platform is "
    "mentioned (Room B204, Salle B204, Zoom). Resolve today/aujourd'hui, "
    "tomorrow/demain and weekdays against temporal_context.reference_date. Never set "
    "should_render=false on a clear scheduling message. Return JSON only, no markdown."
)
_USER_PROMPT_FALLBACK = (
    "Event:\n{event}\n\nTemporal context (use reference_date to resolve "
    "today/tomorrow/demain/weekdays):\n{temporal_context}\n\nCandidate staff:\n{staff_directory}"
)


def parse_classification(raw: str) -> dict[str, Any]:
    text = _FENCE.sub("", (raw or "").strip()).strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            return {}
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return {}
    return parsed if isinstance(parsed, dict) else {}


def heuristic_classification(event: dict[str, Any]) -> dict[str, Any]:
    """Deterministic, offline classification used when no model is reachable."""
    raw_text = f"{event.get('subject') or ''}\n{event.get('content') or ''}"
    text = raw_text.lower()
    meeting = bool(
        re.search(
            r"\b(meeting|reunion|réunion|appointment|rendez[- ]?vous|rdv|"
            r"sync|review|call|class|exam|examen|cours|point|entretien|démo|demo)\b",
            text,
        )
    )
    mandatory = bool(re.search(r"\b(mandatory|required|please attend|obligatoire)\b", text))
    absent = bool(re.search(r"\b(absent|absence|ill|sick|malade)\b", text))
    deadline = bool(re.search(r"\b(deadline|form|permission slip|due|echeance)\b", text))

    category = "general"
    if absent:
        category = "absence_report"
    elif deadline:
        category = "deadline_or_form"
    elif meeting:
        category = "administrative_notice"
    elif re.search(r"\b(change|switch|reschedule|replace)\b", text):
        category = "schedule_change"

    from .ingest import calendar_patch_from_text

    reference = (event.get("temporal_context") or {}).get("reference_date") or event.get("timestamp")
    return {
        "category": category,
        "urgent": meeting and mandatory or bool(re.search(r"\burgent\b", text)),
        "important": meeting or absent or deadline,
        "action_required": mandatory or deadline or absent,
        "summary": (event.get("subject") or event.get("content") or "School communication")[:240],
        "inferred_receivers": [],
        "assist": {"calendar_patch": calendar_patch_from_text(raw_text, reference)},
        "classifier_backend": "heuristic",
    }


def _with_calendar_patch(event: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """Post-process NIM output: a clear FR/EN schedule must always render.

    The model prompt asks for a patch on every dated scheduling message, but a
    small model can still omit the field or flip should_render to false. The
    deterministic parser is the authority for validity, and model values are
    kept wherever they are valid (title, location, patch_type, ...).
    """
    from .ingest import resolve_calendar_patch

    text = f"{event.get('subject') or ''}\n{event.get('content') or ''}"
    reference = (event.get("temporal_context") or {}).get("reference_date") or event.get("timestamp")
    assist = result.get("assist")
    llm_patch = assist.get("calendar_patch") if isinstance(assist, dict) else None
    result["assist"] = {"calendar_patch": resolve_calendar_patch(llm_patch, text, reference)}
    return result


async def classify(event: dict[str, Any]) -> dict[str, Any]:
    api_key = config.secret("NVIDIA_API_KEY")
    if not api_key:
        return _with_calendar_patch(event, heuristic_classification(event))

    client = AsyncOpenAI(
        base_url=config.base_url("classifier"),
        api_key=api_key,
        timeout=float(config.param("classifier", "timeout_seconds", "30.0")),
        max_retries=1,
    )
    template = config.prompt("classifier_user") or _USER_PROMPT_FALLBACK
    user_prompt = template.format(
        event=json.dumps(event, ensure_ascii=False, default=str),
        temporal_context=json.dumps(event.get("temporal_context") or {}, ensure_ascii=False),
        staff_directory=json.dumps(event.get("staff_directory") or [], ensure_ascii=False),
    )
    try:
        response = await client.chat.completions.create(
            model=config.model_for("classifier"),
            messages=[
                {
                    "role": "system",
                    "content": config.prompt("classifier_system") or _SYSTEM_PROMPT_FALLBACK,
                },
                {"role": "user", "content": user_prompt},
            ],
            temperature=float(config.param("classifier", "temperature", 0)),
            max_tokens=int(config.param("classifier", "max_tokens", 1500)),
        )
    except Exception as exc:  # noqa: BLE001 - boundary: degrade, never leak the key
        degraded = heuristic_classification(event)
        degraded["classifier_error"] = sanitize_error(exc)
        return _with_calendar_patch(event, degraded)

    parsed = parse_classification(response.choices[0].message.content or "")
    if not parsed:
        parsed = heuristic_classification(event)
        parsed["classifier_error"] = "empty or invalid JSON from model"
        return _with_calendar_patch(event, parsed)
    parsed["classifier_backend"] = "nvidia_nim"
    return _with_calendar_patch(event, parsed)


def enabled() -> bool:
    return bool(os.environ.get("NVIDIA_API_KEY", "").strip())
