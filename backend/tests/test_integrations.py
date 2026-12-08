"""WhatsApp proxy, Google OAuth state/callback and calendar endpoint mocks."""

from __future__ import annotations

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

from sapient_api.api import auth, google, users, whats
from sapient_api.api.main import app


def _member(client, admin, login: str) -> dict[str, str]:
    created = client.post(
        "/api/admin/users",
        json={"login": login, "password": "secret1", "role": "teacher"},
        headers=admin,
    )
    assert created.status_code == 201
    response = client.post("/api/auth/login", json={"login": login, "password": "secret1"})
    return {"Authorization": f"Bearer {response.json()['token']}"}


# --- WhatsApp proxy ----------------------------------------------------------


def test_whatsapp_proxy_uses_authenticated_login(auth_headers, monkeypatch):
    seen: list[str] = []

    async def fake_status(login: str) -> dict[str, object]:
        seen.append(login)
        return {"login": login, "status": "connected", "phone": "12345", "qr_ready": False, "lastError": ""}

    async def fake_connect(login: str) -> dict[str, object]:
        seen.append(login)
        return {"login": login, "status": "qr_pending"}

    async def fake_qr(login: str) -> dict[str, object]:
        seen.append(login)
        return {"qr": "data:image/png;base64,AAAA"}

    async def fake_disconnect(login: str) -> dict[str, object]:
        seen.append(login)
        return {"login": login, "status": "disconnected"}

    monkeypatch.setattr(whats, "session_status", fake_status)
    monkeypatch.setattr(whats, "connect", fake_connect)
    monkeypatch.setattr(whats, "session_qr", fake_qr)
    monkeypatch.setattr(whats, "disconnect", fake_disconnect)

    with TestClient(app) as client:
        admin = auth_headers(client)
        alice = _member(client, admin, "alice")
        assert client.get("/api/me/whatsapp/status", headers=alice).json()["phone"] == "12345"
        assert client.post("/api/me/whatsapp/connect", headers=alice).json()["status"] == "qr_pending"
        assert client.get("/api/me/whatsapp/qr", headers=alice).json()["qr"].startswith("data:image/png")
        assert client.post("/api/me/whatsapp/disconnect", headers=alice).json()["status"] == "disconnected"
        assert seen == ["alice"] * 4
        assert client.get("/api/me/whatsapp/status").status_code == 401


def test_whatsapp_status_unavailable_is_graceful(auth_headers, monkeypatch):
    async def broken(_login: str) -> dict[str, object]:
        raise httpx.ConnectError("bridge down")

    monkeypatch.setattr(whats, "session_status", broken)
    with TestClient(app) as client:
        headers = auth_headers(client)
        body = client.get("/api/me/whatsapp/status", headers=headers).json()
        assert body["status"] == "unavailable"
        assert body["qr_ready"] is False


# --- Google OAuth state and callback -----------------------------------------


