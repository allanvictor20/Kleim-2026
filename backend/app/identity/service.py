"""Email + password accounts (ADR-015), phone OTP, token issue/rotation and roles (AUTH-01..03)."""

from __future__ import annotations

import json
import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit
from app.core import ratelimit
from app.core.clock import now
from app.core.config import settings
from app.core.db import commit
from app.core.errors import DomainError, Forbidden, NotFound, Unauthorized, validation_error
from app.core.events import bus
from app.core.redis import get_redis
from app.core.security import (
    create_access_token,
    hash_password,
    hash_secret,
    new_refresh_token,
    numeric_code,
    token_digest,
    verify_password,
    verify_secret,
)
from app.identity import repository
from app.identity.models import ROLES, OtpCode, User, UserRole
from app.integrations.sms import get_sms

log = logging.getLogger("kleim.identity")

PHONE_RE = re.compile(r"^\+[1-9]\d{8,14}$")
OTP_TTL = timedelta(minutes=5)
OTP_MAX_ATTEMPTS = 5
SELF_SERVICE_ROLES = {"seller", "rider"}


@dataclass
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int
    is_new_user: bool = False


@dataclass
class CurrentUser:
    id: uuid.UUID
    phone: str
    roles: dict[str, str] = field(default_factory=dict)

    def has(self, role: str, *, allow_pending: bool = False) -> bool:
        status = self.roles.get(role)
        return status == "approved" or (allow_pending and status == "pending")

    def any_of(self, *roles: str) -> bool:
        return any(self.has(r) for r in roles)

    @property
    def is_staff(self) -> bool:
        return self.any_of("support", "admin", "finance")


def normalise_phone(phone: str) -> str:
    value = re.sub(r"[\s-]", "", phone or "")
    if value.startswith("0") and len(value) == 10:
        value = "+256" + value[1:]
    if not PHONE_RE.match(value):
        raise validation_error(
            "Enter the phone number in international format", phone="must look like +2567…"
        )
    return value


# ------------------------------------------------------------------ email and password

BAD_LOGIN = "That email and password don’t match. Check them and try again."


async def register(
    session: AsyncSession,
    *,
    full_name: str,
    email: str,
    phone: str,
    password: str,
    role: str,
    client_ip: str,
) -> TokenPair:
    """Create an account. Everyone is a customer; seller and rider start pending (M1 rule)."""
    await ratelimit.hit(f"register:ip:{client_ip}", 20, 60 * 60)
    phone = normalise_phone(phone)
    email = email.strip().lower()
    if await repository.get_user_by_email(session, email):
        raise validation_error("That email already has an account. Sign in instead.", email="already in use")
    if await repository.phone_taken(session, phone):
        raise validation_error(
            "That phone number already has an account. Sign in instead.", phone="already in use"
        )
    roles = [UserRole(role="customer", status="approved")]
    if role in SELF_SERVICE_ROLES:
        roles.append(UserRole(role=role, status="pending"))
    user = await repository.add_user(
        session,
        User(
            phone=phone,
            email=email,
            password_hash=hash_password(password),
            terms_accepted_at=now(),
            status="active",
            roles=roles,
        ),
    )
    await bus.publish(
        session, "user.registered", {"user_id": str(user.id), "phone": phone, "display_name": full_name}
    )
    if role in SELF_SERVICE_ROLES:
        await bus.publish(session, "user.role_requested", {"user_id": str(user.id), "role": role})
    tokens = await issue_tokens(user)
    tokens.is_new_user = True
    await commit(session)
    return tokens


async def login(session: AsyncSession, email: str, password: str, client_ip: str) -> TokenPair:
    """Same answer for an unknown email and a wrong password, so accounts cannot be enumerated."""
    email = email.strip().lower()
    await ratelimit.hit(f"login:email:{email}", 10, 15 * 60)
    await ratelimit.hit(f"login:ip:{client_ip}", 60, 15 * 60)
    user = await repository.get_user_by_email(session, email)
    if user is None or not user.password_hash or not verify_password(user.password_hash, password):
        raise Unauthorized(BAD_LOGIN)
    if user.status != "active":
        raise Forbidden("This account is suspended. Contact Kleim support.")
    await ratelimit.reset(f"login:email:{email}")
    return await issue_tokens(user)


