"""Image storage adapter (SDD §21 Uploads).

* Cloudinary (CLOUDINARY_URL set): the browser uploads straight to Cloudinary with a signed payload.
* Local (development): the browser posts the file to ``/api/v1/seller/uploads/local``; we check the
  type and size, strip EXIF (removes GPS) and save it under a random key.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import secrets
import time
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlparse

from PIL import Image

from app.core.config import settings

ALLOWED_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_BYTES = 5 * 1024 * 1024


class UploadRejected(Exception):
    pass


class StorageProvider(Protocol):
    def sign_upload(self, folder: str) -> dict[str, Any]: ...


class CloudinaryStorage:
    def __init__(self, url: str) -> None:
        parsed = urlparse(url)  # cloudinary://key:secret@cloud_name
        self.api_key = parsed.username or ""
        self.api_secret = parsed.password or ""
        self.cloud = parsed.hostname or ""

    def sign_upload(self, folder: str) -> dict[str, Any]:
        params: dict[str, Any] = {
            "folder": folder,
            "public_id": secrets.token_hex(16),
            "timestamp": int(time.time()),
            "allowed_formats": "jpg,png,webp",
        }
        to_sign = "&".join(f"{k}={params[k]}" for k in sorted(params))
        params["signature"] = hashlib.sha1((to_sign + self.api_secret).encode()).hexdigest()
        params["api_key"] = self.api_key
        return {"upload_url": f"https://api.cloudinary.com/v1_1/{self.cloud}/image/upload", "params": params}


class LocalStorage:
    def __init__(self, root: str) -> None:
        self.root = Path(root)

    def _token(self, key: str, expires: int) -> str:
        return hmac.new(settings.jwt_secret.encode(), f"{key}:{expires}".encode(), hashlib.sha256).hexdigest()

    def sign_upload(self, folder: str) -> dict[str, Any]:
        key = f"{folder}/{secrets.token_hex(16)}"
        expires = int(time.time()) + 900
        return {
            "upload_url": f"{settings.api_base_url}/api/v1/seller/uploads/local",
            "params": {"key": key, "expires": expires, "token": self._token(key, expires)},
        }

    def check_token(self, key: str, expires: int, token: str) -> bool:
        return expires > time.time() and hmac.compare_digest(self._token(key, expires), token)

    def save(self, key: str, content_type: str, data: bytes) -> str:
        """Validate, strip metadata and store; returns the public URL."""
        if content_type not in ALLOWED_TYPES:
            raise UploadRejected("Use a JPG, PNG or WebP photo")
        if len(data) > MAX_BYTES:
            raise UploadRejected("Photos must be 5 MB or smaller")
        try:
            image = Image.open(io.BytesIO(data))
            image.load()
        except Exception as exc:
            raise UploadRejected("That file is not a readable image") from exc
        clean = Image.new(image.mode, image.size)
        clean.putdata(list(image.getdata()))  # copy pixels only: drops EXIF and GPS
        ext = ALLOWED_TYPES[content_type]
        target = self.root / f"{key}.{ext}"
        target.parent.mkdir(parents=True, exist_ok=True)
        fmt = {"jpg": "JPEG", "png": "PNG", "webp": "WEBP"}[ext]
        if fmt == "JPEG" and clean.mode not in ("RGB", "L"):
            clean = clean.convert("RGB")
        clean.save(target, fmt)
        return f"{settings.api_base_url}/uploads/{key}.{ext}"


_provider: StorageProvider | None = None


def get_storage() -> StorageProvider:
    global _provider
    if _provider is None:
        _provider = (
            CloudinaryStorage(settings.cloudinary_url)
            if settings.cloudinary_url
            else LocalStorage(settings.upload_dir)
        )
    return _provider


def set_storage(provider: StorageProvider | None) -> None:
    global _provider
    _provider = provider
