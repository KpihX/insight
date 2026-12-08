"""Authentication primitives: password hashing, JWTs and FastAPI dependencies.

All protected routes depend on :func:`get_claims`, which resolves the live user
from MongoDB on every request. Role changes and account deletions therefore take
effect immediately, even if an older token is still valid.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import OAuth2PasswordBearer

from ..config import secret

oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)
ALGORITHM = "HS256"
TOKEN_TTL_HOURS = 12
PBKDF2_ITERATIONS = 200_000
# Development-only fallback. Production deployments must set JWT_SECRET.
DEV_JWT_SECRET = "sapient-ai-development-secret-key-local-only"


def jwt_key() -> str:
    return secret("JWT_SECRET", required=False) or DEV_JWT_SECRET


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS
    )
    return f"pbkdf2_sha256${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, expected = str(stored).split("$", 2)
    except ValueError:
        return False
    if scheme != "pbkdf2_sha256":
        return False
    try:
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS
        )
    except ValueError:
        return False
    return hmac.compare_digest(digest.hex(), expected)


def create_token(login: str, role: str) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": login,
        "role": role,
        "iat": now,
        "exp": now + timedelta(hours=TOKEN_TTL_HOURS),
        "type": "access",
    }
    return jwt.encode(payload, jwt_key(), algorithm=ALGORITHM)


def decode_token(raw_token: str) -> dict[str, str]:
    try:
        payload = jwt.decode(raw_token, jwt_key(), algorithms=[ALGORITHM])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token"
        ) from exc
    login = str(payload.get("sub") or "")
    if not login or payload.get("type") not in (None, "access"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    return {"login": login, "role": str(payload.get("role") or "student")}


async def get_claims(
    bearer_token: str | None = Depends(oauth2),
    token: str | None = Query(default=None),
) -> dict[str, str]:
    """Validate a Bearer token (or ?token=) and return live identity claims."""
    raw_token = bearer_token or token
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    claims = decode_token(raw_token)
    # Imported lazily: users.py depends on hash_password defined above.
    from . import users

    user = await users.get_user(claims["login"])
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return {"login": claims["login"], "role": str(user.get("role") or "student")}


def current_login(claims: Annotated[dict[str, str], Depends(get_claims)]) -> str:
    return claims["login"]


def require_admin(claims: Annotated[dict[str, str], Depends(get_claims)]) -> str:
    if claims.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")
    return claims["login"]


def admin_password() -> str:
    """Bootstrap password for the default admin account (local dev default)."""
    return os.environ.get("SAPIENT_ADMIN_PASSWORD") or "admin"
