"""FastAPI dependencies for authentication and role checks (SDD §21, API Specification §2.1).

Every module imports these to protect its routes: ``Depends(require_role("seller"))``.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.errors import Forbidden, Unauthorized
from app.core.security import decode_access_token
from app.identity.service import CurrentUser, load_current_user

_bearer = HTTPBearer(auto_error=False)


def _token_from(request: Request, creds: HTTPAuthorizationCredentials | None) -> str | None:
    if creds and creds.scheme.lower() == "bearer":
        return creds.credentials
    # EventSource cannot send headers; allow the query parameter for SSE streams only.
    if request.url.path.endswith("/events"):
        return request.query_params.get("access_token")
    return None


async def user_from_token(session: AsyncSession, token: str | None) -> CurrentUser:
    if not token:
        raise Unauthorized()
    claims = decode_access_token(token)
    return await load_current_user(session, uuid.UUID(claims["sub"]))


async def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_session),
) -> CurrentUser:
    user = await user_from_token(session, _token_from(request, creds))
    request.state.user_id = user.id
    return user


async def get_optional_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_session),
) -> CurrentUser | None:
    token = _token_from(request, creds)
    if not token:
        return None
    try:
        return await user_from_token(session, token)
    except Unauthorized:
        return None


def require_role(*roles: str, allow_pending: bool = False) -> Callable[..., Awaitable[CurrentUser]]:
    """Caller must hold at least one of ``roles`` (approved, or pending when allowed)."""

    async def dependency(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not any(user.has(r, allow_pending=allow_pending) for r in roles):
            raise Forbidden("Your account does not have access to this")
        return user

    return dependency


require_customer = require_role("customer")
require_seller = require_role("seller")
require_rider = require_role("rider")
require_support = require_role("support", "admin")
require_finance = require_role("finance", "admin")
require_admin = require_role("admin")
