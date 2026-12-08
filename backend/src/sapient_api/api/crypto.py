"""Small Fernet helper: tokens are encrypted with a key derived from JWT_SECRET.

No secret is stored in the repository. Changing JWT_SECRET invalidates stored
Google tokens, which is the desired behaviour when the deployment key rotates.
"""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet

from .auth import jwt_key


def fernet() -> Fernet:
    digest = hashlib.sha256(jwt_key().encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt(plaintext: str) -> str:
    return fernet().encrypt(str(plaintext).encode("utf-8")).decode("ascii")


def decrypt(token: str) -> str | None:
    try:
        return fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except Exception:  # noqa: BLE001 - a rotated/corrupt key simply disconnects the user
        return None
