"""Contract tests for the published dashboard API and demo reset."""

from __future__ import annotations

from fastapi.testclient import TestClient

from sapient_api.api.main import app


def test_health_and_version():
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"
        assert response.json()["db_driver"] == "memory"
        assert client.get("/version").json()["version"]


def test_brief_matches_published_contract(auth_headers):
    with TestClient(app) as client:
        headers = auth_headers(client)
        body = client.get("/dashboard/brief?role=teacher&staff_id=staff_1", headers=headers).json()
        assert body["greeting"] == "Good morning, admin."
        assert set(body["stats"]) == {"urgent", "important", "deadlines"}
        assert isinstance(body["focus"], list)


def test_brief_greets_authenticated_user_by_profile_name(auth_headers):
    with TestClient(app) as client:
        headers = auth_headers(client)
        updated = client.patch(
            "/api/me/profile",
            json={"first_name": "Ivann", "last_name": "Kamdem"},
            headers=headers,
        )
        assert updated.status_code == 200
        body = client.get("/dashboard/brief", headers=headers).json()
        assert body["greeting"] == "Good morning, Ivann Kamdem."


def test_feed_filters_and_hides_archived(auth_headers):
    with TestClient(app) as client:
        headers = auth_headers(client)
        feed = client.get("/dashboard/feed?role=teacher&staff_id=staff_1", headers=headers).json()
        assert len(feed["items"]) >= 3
        assert all(item["status"] != "archived" for item in feed["items"])
        filtered = client.get(
            "/dashboard/feed?role=teacher&staff_id=staff_1&categories=absence_report",
            headers=headers,
        ).json()
        assert filtered["items"]
        assert all(item["category"] == "absence_report" for item in filtered["items"])


def test_detail_and_action_lifecycle(auth_headers):
    with TestClient(app) as client:
        headers = auth_headers(client)
        detail = client.get("/dashboard/event?id=SEED-EVENT-0001", headers=headers).json()
        assert detail["id"] == "SEED-EVENT-0001"
        assert detail["sender"]["name"] == "Jane Doe"
        handled = client.post(
            "/dashboard/action",
            json={
                "event_id": "SEED-EVENT-0001",
                "action": "handled",
                "actor_id": "staff_1",
                "note": "unit test",
            },
            headers=headers,
        ).json()
        assert handled == {
            "success": True,
            "event_id": "SEED-EVENT-0001",
            "action": "handled",
            "new_status": "handled",
        }
        assert client.get(
            "/dashboard/event?id=SEED-EVENT-0001", headers=headers
        ).json()["status"] == "handled"
        archived = client.post(
            "/dashboard/action",
            json={"event_id": "SEED-EVENT-0001", "action": "archive", "actor_id": "staff_1"},
            headers=headers,
        )
        assert archived.json()["new_status"] == "archived"
        assert client.get(
            "/dashboard/event?id=SEED-EVENT-0001", headers=headers
        ).json()["status"] == "archived"
        assert client.post(
            "/dashboard/action",
            json={"event_id": "missing", "action": "handled"},
            headers=headers,
        ).status_code == 404
        assert client.post(
            "/dashboard/action",
            json={"event_id": "SEED-EVENT-0002", "action": "unknown"},
            headers=headers,
        ).status_code == 400


def test_demo_reset_restores_baseline(auth_headers):
    with TestClient(app) as client:
        headers = auth_headers(client)
        client.post(
            "/dashboard/action",
            json={"event_id": "SEED-EVENT-0001", "action": "archive", "actor_id": "staff_1"},
            headers=headers,
        )
        result = client.post("/demo/reset", headers=headers).json()
        assert result["success"] is True
        assert result["events"] == 3
        assert result["staff"] > 0
        assert result["families"] > 0
        detail = client.get("/dashboard/event?id=SEED-EVENT-0001", headers=headers).json()
        assert detail["status"] == "new"
        alias = client.post("/api/admin/reset", headers=headers).json()
        assert alias["success"] is True


def test_webhook_ingestion_produces_calendar_patch(auth_headers):
    with TestClient(app) as client:
        headers = auth_headers(client)
        response = client.post(
            "/webhooks/ingest",
            json={
                "source": "webhook",
                "payload": {
                    "original_id": "TEST-MEETING-0001",
                    "source_system": "imap",
                    "sender_name": "School Admin",
                    "sender_contact": "admin@example.com",
                    "receivers": ["staff_1"],
                    "subject": "Mandatory coordination meeting",
                    "content": "Please attend a meeting on Monday, March 16, 2026 from 2:00 PM to 3:00 PM.",
                    "timestamp": "2026-03-14T11:30:00Z",
                },
            },
        )
        assert response.json()["status"] == "accepted"
        detail = client.get("/dashboard/event?id=TEST-MEETING-0001", headers=headers).json()
        patch = detail["assist"]["calendar_patch"]
        assert patch["should_render"] is True
        assert patch["date"] == "2026-03-16"
        assert patch["start_time"] == "14:00"
