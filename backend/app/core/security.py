"""Tokens, secret hashing and short numeric codes (SDD §21)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.clock import now
from app.core.config import settings
from app.core.errors import Unauthorized

_ph = PasswordHasher()


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def hash_secret(value: str, *, purpose: str) -> str:
    """Keyed hash for short secrets (OTP, handover codes) so a database leak cannot be brute-forced."""
    key = f"{settings.jwt_secret}:{purpose}".encode()
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()


def verify_secret(value: str, digest: str, *, purpose: str) -> bool:
    return hmac.compare_digest(hash_secret(value, purpose=purpose), digest)


def numeric_code(digits: int) -> str:
    return "".join(secrets.choice("0123456789") for _ in range(digits))


def derive_code(*parts: str, digits: int = 4) -> str:
    """Deterministic code from server secret + parts; lets us re-display a code we only store hashed."""
    mac = hmac.new(settings.jwt_secret.encode(), "|".join(parts).encode(), hashlib.sha256).digest()
    return str(int.from_bytes(mac[:8], "big") % (10**digits)).zfill(digits)


def create_access_token(user_id: uuid.UUID, roles: list[str]) -> str:
    issued = now()
    claims: dict[str, Any] = {
        "sub": str(user_id),
        "roles": roles,
        "type": "access",
        "iat": int(issued.timestamp()),
        "exp": int((issued + timedelta(minutes=settings.access_token_minutes)).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        claims: dict[str, Any] = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            options={"verify_exp": False},
        )
    except jwt.PyJWTError as exc:
        raise Unauthorized("Your session is invalid. Please sign in again.") from exc
    if claims.get("type") != "access" or int(claims.get("exp", 0)) < int(now().timestamp()):
        raise Unauthorized("Your session has expired. Please sign in again.")
    return claims


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
