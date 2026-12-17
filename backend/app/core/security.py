"""Password hashing (Argon2id) and JWT issue/verify (Phase 3).

Dependencies were verified on Python 3.15.2 under Windows Smart App Control
before installation: argon2-cffi's native bindings import and hash/verify
correctly, and PyJWT's HS256 path is pure Python.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

# Argon2id parameters at/above the OWASP floor (m=64 MiB, t=2, p=1).
# Fast enough for the test suite while staying memory-hard.
_hasher = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=1)

REFRESH_COOKIE_NAME = "nv_rt"
REFRESH_COOKIE_PATH = "/api/v1/auth"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerificationError, InvalidHashError:
        return False


# Verified against unknown usernames so login timing does not reveal which
# accounts exist. Computed once per process; never matches a real password.
DUMMY_HASH = hash_password(secrets.token_urlsafe(24))


class TokenError(Exception):
    """Access-token rejection with a stable reason for the error envelope."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def create_access_token(*, user_id: int, role: str) -> tuple[str, int]:
    """Return (token, expires_in_seconds) using the configured issuer/audience."""
    settings = get_settings()
    now = datetime.now(UTC)
    expires_in = int(settings.access_token_minutes * 60)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256"), expires_in


def decode_access_token(token: str) -> dict[str, Any]:
    """Verify signature, expiry, issuer and audience; raise TokenError otherwise."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["exp", "iat", "sub", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("expired") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError("invalid") from exc
    if payload.get("type") != "access":
        raise TokenError("invalid")
    return payload


def generate_refresh_token() -> str:
    """Opaque, URL-safe refresh token (48 bytes of entropy)."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    """SHA-256 hex digest — only digests are stored (never the raw token)."""
    return hashlib.sha256(token.encode()).hexdigest()
