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
    text = f"{event.get('subject') or ''}\n{event.get('content') or ''}".lower()
    meeting = bool(re.search(r"\b(meeting|reunion|appointment|rendezvous)\b", text))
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

    return {
        "category": category,
        "urgent": meeting and mandatory or bool(re.search(r"\burgent\b", text)),
        "important": meeting or absent or deadline,
        "action_required": mandatory or deadline or absent,
        "summary": (event.get("subject") or event.get("content") or "School communication")[:240],
        "inferred_receivers": [],
        "assist": {"calendar_patch": calendar_patch_from_text(text)},
        "classifier_backend": "heuristic",
    }


async def classify(event: dict[str, Any]) -> dict[str, Any]:
    api_key = config.secret("NVIDIA_API_KEY")
    if not api_key:
        return heuristic_classification(event)

    client = AsyncOpenAI(
        base_url=config.base_url("classifier"),
        api_key=api_key,
        timeout=float(config.param("classifier", "timeout_seconds", "30.0")),
        max_retries=1,
    )
    template = config.prompt("classifier_user")
    user_prompt = template.format(
        event=json.dumps(event, ensure_ascii=False, default=str),
        temporal_context=json.dumps(event.get("temporal_context") or {}, ensure_ascii=False),
        staff_directory=json.dumps(event.get("staff_directory") or [], ensure_ascii=False),
    )
    try:
        response = await client.chat.completions.create(
            model=config.model_for("classifier"),
            messages=[
                {"role": "system", "content": config.prompt("classifier_system")},
                {"role": "user", "content": user_prompt},
            ],
            temperature=float(config.param("classifier", "temperature", 0)),
            max_tokens=int(config.param("classifier", "max_tokens", 1500)),
        )
    except Exception as exc:  # noqa: BLE001 - boundary: degrade, never leak the key
        degraded = heuristic_classification(event)
        degraded["classifier_error"] = sanitize_error(exc)
        return degraded

    parsed = parse_classification(response.choices[0].message.content or "")
    if not parsed:
        parsed = heuristic_classification(event)
        parsed["classifier_error"] = "empty or invalid JSON from model"
        return parsed
    parsed["classifier_backend"] = "nvidia_nim"
    if "assist" not in parsed:
        parsed["assist"] = {"calendar_patch": {"should_render": False}}
    return parsed


def enabled() -> bool:
    return bool(os.environ.get("NVIDIA_API_KEY", "").strip())
