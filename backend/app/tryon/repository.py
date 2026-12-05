"""Try-on photo storage: one JPEG per customer, kept outside the public uploads folder (ADR-016).

Photos are files rather than rows: nothing else needs to query them, and deleting the file is the
whole erasure. Paths come only from the user's UUID, so no input can point outside the folder.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import settings


def _path(user_id: uuid.UUID) -> Path:
    return Path(settings.tryon_photo_dir) / f"{user_id}.jpg"


def save_photo(user_id: uuid.UUID, jpeg: bytes) -> datetime:
    path = _path(user_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_bytes(jpeg)
    temp.replace(path)  # atomic: a half-written photo is never used
    return updated_at(user_id) or datetime.now(UTC)


def load_photo(user_id: uuid.UUID) -> bytes | None:
    path = _path(user_id)
    return path.read_bytes() if path.exists() else None


def updated_at(user_id: uuid.UUID) -> datetime | None:
    path = _path(user_id)
    if not path.exists():
        return None
    return datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)


def delete_photo(user_id: uuid.UUID) -> bool:
    path = _path(user_id)
    existed = path.exists()
    path.unlink(missing_ok=True)
    return existed
