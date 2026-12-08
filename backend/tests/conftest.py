"""Test-only environment: in-process store, no secrets, no network."""

from __future__ import annotations

import os

import pytest

os.environ["SAPIENT_DB_DRIVER"] = "memory"
os.environ["SAPIENT_AUTO_SEED"] = "true"
os.environ.pop("NVIDIA_API_KEY", None)
os.environ.pop("IMAP_HOST", None)
os.environ.pop("SMTP_HOST", None)


@pytest.fixture
def auth_headers():
    """Return a helper that logs in and produces Bearer headers."""

    def _make(client, login: str = "admin", password: str = "admin") -> dict[str, str]:
        response = client.post(
            "/api/auth/login", json={"login": login, "password": password}
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['token']}"}

    return _make
