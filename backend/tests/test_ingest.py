"""Unit tests for normalization, enrichment and calendar patch extraction."""

from __future__ import annotations

from insight_api.api.classifier import heuristic_classification, parse_classification
from insight_api.api.ingest import (
    calendar_patch_from_text,
    finalize,
    normalize,
    normalize_email,
    normalize_wa,
    preclassify,
)

STAFF = [
    {
        "staff_id": "staff_1",
        "name": "Sarah Lee",
        "role": "teacher",
        "contacts": ["sarah.lee@example.com"],
        "aliases": ["Sarah Lee", "Lee"],
    },
    {
        "staff_id": "staff_4",
        "name": "David Brown",
        "role": "admin",
        "contacts": ["david.brown@example.com"],
        "aliases": ["David Brown", "kπx-labs"],
    },
]
FAMILY = [
    {
        "family_id": "parent_1",
        "parent_names": ["Jane Doe"],
        "parent_contacts": ["+15559876543", "jane.doe@example.com"],
        "student_names": ["Tim Doe"],
        "aliases": ["Jane Doe", "Tim Doe"],
    }
]


def test_normalize_wa():
    event = normalize_wa(
        {
            "source": "whatsapp",
            "messageId": "wa-1",
            "from": "+15559876543",
            "fromName": "Jane Doe",
            "groupId": None,
            "body": "Tim is absent today",
            "timestamp": 1773465000,
        }
    )
    assert event["source_system"] == "whatsapp"
    assert event["source_channel"] == "direct"
    assert event["original_id"] == "wa-1"
    assert event["content"] == "Tim is absent today"


def test_normalize_email():
    event = normalize_email(
        {
            "message_id": "<mail-1@example.com>",
            "from_name": "David Brown",
            "from_address": "david.brown@example.com",
            "to": ["staff_1"],
            "subject": "Meeting tomorrow",
            "body": "Please attend a meeting on Monday, March 16 from 2:00 PM to 3:00 PM.",
            "timestamp": "2026-03-14T11:30:00Z",
        }
    )
    assert event["source_system"] == "imap"
    assert event["original_id"] == "<mail-1@example.com>"
    assert "meeting" in event["content"].lower()


def test_normalize_dispatch():
    assert normalize({"body": "hi"})["source_system"] == "school_portal"


def test_preclassify_resolves_receivers_and_sender_group():
    event = normalize_wa(
        {
            "messageId": "wa-2",
            "from": "+15559876543",
            "fromName": "Jane Doe",
            "body": "Tim is ill",
            "timestamp": "2026-03-14T07:15:00Z",
            "receivers": ["teachers", "David Brown"],
        }
    )
    enriched = preclassify(event, STAFF, FAMILY)
    assert enriched["sender_group"] == "parent"
    assert set(enriched["receivers"]) == {"staff_1", "staff_4"}
    assert enriched["temporal_context"]["timezone"] == "Europe/Paris"


def test_calendar_patch_from_text():
    patch = calendar_patch_from_text(
        "Mandatory meeting on Monday, March 16, 2026 from 2:00 PM to 3:00 PM"
    )
    assert patch == {
        "should_render": True,
        "patch_type": "meeting",
        "date": "2026-03-16",
        "start_time": "14:00",
        "end_time": "15:00",
        "title": "Mandatory meeting on Monday, March 16, 2026 from 2:00 PM to 3:00 PM",
    }
    assert calendar_patch_from_text("Library hours updated") == {"should_render": False}


def test_parse_classification_handles_fences_and_loose_json():
    assert parse_classification('```json\n{"category": "general"}\n```') == {"category": "general"}
    assert parse_classification('noise {"urgent": true} trailing') == {"urgent": True}
    assert parse_classification("not json") == {}


def test_heuristic_classification_is_deterministic():
    result = heuristic_classification(
        {"subject": "Meeting", "content": "Mandatory meeting Monday, March 16, 2026 from 2:00 PM to 3:00 PM"}
    )
    assert result["category"] == "administrative_notice"
    assert result["assist"]["calendar_patch"]["should_render"] is True
    assert result["classifier_backend"] == "heuristic"


def test_finalize_keeps_explicit_receivers_and_patch():
    event = preclassify(
        normalize_email(
            {
                "message_id": "mail-2",
                "from_name": "David Brown",
                "from_address": "david.brown@example.com",
                "to": ["staff_1"],
                "subject": "Meeting",
                "content": "Mandatory meeting on Monday, March 16, 2026 from 2:00 PM to 3:00 PM.",
                "timestamp": "2026-03-14T11:30:00Z",
            }
        ),
        STAFF,
        FAMILY,
    )
    record = finalize(
        event,
        heuristic_classification(event),
        STAFF,
    )
    assert record["receivers"] == ["staff_1"]
    assert record["status"] == "new"
    assert record["assist"]["calendar_patch"]["date"] == "2026-03-16"
    assert "staff_directory" not in record
