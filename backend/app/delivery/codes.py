"""Pickup, drop-off and return codes (ADR-012, SDD §21).

The column stores ``nonce$hash``. The 4-digit code is derived from the server secret, the delivery,
the kind and the nonce, so it can be shown to the party who gives it without being stored in plain
text. Five wrong attempts lock the code until operations reissue it.
"""

from __future__ import annotations

import secrets
import uuid

from app.core.errors import DomainError
from app.core.redis import get_redis
from app.core.security import derive_code, hash_secret, verify_secret

KINDS = ("pickup", "dropoff", "return")
MAX_ATTEMPTS = 5


def issue(delivery_id: uuid.UUID, kind: str) -> str:
    nonce = secrets.token_hex(4)
    code = derive_code(str(delivery_id), kind, nonce)
    return f"{nonce}${hash_secret(code, purpose=f'handover:{kind}')}"


def reveal(delivery_id: uuid.UUID, kind: str, stored: str | None) -> str | None:
    if not stored or "$" not in stored:
        return None
    return derive_code(str(delivery_id), kind, stored.split("$", 1)[0])


def _keys(delivery_id: uuid.UUID, kind: str) -> tuple[str, str]:
    return f"code:att:{delivery_id}:{kind}", f"code:lock:{delivery_id}:{kind}"


async def is_locked(delivery_id: uuid.UUID, kind: str) -> bool:
    return bool(await get_redis().exists(_keys(delivery_id, kind)[1]))


async def verify(delivery_id: uuid.UUID, kind: str, stored: str | None, code: str) -> None:
    """Raise CODE_LOCKED or CODE_INVALID (with attempts left); return on success."""
    attempts_key, lock_key = _keys(delivery_id, kind)
    redis = get_redis()
    if await redis.exists(lock_key):
        raise DomainError("CODE_LOCKED", "This code is locked after too many tries. Call Kleim support.")
    digest = stored.split("$", 1)[1] if stored and "$" in stored else ""
    if digest and verify_secret(code.strip(), digest, purpose=f"handover:{kind}"):
        await redis.delete(attempts_key)
        return
    used = int(await redis.incr(attempts_key))
    await redis.expire(attempts_key, 7 * 86400)
    if used >= MAX_ATTEMPTS:
        await redis.set(lock_key, "1")
        raise DomainError("CODE_LOCKED", "Too many wrong codes. The code is locked; call Kleim support.")
    who = {"pickup": "the store", "dropoff": "the customer", "return": "the store"}[kind]
    raise DomainError(
        "CODE_INVALID",
        f"That code doesn’t match. Ask {who} to read it again.",
        {"attempts_left": MAX_ATTEMPTS - used},
    )


async def unlock(delivery_id: uuid.UUID, kind: str) -> None:
    attempts_key, lock_key = _keys(delivery_id, kind)
    await get_redis().delete(attempts_key, lock_key)
