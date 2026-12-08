"""FR + EN calendar_patch extraction safety-net tests.

The NVIDIA prompt asks the model for a patch on every dated scheduling message.
These tests pin the deterministic fallback that must rescue the HITL flow when
the model omits the field or returns should_render=false.
"""

from __future__ import annotations

import pytest

from sapient_api import config
from sapient_api.api import read
from sapient_api.api.classifier import _with_calendar_patch, heuristic_classification
from sapient_api.api.ingest import (
    calendar_patch_from_text,
    finalize,
    resolve_calendar_patch,
)

# 2026-03-14 12:30 in the default Europe/Paris reference timezone.
REFERENCE = "2026-03-14T11:30:00Z"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Wednesday, December 9, 2026 from 3:00 PM to 4:00 PM in Room B204",
            ("2026-12-09", "15:00", "16:00", "Room B204"),
        ),
        (
            "Thursday, December 10, 2026 from 10:00 AM to 11:00 AM in Room A101",
            ("2026-12-10", "10:00", "11:00", "Room A101"),
        ),
        (
            "tomorrow 15:00-16:00 Room B204",
            ("2026-03-15", "15:00", "16:00", "Room B204"),
        ),
        ("December 9, 2026 from 3:00 PM to 4:00 PM", ("2026-12-09", "15:00", "16:00", "")),
    ],
)
def test_english_calendar_patch(text: str, expected: tuple[str, str, str, str]) -> None:
    patch = calendar_patch_from_text(text, REFERENCE)
    assert patch["should_render"] is True
    assert patch["patch_type"] == "meeting"
    assert (patch["date"], patch["start_time"], patch["end_time"], patch.get("location", "")) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "demain de 15h à 16h en Salle B204",
            ("2026-03-15", "15:00", "16:00", "Salle B204"),
        ),
        (
            "9 décembre 2026 de 15h00 à 16h00 Salle A101",
            ("2026-12-09", "15:00", "16:00", "Salle A101"),
        ),
        ("jeudi 10 décembre à 10h30", ("2026-12-10", "10:30", "11:30", "")),
        ("aujourd'hui de 14h à 15h réunion Zoom", ("2026-03-14", "14:00", "15:00", "Zoom")),
    ],
)
def test_french_calendar_patch(text: str, expected: tuple[str, str, str, str]) -> None:
    patch = calendar_patch_from_text(text, REFERENCE)
    assert patch["should_render"] is True
    assert patch["patch_type"] == "meeting"
    assert (patch["date"], patch["start_time"], patch["end_time"], patch.get("location", "")) == expected


def test_schedule_change_and_non_scheduling_messages() -> None:
    change = calendar_patch_from_text(
        "Réunion reportée demain de 15h à 16h en Salle B204", REFERENCE
    )
    assert change["should_render"] is True
    assert change["patch_type"] == "schedule_change"
    assert calendar_patch_from_text("Library hours updated", REFERENCE) == {"should_render": False}


def test_resolve_patch_rescues_omitted_or_false_model_patch() -> None:
    text = "demain de 15h à 16h en Salle B204"
    for base in (None, {}, {"should_render": False}, {"location": "Salle B204"}):
        patch = resolve_calendar_patch(base, text, REFERENCE)
        assert patch["should_render"] is True
        assert patch["date"] == "2026-03-15"
        assert patch["start_time"] == "15:00"
        assert patch["end_time"] == "16:00"
        assert patch["location"] == "Salle B204"


def test_resolve_patch_keeps_valid_model_values() -> None:
    base = {
        "should_render": True,
        "patch_type": "meeting",
        "date": "2026-12-09",
        "start_time": "3:00 PM",
        "end_time": "4:00 PM",
        "title": "Planning sync",
        "location": "Zoom",
    }
    patch = resolve_calendar_patch(base, "meeting tomorrow", REFERENCE)
    assert patch == {
        "should_render": True,
        "patch_type": "meeting",
        "date": "2026-12-09",
        "start_time": "15:00",
        "end_time": "16:00",
        "title": "Planning sync",
        "location": "Zoom",
    }


def test_classifier_post_processing_and_heuristic_use_event_timestamp() -> None:
    event = {
        "subject": "Point pédagogique",
        "content": "demain de 15h à 16h en Salle B204",
        "timestamp": REFERENCE,
        "temporal_context": {"reference_date": "2026-03-14"},
    }
    heuristic = heuristic_classification(event)
    assert heuristic["assist"]["calendar_patch"]["date"] == "2026-03-15"
    assert heuristic["assist"]["calendar_patch"]["location"] == "Salle B204"

    result = _with_calendar_patch(
        event,
        {
            "category": "general",
            "assist": {"calendar_patch": {"should_render": False}},
            "classifier_backend": "nvidia_nim",
        },
    )
    patch = result["assist"]["calendar_patch"]
    assert patch["should_render"] is True
    assert patch["date"] == "2026-03-15"
    assert patch["location"] == "Salle B204"


def test_finalize_and_read_projections_preserve_location() -> None:
    event = {
        "original_id": "TEST-FR-PATCH",
        "receivers": ["staff_1"],
        "subject": "Exam revision",
        "content": "9 décembre 2026 de 15h00 à 16h00 en Salle A101",
        "timestamp": REFERENCE,
    }
    record = finalize(
        event,
        {"category": "general", "assist": {"calendar_patch": {"should_render": False}}},
        [{"staff_id": "staff_1", "name": "Sarah Lee"}],
    )
    assert record["assist"]["calendar_patch"]["location"] == "Salle A101"

    detail = read.build_detail(record)
    assert detail["assist"]["calendar_patch"]["location"] == "Salle A101"
    feed = read.build_feed([record], None, None, None, None, 10)
    assert feed[0]["assist"]["calendar_patch"]["location"] == "Salle A101"


def test_nim_system_prompt_requires_bilingual_calendar_patch() -> None:
    prompt = config.prompt("classifier_system")
    for token in (
        "should_render=true",
        "patch_type='meeting' or 'schedule_change'",
        "date='YYYY-MM-DD'",
        "start_time='HH:MM'",
        "end_time='HH:MM'",
        "location='...'",
        "tomorrow/demain",
        "aujourd'hui",
    ):
        assert token in prompt


def test_gmail_extract_text_reads_nested_body_data_and_html_fallback() -> None:
    import base64
    from sapient_api.api.google import _extract_text

    def b64(text: str) -> str:
        return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")

    plain_payload = {
        "mimeType": "multipart/alternative",
        "parts": [
            {"mimeType": "text/plain", "body": {"data": b64("Revue technique jeudi 10 decembre 2026 de 11h00 a 12h00 en Salle A102.")}},
            {"mimeType": "text/html", "body": {"data": b64("<p>HTML version</p>")}},
        ],
    }
    assert "Salle A102" in _extract_text(plain_payload)

    html_only_payload = {
        "mimeType": "text/html",
        "body": {"data": b64("<div>Bonjour,<br>merci de participer a la revue technique jeudi 10 decembre 2026 de 11h00 a 12h00 en Salle A102.</div>")},
    }
    extracted = _extract_text(html_only_payload)
    assert "revue technique" in extracted
    assert "Salle A102" in extracted
    assert "<div>" not in extracted

    patch = calendar_patch_from_text(extracted, "2026-12-08T21:00:00Z")
    assert patch["should_render"] is True
    assert patch["date"] == "2026-12-10"
    assert patch["start_time"] == "11:00"
    assert patch["end_time"] == "12:00"
    assert patch["location"] == "Salle A102"
