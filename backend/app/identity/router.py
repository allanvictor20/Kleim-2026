from fastapi import APIRouter, Cookie, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_session
from app.identity import service
from app.identity.deps import get_current_user
from app.identity.schemas import OtpRequest, OtpVerify, RefreshRequest, RoleOut, RoleRequest, TokenPairOut
from app.identity.service import CurrentUser, TokenPair

router = APIRouter(tags=["Auth"])

REFRESH_COOKIE = "kleim_refresh"


def _set_refresh_cookie(response: Response, tokens: TokenPair) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        tokens.refresh_token,
        max_age=settings.refresh_token_days * 86400,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/api/v1/auth",
    )


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    return (
        forwarded.split(",")[0].strip()
        if forwarded
        else (request.client.host if request.client else "unknown")
    )


@router.post("/auth/otp/request", status_code=202, summary="Send a one-time code by SMS")
async def request_otp(
    body: OtpRequest, request: Request, session: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    await service.request_otp(session, body.phone, _client_ip(request))
    return {"status": "sent"}


@router.post(
    "/auth/otp/verify", response_model=TokenPairOut, summary="Verify the code; registers on first login"
)
async def verify_otp(
    body: OtpVerify, response: Response, session: AsyncSession = Depends(get_session)
) -> TokenPair:
    tokens = await service.verify_otp(session, body.phone, body.code)
    _set_refresh_cookie(response, tokens)
    return tokens


@router.post(
    "/auth/refresh", response_model=TokenPairOut, summary="Rotate refresh token and issue a new access token"
)
async def refresh(
    response: Response,
    body: RefreshRequest | None = None,
    cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
    session: AsyncSession = Depends(get_session),
) -> TokenPair:
    tokens = await service.refresh(session, (body.refresh_token if body else None) or cookie)
    _set_refresh_cookie(response, tokens)
    return tokens


@router.post("/auth/logout", status_code=204, summary="Revoke the current refresh token")
async def logout(
    response: Response,
    body: RefreshRequest | None = None,
    cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
) -> Response:
    await service.logout((body.refresh_token if body else None) or cookie)
    response = Response(status_code=204)
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth")
    return response


@router.post(
    "/me/roles",
    response_model=RoleOut,
    status_code=201,
    tags=["Me"],
    summary="Ask to become a seller or rider (starts pending)",
)
async def request_role(
    body: RoleRequest,
    user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> RoleOut:
    row = await service.request_role(session, user, body.role)
    return RoleOut(role=row.role, status=row.status)
