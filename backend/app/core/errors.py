"""Domain errors and handlers producing the SDD §15.1 error shape.

Codes come from the API Specification §5 catalogue; clients branch on ``code``.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.middleware import get_request_id

log = logging.getLogger("kleim.errors")

ERROR_STATUS: dict[str, int] = {
    "VALIDATION_ERROR": 422,
    "UNAUTHORIZED": 401,
    "FORBIDDEN": 403,
    "NOT_FOUND": 404,
    "RATE_LIMITED": 429,
    "OUTSIDE_SERVICE_AREA": 422,
    "CART_STORE_CONFLICT": 409,
    "OUT_OF_STOCK": 409,
    "PRICE_CHANGED": 409,
    "COUPON_INVALID": 422,
    "INVALID_TRANSITION": 409,
    "SELLER_DEADLINE_PASSED": 409,
    "PAYMENT_FAILED": 409,
    "IDEMPOTENCY_CONFLICT": 409,
    "CODE_INVALID": 400,
    "CODE_LOCKED": 423,
    "RIDER_BUSY": 409,
    "CASH_LIMIT_REACHED": 409,
    "STORE_NOT_ACTIVE": 409,
    "PRODUCT_NOT_PUBLISHABLE": 409,
    "STOCK_BELOW_RESERVED": 409,
    "CONFLICT": 409,
    "TRYON_PHOTO_REQUIRED": 409,
    "TRYON_NOT_SUPPORTED": 409,
    "TRYON_UNAVAILABLE": 503,
    "INTERNAL_ERROR": 500,
}

_HTTP_TO_CODE = {
    400: "VALIDATION_ERROR",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "NOT_FOUND",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
}


class DomainError(Exception):
    """Raise from services; the handler turns it into the standard error body."""

    def __init__(
        self,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
        *,
        status: int | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}
        self.status = status or ERROR_STATUS.get(code, 400)
        self.headers = headers


class NotFound(DomainError):
    def __init__(self, what: str = "Resource") -> None:
        super().__init__("NOT_FOUND", f"{what} not found")


class Forbidden(DomainError):
    def __init__(self, message: str = "You are not allowed to do this") -> None:
        super().__init__("FORBIDDEN", message)


class Unauthorized(DomainError):
    def __init__(self, message: str = "Sign in to continue") -> None:
        super().__init__("UNAUTHORIZED", message)


def validation_error(message: str, **fields: str) -> DomainError:
    return DomainError(
        "VALIDATION_ERROR",
        message,
        {"fields": [{"field": k, "message": v} for k, v in fields.items()]} if fields else None,
    )


def error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"code": code, "message": message, "request_id": get_request_id()}
    if details:
        body["details"] = details
    return {"error": body}


def error_response(
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    status: int | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        error_body(code, message, details),
        status_code=status or ERROR_STATUS.get(code, 400),
        headers=headers,
    )


async def _domain_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainError)
    return error_response(exc.code, exc.message, exc.details, exc.status, exc.headers)


async def _validation_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    fields = [
        {
            "field": ".".join(str(p) for p in err.get("loc", ()) if p not in ("body", "query", "path")),
            "message": str(err.get("msg", "")),
        }
        for err in exc.errors()
    ]
    return error_response("VALIDATION_ERROR", "Some fields are missing or invalid", {"fields": fields})


async def _http_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    default = "INTERNAL_ERROR" if exc.status_code >= 500 else "CONFLICT"
    code = _HTTP_TO_CODE.get(exc.status_code, default)
    message = exc.detail if isinstance(exc.detail, str) else code.replace("_", " ").capitalize()
    return error_response(code, message, status=exc.status_code, headers=getattr(exc, "headers", None))


async def _unhandled_handler(_: Request, exc: Exception) -> JSONResponse:
    log.exception("Unhandled error", exc_info=exc)
    return error_response("INTERNAL_ERROR", "Something went wrong. Please try again later.", status=500)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _domain_handler)
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(StarletteHTTPException, _http_handler)
    app.add_exception_handler(Exception, _unhandled_handler)