async def change_password(session: AsyncSession, user_id: uuid.UUID, current: str | None, new: str) -> None:
    """Accounts created by phone code have no password yet and may set one without the old one."""
    user = await get_user(session, user_id)
    if user.password_hash and not (current and verify_password(user.password_hash, current)):
        raise validation_error("Your current password is not correct", current_password="does not match")
    user.password_hash = hash_password(new)
    await record_audit(session, user_id, "user.password_changed", "user", user_id, None, None)
    await commit(session)


async def update_phone(session: AsyncSession, user_id: uuid.UUID, phone: str) -> None:
    user = await get_user(session, user_id)
    phone = normalise_phone(phone)
    if await repository.phone_taken(session, phone, user_id):
        raise validation_error("That phone number is used by another account", phone="already in use")
    user.phone = phone


# ------------------------------------------------------------------ OTP


async def request_otp(session: AsyncSession, phone: str, client_ip: str, purpose: str = "login") -> None:
    phone = normalise_phone(phone)
    await ratelimit.hit(f"otp:phone:{phone}", 3, 15 * 60)
    await ratelimit.hit(f"otp:ip:{client_ip}", 20, 60 * 60)
    code = numeric_code(6)
    await repository.replace_otp(
        session,
        OtpCode(
            phone=phone,
            code_hash=hash_secret(code, purpose="otp"),
            purpose=purpose,
            expires_at=now() + OTP_TTL,
            attempts=0,
        ),
    )
    await commit(session)
    try:
        await get_sms().send(phone, f"Kleim: your code is {code}. It expires in 5 minutes. Never share it.")
    except Exception:  # the response is identical either way (no account enumeration)
        log.exception("OTP SMS failed")


async def verify_otp(session: AsyncSession, phone: str, code: str, purpose: str = "login") -> TokenPair:
    phone = normalise_phone(phone)
    otp = await repository.latest_otp(session, phone, purpose)
    if otp is None:
        raise DomainError("OTP_INVALID", "That code doesn’t match. Request a new code.", {"attempts_left": 0})
    if otp.expires_at <= now():
        raise DomainError("OTP_EXPIRED", "That code has expired. Request a new one.")
    if otp.attempts >= OTP_MAX_ATTEMPTS:
        raise DomainError("OTP_INVALID", "Too many wrong codes. Request a new code.", {"attempts_left": 0})
    if not verify_secret(code, otp.code_hash, purpose="otp"):
        otp.attempts += 1
        left = OTP_MAX_ATTEMPTS - otp.attempts
        await commit(session)
        raise DomainError(
            "OTP_INVALID", "That code doesn’t match. Check the SMS and try again.", {"attempts_left": left}
        )

    await repository.delete_otp(session, otp)
    user = await repository.get_user_by_phone(session, phone)
    is_new = user is None
    if user is None:
        user = await repository.add_user(
            session, User(phone=phone, status="active", roles=[UserRole(role="customer", status="approved")])
        )
        await bus.publish(session, "user.registered", {"user_id": str(user.id), "phone": phone})
    if user.status != "active":
        await commit(session)
        raise Forbidden("This account is suspended. Contact Kleim support.")
    tokens = await issue_tokens(user)
    tokens.is_new_user = is_new
    await commit(session)
    return tokens


# ------------------------------------------------------------------ tokens


def approved_roles(user: User) -> list[str]:
    return sorted(r.role for r in user.roles if r.status == "approved")


async def issue_tokens(user: User, family: str | None = None) -> TokenPair:
    redis: Any = get_redis()
    family = family or uuid.uuid4().hex
    refresh = new_refresh_token()
    digest = token_digest(refresh)
    ttl = settings.refresh_token_days * 86400
    await redis.set(f"rt:{digest}", json.dumps({"user_id": str(user.id), "family": family}), ex=ttl)
    await redis.sadd(f"rtfam:{family}", digest)
    await redis.expire(f"rtfam:{family}", ttl)
    return TokenPair(
        access_token=create_access_token(user.id, approved_roles(user)),
        refresh_token=refresh,
        expires_in=settings.access_token_minutes * 60,
    )


async def _revoke_family(family: str) -> None:
    redis: Any = get_redis()
    digests = await redis.smembers(f"rtfam:{family}")
    for d in digests:
        await redis.delete(f"rt:{d}")
    await redis.delete(f"rtfam:{family}")


