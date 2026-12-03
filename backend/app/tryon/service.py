"""Virtual try-on rules (ADR-016).

Only active products from active stores, in a supported category, can be tried on. The customer must
have saved a photo. Each customer gets ``TRYON_HOURLY_LIMIT`` generations per hour because the model
runs on a shared graphics card.
"""

from __future__ import annotations

import base64
import io
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog import service as catalog
from app.core import ratelimit
from app.core.config import settings
from app.core.errors import DomainError, NotFound, validation_error
from app.identity.service import CurrentUser
from app.integrations.tryon import TryOnUnavailable, get_tryon, to_jpeg
from app.stores import service as stores
from app.tryon import repository
from app.tryon.schemas import TryOnPhotoStatus, TryOnResult, TryOnSupport

# Category slug (see migration 0003) -> the model's garment type. Anything not listed (shoes, bags,
# jewellery, parent categories) cannot be tried on.
CATEGORY_TO_GARMENT: dict[str, str] = {
    "women-dresses": "one-pieces",
    "women-tops": "tops",
    "women-skirts": "bottoms",
    "women-trousers": "bottoms",
    "women-traditional": "one-pieces",  # gomesi
    "men-shirts": "tops",
    "men-trousers": "bottoms",
    "men-suits": "tops",  # the blazer; trousers are tried on separately
    "men-traditional": "one-pieces",  # kanzu
}

PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_PHOTO_BYTES = 10 * 1024 * 1024  # phone cameras produce large files; we shrink them below
MAX_GARMENT_BYTES = 10 * 1024 * 1024
MAX_SIDE = 1536  # the model works at 576x864; larger images only cost time


# ------------------------------------------------------------------ the customer's photo


def clean_photo(data: bytes, content_type: str) -> bytes:
    """Validate, apply the phone's rotation, drop EXIF (GPS, device) and shrink. Returns JPEG bytes."""
    if content_type not in PHOTO_TYPES:
        raise validation_error("Use a JPG, PNG or WebP photo", photo="Unsupported file type")
    if len(data) > MAX_PHOTO_BYTES:
        raise validation_error("Photos must be 10 MB or smaller", photo="File too large")
    try:
        opened = Image.open(io.BytesIO(data))
        image: Image.Image = ImageOps.exif_transpose(opened)
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise validation_error("That file is not a readable image", photo="Not an image") from exc
    if min(image.size) < 256:
        raise validation_error("Use a larger photo (at least 256 pixels on each side)", photo="Too small")
    image = image.convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    return to_jpeg(image, quality=92)  # re-encoding writes pixels only, so no metadata survives


def photo_status(user: CurrentUser) -> TryOnPhotoStatus:
    stamp = repository.updated_at(user.id)
    return TryOnPhotoStatus(has_photo=stamp is not None, updated_at=stamp)


def save_photo(user: CurrentUser, data: bytes, content_type: str) -> TryOnPhotoStatus:
    stamp = repository.save_photo(user.id, clean_photo(data, content_type))
    return TryOnPhotoStatus(has_photo=True, updated_at=stamp)


def delete_photo(user: CurrentUser) -> None:
    repository.delete_photo(user.id)


# ------------------------------------------------------------------ products


async def _visible_product_garment(session: AsyncSession, product_id: uuid.UUID) -> tuple[str | None, str]:
    """Return (garment type or None, first image URL) for a product customers can see."""
    product = await catalog.get_product(session, product_id)
    if product is None or product.status != "active":
        raise NotFound("Product")
    store = await stores.get_data(session, product.store_id)
    if store.status != "active":
        raise NotFound("Product")
    image = catalog.first_image(product)
    slug = (await catalog.category_slugs(session)).get(product.category_id) if product.category_id else None
    garment = CATEGORY_TO_GARMENT.get(slug or "")
    return (garment if image else None), image or ""


async def support(session: AsyncSession, product_id: uuid.UUID) -> TryOnSupport:
    garment, _ = await _visible_product_garment(session, product_id)
    return TryOnSupport(supported=garment is not None, category=garment)  # type: ignore[arg-type]


def _local_upload_key(url: str) -> str | None:
    """Key of a photo in our own uploads folder, whether stored as a full or a relative URL."""
    for prefix in (f"{settings.api_base_url.rstrip('/')}/uploads/", "/uploads/"):
        if url.startswith(prefix):
            return url.removeprefix(prefix)
    return None


async def _garment_bytes(url: str) -> bytes:
    """Product photos are ours: local uploads are read from disk; Cloudinary photos are downloaded."""
    key = _local_upload_key(url)
    if key is not None:
        root = Path(settings.upload_dir).resolve()
        path = (root / key).resolve()
        if root in path.parents and path.is_file():
            return path.read_bytes()
    elif urlparse(url).scheme in ("http", "https"):
        try:
            async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
                response = await client.get(url)
            if response.status_code == 200 and len(response.content) <= MAX_GARMENT_BYTES:
                return response.content
        except httpx.HTTPError:
            pass
    raise DomainError("TRYON_UNAVAILABLE", "We couldn't load this item's photo. Please try again later.")


# ------------------------------------------------------------------ generating


async def try_on(
    session: AsyncSession, user: CurrentUser, product_id: uuid.UUID, photo_type: str
) -> TryOnResult:
    garment, image_url = await _visible_product_garment(session, product_id)
    if garment is None:
        raise DomainError("TRYON_NOT_SUPPORTED", "Try-on isn't available for this item.")
    person = repository.load_photo(user.id)
    if person is None:
        raise DomainError("TRYON_PHOTO_REQUIRED", "Add a full-body photo of yourself first.")
    await ratelimit.hit(f"tryon:{user.id}", settings.tryon_hourly_limit, 3600)

    garment_image = await _garment_bytes(image_url)
    started = time.monotonic()
    try:
        result = await get_tryon().generate(person, garment_image, garment, photo_type)
    except TryOnUnavailable as exc:
        raise DomainError("TRYON_UNAVAILABLE", str(exc)) from exc
    return TryOnResult(
        image="data:image/jpeg;base64," + base64.b64encode(result).decode("ascii"),
        category=garment,  # type: ignore[arg-type]
        photo_type=photo_type,  # type: ignore[arg-type]
        generated_in_ms=int((time.monotonic() - started) * 1000),
    )
