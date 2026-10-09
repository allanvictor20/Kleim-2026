"""Structured JSON logging with masking of phone numbers (CONTRIBUTING §9)."""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime

from app.core.middleware import get_request_id

_PHONE = re.compile(r"\+?256\d{9}|\b07\d{8}\b")


def mask_phone(phone: str | None) -> str:
    """+256700000001 -> +25670****001"""
    if not phone:
        return ""
    value = phone.strip()
    if len(value) < 7:
        return "***"
    return value[:6] + "*" * (len(value) - 9) + value[-3:]


def mask_text(text: str) -> str:
    return _PHONE.sub(lambda m: mask_phone(m.group(0)), text)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": mask_text(record.getMessage()),
            "request_id": get_request_id(),
        }
        extra = getattr(record, "data", None)
        if isinstance(extra, dict):
            payload["data"] = {k: (mask_text(v) if isinstance(v, str) else v) for k, v in extra.items()}
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    logging.getLogger("uvicorn.access").setLevel("WARNING")