async def refresh(session: AsyncSession, refresh_token: str | None) -> TokenPair:
    """Rotate: each refresh token works once. Reusing an old one revokes the whole family."""
    if not refresh_token:
        raise Unauthorized()
    redis: Any = get_redis()
    digest = token_digest(refresh_token)
    raw = await redis.get(f"rt:{digest}")
    if raw is None:
        reused_family = await redis.get(f"rtused:{digest}")
        if reused_family:
            await _revoke_family(reused_family)
            log.warning("Refresh token reuse detected; session family revoked")
        raise Unauthorized("Your session has ended. Please sign in again.")
    data = json.loads(raw)
    await redis.delete(f"rt:{digest}")
    await redis.srem(f"rtfam:{data['family']}", digest)
    await redis.set(f"rtused:{digest}", data["family"], ex=settings.refresh_token_days * 86400)
    user = await repository.get_user(session, uuid.UUID(data["user_id"]))
    if user is None or user.status != "active":
        await _revoke_family(data["family"])
        raise Unauthorized("Your session has ended. Please sign in again.")
    return await issue_tokens(user, data["family"])


async def logout(refresh_token: str | None) -> None:
    if not refresh_token:
        return
    raw = await get_redis().get(f"rt:{token_digest(refresh_token)}")
    if raw:
        await _revoke_family(json.loads(raw)["family"])


# ------------------------------------------------------------------ users and roles


async def load_current_user(session: AsyncSession, user_id: uuid.UUID) -> CurrentUser:
    user = await repository.get_user(session, user_id)
    if user is None or user.status != "active":
        raise Unauthorized("Your session has ended. Please sign in again.")
    return CurrentUser(user.id, user.phone, {r.role: r.status for r in user.roles})


async def get_user(session: AsyncSession, user_id: uuid.UUID) -> User:
    user = await repository.get_user(session, user_id)
    if user is None:
        raise NotFound("User")
    return user


async def get_user_by_phone(session: AsyncSession, phone: str) -> User | None:
    return await repository.get_user_by_phone(session, normalise_phone(phone))


async def phones_for(session: AsyncSession, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    return {u.id: u.phone for u in await repository.get_users(session, user_ids)}


async def update_email(session: AsyncSession, user_id: uuid.UUID, email: str | None) -> None:
    user = await get_user(session, user_id)
    if email and await repository.email_taken(session, email, user_id):
        raise validation_error("That email is already used by another account", email="already in use")
    user.email = email


async def request_role(session: AsyncSession, user: CurrentUser, role: str) -> UserRole:
    """A customer asks to become a seller or rider; the role starts pending (M1 rule)."""
    if role not in SELF_SERVICE_ROLES:
        raise Forbidden("This role is assigned by Kleim staff")
    existing = await repository.get_role(session, user.id, role)
    if existing:
        return existing
    row = UserRole(user_id=user.id, role=role, status="pending")
    session.add(row)
    await session.flush()
    await bus.publish(session, "user.role_requested", {"user_id": str(user.id), "role": role})
    await commit(session)
    return row


async def set_role_status(
    session: AsyncSession, user_id: uuid.UUID, role: str, status: str, actor_id: uuid.UUID | None
) -> UserRole:
    """Approve, suspend or grant a role (admin console in M10; CLI before that). Audited."""
    if role not in ROLES or status not in ("pending", "approved", "suspended"):
        raise validation_error("Unknown role or status", role=role)
    row = await repository.get_role(session, user_id, role)
    before = {"status": row.status} if row else None
    if row is None:
        await get_user(session, user_id)
        row = UserRole(user_id=user_id, role=role, status=status)
        session.add(row)
    else:
        row.status = status
    await session.flush()
    await record_audit(
        session, actor_id, f"role.{status}", "user", user_id, before, {"role": role, "status": status}
    )
    await bus.publish(
        session, f"user.role_{status}", {"user_id": str(user_id), "role": role, "actor": str(actor_id)}
    )
    return row


async def set_user_status(
    session: AsyncSession, user_id: uuid.UUID, status: str, actor_id: uuid.UUID | None
) -> User:
    user = await get_user(session, user_id)
    before = {"status": user.status}
    user.status = status
    await record_audit(session, actor_id, f"user.{status}", "user", user_id, before, {"status": status})
    return user


async def users_with_role(
    session: AsyncSession, role: str, status: str | None = None
) -> list[tuple[User, UserRole]]:
    return list(await repository.users_with_role(session, role, status))


async def prune_otps(session: AsyncSession) -> int:
    """OTP rows are deleted 24 hours after expiry (Database Design §7)."""
    count = await repository.prune_otps(session, now() - timedelta(hours=24))
    await commit(session)
    return count
