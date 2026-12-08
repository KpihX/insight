"""Multi-tenant isolation: events, reads, actions and demo data per login."""

from __future__ import annotations

from fastapi.testclient import TestClient

from sapient_api.api.main import app


def _member(client, admin, login: str, role: str = "teacher") -> dict[str, str]:
    response = client.post(
        "/api/admin/users",
        json={"login": login, "password": "secret1", "role": role},
        headers=admin,
    )
    assert response.status_code == 201, response.text
    login_response = client.post(
        "/api/auth/login", json={"login": login, "password": "secret1"}
    )
    assert login_response.status_code == 200
    return {"Authorization": f"Bearer {login_response.json()['token']}"}


def test_legacy_events_belong_to_admin(auth_headers):
    with TestClient(app) as client:
        admin = auth_headers(client)
        legacy = {"original_id": "LEGACY-0001", "content": "No owner supplied"}
        assert client.post("/internal/persist", json=legacy).status_code == 200
        stored = client.get("/dashboard/event?id=LEGACY-0001", headers=admin).json()
        assert stored["id"] == "LEGACY-0001"


def test_event_scoping_across_reads_actions_and_ingest(auth_headers):
    with TestClient(app) as client:
        admin = auth_headers(client)
        alice = _member(client, admin, "alice")
        bob = _member(client, admin, "bob", "student")

        seeded = client.post("/demo/seed", headers=alice).json()
        assert seeded["events"] == 3
        assert client.get("/dashboard/feed", headers=admin).json()["items"]
        admin_ids = {item["id"] for item in client.get("/dashboard/feed", headers=admin).json()["items"]}
        alice_items = client.get("/dashboard/feed", headers=alice).json()["items"]
        assert len(alice_items) == 3
        assert all(item["id"].endswith("-alice") for item in alice_items)
        assert not admin_ids.intersection({item["id"] for item in alice_items})

        # A user cannot read or act on another tenant's event.
        alice_id = alice_items[0]["id"]
        assert client.get("/dashboard/event?id=SEED-EVENT-0001", headers=alice).json()["success"] is False
        assert client.get(f"/dashboard/event?id={alice_id}", headers=admin).json()["success"] is False
        assert client.post(
            "/dashboard/action",
            json={"event_id": "SEED-EVENT-0001", "action": "handled"},
            headers=alice,
        ).status_code == 404
        assert client.post(
            "/dashboard/action",
            json={"event_id": alice_id, "action": "handled"},
            headers=alice,
        ).json()["new_status"] == "handled"

        # Persist and webhook ingestion keep their owner_login.
        assert client.post(
            "/internal/persist",
            json={"original_id": "ALICE-EVENT", "content": "note", "owner_login": "alice"},
        ).status_code == 200
        assert client.post(
            "/webhooks/ingest",
            json={
                "source": "email",
                "payload": {
                    "original_id": "BOB-EVENT",
                    "content": "Bob's email",
                    "owner_login": "bob",
                },
            },
        ).status_code == 200
        assert client.get("/dashboard/event?id=ALICE-EVENT", headers=alice).json()["id"] == "ALICE-EVENT"
        assert client.get("/dashboard/event?id=ALICE-EVENT", headers=bob).json()["success"] is False
        assert client.get("/dashboard/event?id=BOB-EVENT", headers=bob).json()["id"] == "BOB-EVENT"
        assert client.get("/dashboard/event?id=BOB-EVENT", headers=alice).json()["success"] is False


def test_demo_reset_is_scoped_to_caller(auth_headers):
    with TestClient(app) as client:
        admin = auth_headers(client)
        alice = _member(client, admin, "alice")
        client.post("/demo/seed", headers=alice)
        assert client.get("/dashboard/event?id=SEED-EVENT-0001-alice", headers=alice).json()["id"]
        cleared = client.post("/demo/reset?seed=false", headers=alice).json()
        assert cleared["events"] == 0
        assert client.get("/dashboard/event?id=SEED-EVENT-0001-alice", headers=alice).json()["success"] is False
        assert client.get("/dashboard/event?id=SEED-EVENT-0001", headers=admin).json()["id"] == "SEED-EVENT-0001"
