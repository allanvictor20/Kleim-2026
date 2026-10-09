"""Opaque cursor pagination, 20 items per page (API Specification §2.3)."""

from __future__ import annotations

import base64
import json
from typing import Any, Generic, TypeVar

from pydantic import BaseModel

from app.core.errors import validation_error

PAGE_SIZE = 20
T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None = None


def encode_cursor(data: dict[str, Any]) -> str:
    raw = json.dumps(data, separators=(",", ":"), default=str).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str | None) -> dict[str, Any] | None:
    if not cursor:
        return None
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode()))
    except (ValueError, json.JSONDecodeError) as exc:
        raise validation_error("The page cursor is invalid", cursor="invalid") from exc
    if not isinstance(data, dict):
        raise validation_error("The page cursor is invalid", cursor="invalid")
    return data


def offset_from(cursor: str | None) -> int:
    data = decode_cursor(cursor)
    return int(data.get("o", 0)) if data else 0


def next_offset_cursor(offset: int, returned: int, has_more: bool) -> str | None:
    return encode_cursor({"o": offset + returned}) if has_more else None