def test_google_state_roundtrip_and_tampering(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-123")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "secret-456")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "https://example.com/api/google/callback")
    state = google.make_state("alice")
    assert google.verify_state(state) == "alice"
    assert google.configured() is True
    url = google.auth_url("alice")
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert "client-123" in url
    assert "gmail.readonly" in url
    assert "calendar.events" in url
    assert "access_type=offline" in url

    forged = jwt.encode({"sub": "alice", "type": "google_oauth_state"}, "another-key-long-enough-for-hs256", algorithm="HS256")
    with pytest.raises(ValueError):
        google.verify_state(forged)


def test_google_callback_stores_encrypted_tokens(auth_headers, monkeypatch):
    async def fake_exchange(code: str) -> dict[str, object]:
        assert code == "valid-code"
        return {"access_token": "raw-access", "refresh_token": "raw-refresh", "expires_in": 3600}

    async def fake_email(token: str) -> str:
        assert token == "raw-access"
        return "alice@example.com"

    monkeypatch.setattr(google, "exchange_code", fake_exchange)
    monkeypatch.setattr(google, "user_email", fake_email)
    monkeypatch.setenv("SAPIENT_FRONTEND_URL", "https://app.example.com/")

    with TestClient(app) as client:
        admin = auth_headers(client)
        alice = _member(client, admin, "alice")
        state = google.make_state("alice")
        response = client.get(
            f"/api/google/callback?code=valid-code&state={state}", follow_redirects=False
        )
        assert response.status_code == 302
        assert response.headers["location"] == "https://app.example.com/?tab=settings&google=connected"

        status = client.get("/api/me/google/status", headers=alice).json()
        assert status["connected"] is True
        assert status["email"] == "alice@example.com"
        assert "raw-access" not in str(status)

        # No route exposes the raw token, and the stored value is Fernet ciphertext.
        user = users.get_user  # keep a direct reference before the sync helper is used
        import asyncio

        stored = asyncio.run(user("alice"))
        assert stored["google_tokens_enc"] != "raw-access"
        assert "raw-access" not in stored["google_tokens_enc"]
        decrypted = google.decrypt_tokens(stored["google_tokens_enc"])
        assert decrypted["refresh_token"] == "raw-refresh"
        assert client.get("/api/auth/me", headers=alice).json().get("google_email") == "alice@example.com"

        bad = client.get("/api/google/callback?code=valid-code&state=tampered", follow_redirects=False)
        assert "google=error" in bad.headers["location"]


def test_google_auth_url_requires_configuration(auth_headers, monkeypatch):
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
    with TestClient(app) as client:
        headers = auth_headers(client)
        assert client.get("/api/me/google/status", headers=headers).json()["configured"] is False
        assert client.get("/api/me/google/auth-url", headers=headers).status_code == 503


def test_google_calendar_and_event_routes(auth_headers, monkeypatch):
    async def fake_events(user: dict[str, object]) -> list[dict[str, object]]:
        return [{"id": "g1", "title": "Real meeting", "start": "2026-03-16T14:00:00+01:00", "end": "2026-03-16T15:00:00+01:00", "source": "google"}]

    captured: dict[str, object] = {}

    async def fake_create(user: dict[str, object], payload: dict[str, object]) -> dict[str, object]:
        captured.update(payload)
        return {"success": True, "id": "created-1", "title": payload["title"]}

    monkeypatch.setattr(google, "calendar_events", fake_events)
    monkeypatch.setattr(google, "create_calendar_event", fake_create)

    with TestClient(app) as client:
        admin = auth_headers(client)
        alice = _member(client, admin, "alice")
        # Not connected yet: the calendar overlay is simply empty.
        assert client.get("/api/me/google/calendar", headers=alice).json() == {"connected": False, "items": []}
        import asyncio

        asyncio.run(users.set_google("alice", "alice@example.com", google.encrypt_tokens({"access_token": "a"})))
        body = client.get("/api/me/google/calendar", headers=alice).json()
        assert body["connected"] is True
        assert body["items"][0]["title"] == "Real meeting"

        created = client.post(
            "/api/me/google/calendar/events",
            json={"title": "Validated meeting", "date": "2026-03-16", "start_time": "14:00", "end_time": "15:00"},
            headers=alice,
        )
        assert created.json()["id"] == "created-1"
        assert captured["title"] == "Validated meeting"

        assert client.post("/api/me/google/disconnect", headers=alice).status_code == 200
        assert client.get("/api/me/google/status", headers=alice).json()["connected"] is False


def test_google_calendar_delete_route(auth_headers, monkeypatch):
    seen: list[str] = []

    async def fake_delete(user: dict[str, object], event_id: str) -> dict[str, object]:
        seen.append(event_id)
        return {"success": True, "deleted": True, "event_id": event_id}

    monkeypatch.setattr(google, "delete_calendar_event", fake_delete)
    with TestClient(app) as client:
        admin = auth_headers(client)
        alice = _member(client, admin, "alice")
        response = client.delete(
            "/api/me/google/calendar/events/event-123", headers=alice
        )
        assert response.status_code == 200
        assert response.json() == {"success": True, "deleted": True, "event_id": "event-123"}
        assert seen == ["event-123"]


def test_fernet_key_is_derived_from_jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret-one-long-enough-for-hmac-sha256")
    encrypted = google.encrypt_tokens({"access_token": "sensitive"})
    assert "sensitive" not in encrypted
    assert google.decrypt_tokens(encrypted) == {"access_token": "sensitive"}
    monkeypatch.setenv("JWT_SECRET", "rotated-secret-long-enough-for-hmac-sha256")
    assert google.decrypt_tokens(encrypted) is None
    assert auth.jwt_key() == "rotated-secret-long-enough-for-hmac-sha256"
