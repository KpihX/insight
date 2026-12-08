"""Contract tests for the FastAPI endpoints consumed by the v2.0 n8n workflows."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from sapient_api.api.main import app

_MEETING_TEXT = (
    "Please attend a meeting on Monday, March 16, 2026 from 2:00 PM to 3:00 PM."
)


def _enriched_event() -> dict[str, Any]:
    return {
        "source_system": "whatsapp",
        "source_channel": "group_messaging",
        "sender_name": "School Admin",
        "sender_contact": "admin@example.com",
        "receivers": ["staff_1"],
        "subject": "Mandatory coordination meeting",
        "content": _MEETING_TEXT,
        "timestamp": "2026-03-14T11:30:00Z",
        "original_id": "INTERNAL-TEST-0001",
        "sender_group": "admin",
        "staff_directory": [{"staff_id": "staff_1", "name": "Sarah Lee"}],
    }


def test_internal_directories_returns_mongodb_directories():
    with TestClient(app) as client:
        body = client.get("/internal/directories").json()
        assert set(body) == {"staff", "families"}
        assert any(s.get("staff_id") == "staff_1" for s in body["staff"])
        assert any(f.get("family_id") == "parent_1" for f in body["families"])


def test_internal_classify_returns_assist_calendar_patch():
    with TestClient(app) as client:
        result = client.post("/internal/classify", json=_enriched_event()).json()
        assert result["classifier_backend"] == "heuristic"  # no key in tests
        patch = result["assist"]["calendar_patch"]
        assert patch["should_render"] is True
        assert patch["date"] == "2026-03-16"
        assert patch["start_time"] == "14:00"

        # The workflow may also wrap the event under an `event` key.
        wrapped = client.post(
            "/internal/classify", json={"event": _enriched_event()}
        ).json()
        assert wrapped["assist"]["calendar_patch"]["should_render"] is True


def test_internal_classify_normalizes_missing_assist():
    with TestClient(app) as client:
        result = client.post(
            "/internal/classify", json={"subject": "Nothing to see", "content": "hello"}
        ).json()
        assert result["assist"]["calendar_patch"]["should_render"] is False


def test_internal_persist_upserts_and_reports_calendar_impact(auth_headers):
    with TestClient(app) as client:
        headers = auth_headers(client)
        event = _enriched_event()
        event.pop("staff_directory")
        event.update(
            {
                "category": "administrative_notice",
                "summary": "Coordination meeting",
                "assist": {"calendar_patch": {"should_render": True, "date": "2026-03-16"}},
            }
        )
        first = client.post("/internal/persist", json=event).json()
        assert first == {
            "status": "stored",
            "original_id": "INTERNAL-TEST-0001",
            "should_render": True,
        }
        detail = client.get("/dashboard/event?id=INTERNAL-TEST-0001", headers=headers).json()
        assert detail["id"] == "INTERNAL-TEST-0001"
        assert detail["assist"]["calendar_patch"]["should_render"] is True
        assert detail["status"] == "new"

        # Fixed original_id means a second POST updates instead of duplicating.
        second = client.post(
            "/internal/persist", json={**event, "summary": "Updated summary"}
        ).json()
        assert second["status"] == "stored"
        assert client.get("/dashboard/event?id=INTERNAL-TEST-0001", headers=headers).json()["summary"] == (
            "Updated summary"
        )


def test_internal_persist_without_calendar_patch():
    with TestClient(app) as client:
        result = client.post(
            "/internal/persist",
            json={"original_id": "INTERNAL-TEST-0002", "content": "routine note"},
        ).json()
        assert result == {
            "status": "stored",
            "original_id": "INTERNAL-TEST-0002",
            "should_render": False,
        }
        generated = client.post("/internal/persist", json={"content": "no id"}).json()
        assert generated["status"] == "stored"
        assert generated["original_id"].startswith("n8n-")


def test_internal_pipeline_end_to_end(auth_headers):
    """Mirror the n8n node chain through the three FastAPI endpoints."""
    with TestClient(app) as client:
        headers = auth_headers(client)
        directories = client.get("/internal/directories").json()
        enriched = _enriched_event()
        enriched["staff_directory"] = directories["staff"]
        enriched["family_directory"] = directories["families"]
        classification = client.post("/internal/classify", json=enriched).json()

        finalized = {
            key: value
            for key, value in enriched.items()
            if key not in {"staff_directory", "family_directory"}
        }
        finalized.update(
            {
                "category": classification["category"],
                "urgent": classification["urgent"],
                "important": classification["important"],
                "action_required": classification["action_required"],
                "summary": classification["summary"],
                "classifier_backend": classification["classifier_backend"],
                "assist": classification["assist"],
            }
        )
        persisted = client.post("/internal/persist", json=finalized).json()
        assert persisted["should_render"] is True
        assert client.get("/dashboard/event?id=INTERNAL-TEST-0001", headers=headers).json()["assist"][
            "calendar_patch"
        ]["date"] == "2026-03-16"
