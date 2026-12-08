"""Authentication, immutable logins, JWT validation and admin RBAC."""

from __future__ import annotations

import jwt
from fastapi.testclient import TestClient

from sapient_api.api.auth import hash_password, verify_password
from sapient_api.api.main import app


def test_public_routes_and_protected_routes(auth_headers):
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/version").status_code == 200
        for path in ("/dashboard/brief", "/dashboard/feed", "/api/me/whatsapp/status", "/api/admin/users"):
            assert client.get(path).status_code == 401, path
        headers = auth_headers(client)
        assert client.get("/dashboard/feed", headers=headers).status_code == 200


def test_password_hashing_roundtrip():
    stored = hash_password("correct horse battery staple")
    assert stored.startswith("pbkdf2_sha256$")
    assert verify_password("correct horse battery staple", stored)
    assert not verify_password("wrong", stored)
    assert not verify_password("anything", "not-a-hash")


def test_bootstrap_admin_and_login_failures(auth_headers):
    with TestClient(app) as client:
        assert client.post("/api/auth/login", json={"login": "admin", "password": "wrong"}).status_code == 401
        assert client.post("/api/auth/login", json={"login": "missing", "password": "admin"}).status_code == 401
        headers = auth_headers(client)
        me = client.get("/api/auth/me", headers=headers).json()
        assert me["login"] == "admin"
        assert me["role"] == "admin"


def test_me_and_members_never_leak_secrets(auth_headers):
    with TestClient(app) as client:
        headers = auth_headers(client)
        body = client.get("/api/auth/me", headers=headers).json()
        assert "password_hash" not in body
        assert "google_tokens_enc" not in body
        for user in client.get("/api/admin/users", headers=headers).json():
            assert "password_hash" not in user
            assert "google_tokens_enc" not in user


def test_profile_update_ignores_and_rejects_login_change(auth_headers):
    with TestClient(app) as client:
        headers = auth_headers(client)
        rejected = client.patch(
            "/api/me/profile",
            json={"login": "someone-else", "first_name": "Ada"},
            headers=headers,
        )
        assert rejected.status_code == 400
        assert client.get("/api/auth/me", headers=headers).json()["login"] == "admin"
        updated = client.patch(
            "/api/me/profile",
            json={"first_name": "Ada", "last_name": "Lovelace", "birth_date": "1815-12-10"},
            headers=headers,
        )
        assert updated.status_code == 200
        me = client.get("/api/auth/me", headers=headers).json()
        assert me["first_name"] == "Ada"
        assert me["last_name"] == "Lovelace"
        assert me["birth_date"] == "1815-12-10"
        assert me["login"] == "admin"


def test_password_change(auth_headers):
    with TestClient(app) as client:
        headers = auth_headers(client)
        assert client.post(
            "/api/me/password",
            json={"current_password": "wrong", "new_password": "new-secret"},
            headers=headers,
        ).status_code == 400
        assert client.post(
            "/api/me/password",
            json={"current_password": "admin", "new_password": "new-secret"},
            headers=headers,
        ).status_code == 200
        assert client.post(
            "/api/auth/login", json={"login": "admin", "password": "admin"}
        ).status_code == 401
        assert client.post(
            "/api/auth/login", json={"login": "admin", "password": "new-secret"}
        ).status_code == 200
        # Existing tokens remain valid across a password change.
        assert client.get("/api/auth/me", headers=headers).status_code == 200


def test_forged_and_deleted_user_tokens_rejected(auth_headers):
    with TestClient(app) as client:
        admin = auth_headers(client)
        forged = jwt.encode({"sub": "admin", "role": "admin"}, "totally-wrong-key-long-enough-for-hs256", algorithm="HS256")
        assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
        client.post(
            "/api/admin/users",
            json={"login": "temp_teacher", "password": "secret1", "role": "teacher"},
            headers=admin,
        )
        teacher = auth_headers(client, "temp_teacher", "secret1")
        assert client.get("/api/auth/me", headers=teacher).status_code == 200
        assert client.delete("/api/admin/users/temp_teacher", headers=admin).status_code == 200
        assert client.get("/api/auth/me", headers=teacher).status_code == 401


def test_admin_rbac_for_members(auth_headers):
    with TestClient(app) as client:
        admin = auth_headers(client)
        created = client.post(
            "/api/admin/users",
            json={"login": "teacher_1", "password": "secret1", "role": "teacher"},
            headers=admin,
        )
        assert created.status_code == 201
        assert created.json()["role"] == "teacher"
        assert client.post(
            "/api/admin/users",
            json={"login": "student_1", "password": "secret2", "role": "student"},
            headers=admin,
        ).status_code == 201
        teacher = auth_headers(client, "teacher_1", "secret1")
        assert client.get("/api/admin/users", headers=teacher).status_code == 403
        assert client.post(
            "/api/admin/users",
            json={"login": "sneaky", "password": "secret3", "role": "admin"},
            headers=teacher,
        ).status_code == 403
        assert client.delete("/api/admin/users/student_1", headers=teacher).status_code == 403
        members = client.get("/api/admin/users", headers=admin).json()
        assert {member["login"] for member in members} == {"admin", "teacher_1", "student_1"}


def test_member_validation_and_admin_protection(auth_headers):
    with TestClient(app) as client:
        admin = auth_headers(client)
        assert client.post(
            "/api/admin/users",
            json={"login": "bad/login", "password": "pwd", "role": "teacher"},
            headers=admin,
        ).status_code == 400
        assert client.post(
            "/api/admin/users",
            json={"login": "bad_role", "password": "pwd", "role": "principal"},
            headers=admin,
        ).status_code == 400
        assert client.post(
            "/api/admin/users",
            json={"login": "admin", "password": "pwd", "role": "admin"},
            headers=admin,
        ).status_code == 409
        assert client.delete("/api/admin/users/admin", headers=admin).status_code == 403
        assert client.delete("/api/admin/users/nobody", headers=admin).status_code == 404
        assert client.post(
            "/api/admin/users",
            json={"login": "student_2", "password": "pwd", "role": "student"},
            headers=admin,
        ).status_code == 201
        assert client.delete("/api/admin/users/student_2", headers=admin).json()["status"] == "deleted"
