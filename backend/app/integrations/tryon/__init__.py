"""Virtual try-on adapter (ADR-016).

* Fake (development, tests): pastes the garment onto the customer's photo so the UI can be built
  and tested without a graphics card.
* Gradio: calls a FASHN VTON v1.5 server (the free Kaggle notebook during the pilot, a rented GPU
  later) through its Gradio API. The server's ``tryon`` endpoint takes, in order: person image,
  garment image, category, garment photo type, sampling steps; it returns the generated image.

Images go in and come out as JPEG bytes so the rest of the app never touches PIL or temp files.
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
import tempfile
from dataclasses import dataclass, field
from typing import Any, Protocol

from PIL import Image

from app.core.config import settings

log = logging.getLogger("kleim.tryon")

CATEGORIES = ("tops", "bottoms", "one-pieces")
PHOTO_TYPES = ("model", "flat-lay")


class TryOnUnavailable(Exception):
    """The try-on server could not be reached or failed; the message is safe to show customers."""


class TryOnProvider(Protocol):
    async def generate(self, person: bytes, garment: bytes, category: str, photo_type: str) -> bytes: ...


def to_jpeg(image: Image.Image, quality: int = 90) -> bytes:
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=quality)
    return buffer.getvalue()


@dataclass
class FakeTryOn:
    """Returns the person photo with a garment thumbnail in the corner; records every call."""

    calls: list[tuple[str, str]] = field(default_factory=list)
    fail: bool = False

    async def generate(self, person: bytes, garment: bytes, category: str, photo_type: str) -> bytes:
        self.calls.append((category, photo_type))
        if self.fail:
            raise TryOnUnavailable("Try-on is not available right now. Please try again later.")
        result = Image.open(io.BytesIO(person)).convert("RGB")
        thumb = Image.open(io.BytesIO(garment)).convert("RGB")
        thumb.thumbnail((max(result.width // 3, 1), max(result.height // 3, 1)))
        result.paste(thumb, (8, 8))
        return to_jpeg(result)


class GradioTryOn:
    def __init__(self, url: str, steps: int = 30, timeout_seconds: int = 180) -> None:
        self.url = url
        self.steps = steps
        self.timeout_seconds = timeout_seconds
        self._client: Any = None

    def _connect(self) -> Any:
        from gradio_client import Client  # imported lazily: only needed when this provider is used

        if self._client is None:
            try:
                self._client = Client(self.url, verbose=False)
            except Exception as exc:
                log.warning("Try-on server unreachable at %s: %s", self.url, exc)
                raise TryOnUnavailable("Try-on is not available right now. Please try again later.") from exc
        return self._client

    def _run(self, person: bytes, garment: bytes, category: str, photo_type: str) -> bytes:
        from gradio_client import handle_file

        client = self._connect()
        with tempfile.TemporaryDirectory() as folder:
            person_path = os.path.join(folder, "person.jpg")
            garment_path = os.path.join(folder, "garment.jpg")
            with open(person_path, "wb") as f:
                f.write(person)
            with open(garment_path, "wb") as f:
                f.write(garment)
            try:
                result_path = client.predict(
                    handle_file(person_path),
                    handle_file(garment_path),
                    category,
                    photo_type,
                    self.steps,
                    api_name="/tryon",
                )
            except Exception as exc:
                self._client = None  # reconnect next time; the server address may have changed
                log.warning("Try-on server error: %s", exc)
                raise TryOnUnavailable("Try-on couldn't finish this time. Please try again.") from exc
            with Image.open(result_path) as image:  # read before the temporary folder disappears
                return to_jpeg(image)

    async def generate(self, person: bytes, garment: bytes, category: str, photo_type: str) -> bytes:
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._run, person, garment, category, photo_type),
                timeout=self.timeout_seconds,
            )
        except TimeoutError as exc:
            raise TryOnUnavailable("Try-on is taking too long right now. Please try again later.") from exc


_provider: TryOnProvider | None = None


def get_tryon() -> TryOnProvider:
    global _provider
    if _provider is None:
        if settings.tryon_provider == "gradio":
            if not settings.tryon_gradio_url:
                raise RuntimeError("TRYON_PROVIDER=gradio needs TRYON_GRADIO_URL")
            _provider = GradioTryOn(
                settings.tryon_gradio_url, settings.tryon_steps, settings.tryon_timeout_seconds
            )
        else:
            _provider = FakeTryOn()
    return _provider


def set_tryon(provider: TryOnProvider | None) -> None:
    global _provider
    _provider = provider
