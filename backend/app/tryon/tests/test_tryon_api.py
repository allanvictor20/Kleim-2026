"""M14 virtual try-on (ADR-016): photo privacy, supported products, limits and adapter contract."""

from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from sqlalchemy import select

from app.catalog.models import Category
from app.core.config import settings
from app.integrations import tryon as tryon_adapter
from app.integrations.tryon import FakeTryOn, GradioTryOn, TryOnUnavailable, set_tryon
from tests.factories import auth, make_user
from tests.factories_catalog import make_product, make_store

BASE = "/api/v1"


def jpeg(width: int = 600, height: int = 1000, colour: tuple[int, int, int] = (180, 150, 120)) -> bytes:
    """A JPEG carrying EXIF (camera make), like a phone photo."""
    image = Image.new("RGB", (width, height), colour)
    exif = image.getexif()
    exif[0x010F] = "PhoneMaker"  # Make
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif)
    return buffer.getvalue()


@pytest.fixture
def fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(settings, "tryon_photo_dir", str(tmp_path / "private" / "tryon"))
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    provider = FakeTryOn()
    set_tryon(provider)
    yield provider
    set_tryon(None)


async def category(session: Any, slug: str) -> Category:
    found = await session.scalar(select(Category).where(Category.slug == slug))
    if found is None:  # other tests empty the table between runs
        found = Category(slug=slug, name=slug)
        session.add(found)
        await session.commit()
    return found


async def product_in(
    session: Any, slug: str, *, image: bool = True, status: str = "active", store_status: str = "active"
) -> Any:
    seller = await make_user(session, "seller")
    store = await make_store(session, seller, status=store_status)
    product = await make_product(session, store, status=status, image=image)
    product.category_id = (await category(session, slug)).id
    if image:
        key = f"test/{product.id}.jpg"
        path = Path(settings.upload_dir) / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(jpeg(500, 600, (20, 40, 160)))
        product.images[0].url = f"{settings.api_base_url}/uploads/{key}"
    await session.commit()
    return product


async def upload(client: Any, user: Any, data: bytes | None = None, content_type: str = "image/jpeg") -> Any:
    files = {"photo": ("me.jpg", data if data is not None else jpeg(), content_type)}
    return await client.put(f"{BASE}/me/try-on/photo", files=files, headers=auth(user))


# ------------------------------------------------------------------ photo


@pytest.mark.db
async def test_photo_save_strips_metadata_and_can_be_deleted(client, session, fake) -> None:  # type: ignore[no-untyped-def]
    customer = await make_user(session, "customer")
    status = await client.get(f"{BASE}/me/try-on/photo", headers=auth(customer))
    assert status.json() == {"has_photo": False, "updated_at": None}

    r = await upload(client, customer)
    assert r.status_code == 200, r.text
    assert r.json()["has_photo"] is True

    stored = Path(settings.tryon_photo_dir) / f"{customer.id}.jpg"
    assert stored.exists()
    assert not str(stored.resolve()).startswith(str(Path(settings.upload_dir).resolve()))  # never public
    assert dict(Image.open(stored).getexif()) == {}  # camera and GPS data removed

    assert (await client.delete(f"{BASE}/me/try-on/photo", headers=auth(customer))).status_code == 204
    assert not stored.exists()
    assert (await client.get(f"{BASE}/me/try-on/photo", headers=auth(customer))).json()["has_photo"] is False


@pytest.mark.db
async def test_photo_validation(client, session, fake) -> None:  # type: ignore[no-untyped-def]
    customer = await make_user(session, "customer")
    wrong_type = await upload(client, customer, b"hello", "text/plain")
    assert wrong_type.status_code == 422
    assert wrong_type.json()["error"]["code"] == "VALIDATION_ERROR"
    not_image = await upload(client, customer, b"not really a jpeg", "image/jpeg")
    assert not_image.status_code == 422
    tiny = await upload(client, customer, jpeg(100, 100))
    assert tiny.status_code == 422
    assert (await client.get(f"{BASE}/me/try-on/photo", headers=auth(customer))).json()["has_photo"] is False


@pytest.mark.db
async def test_photo_endpoints_need_a_customer(client, session, fake) -> None:  # type: ignore[no-untyped-def]
    assert (await client.get(f"{BASE}/me/try-on/photo")).status_code == 401
    assert (await client.delete(f"{BASE}/me/try-on/photo")).status_code == 401
    seller = await make_user(session, "seller")
    assert (await upload(client, seller)).status_code == 403
    assert (await client.get(f"{BASE}/me/try-on/photo", headers=auth(seller))).status_code == 403


# ------------------------------------------------------------------ which products


@pytest.mark.db
async def test_support_follows_category_and_visibility(client, session, fake) -> None:  # type: ignore[no-untyped-def]
    dress = await product_in(session, "women-dresses")
    shirt = await product_in(session, "men-shirts")
    shoes = await product_in(session, "women-shoes")
    no_photo = await product_in(session, "women-tops", image=False)
    hidden = await product_in(session, "women-dresses", status="hidden")
    pending_store = await product_in(session, "women-dresses", store_status="pending")

    async def support(p: Any) -> Any:
        return await client.get(f"{BASE}/products/{p.id}/try-on")

    assert (await support(dress)).json() == {"supported": True, "category": "one-pieces"}
    assert (await support(shirt)).json() == {"supported": True, "category": "tops"}
    assert (await support(shoes)).json() == {"supported": False, "category": None}
    assert (await support(no_photo)).json() == {"supported": False, "category": None}
    assert (await support(hidden)).status_code == 404
    assert (await support(pending_store)).status_code == 404


# ------------------------------------------------------------------ generating


@pytest.mark.db
async def test_try_on_returns_image_without_storing_it(client, session, fake) -> None:  # type: ignore[no-untyped-def]
    customer = await make_user(session, "customer")
    dress = await product_in(session, "women-dresses")
    await upload(client, customer)

    r = await client.post(
        f"{BASE}/products/{dress.id}/try-on", json={"photo_type": "flat-lay"}, headers=auth(customer)
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["category"] == "one-pieces" and body["photo_type"] == "flat-lay"
    assert body["image"].startswith("data:image/jpeg;base64,")
    picture = Image.open(io.BytesIO(base64.b64decode(body["image"].split(",", 1)[1])))
    assert picture.size == (600, 1000)
    assert fake.calls == [("one-pieces", "flat-lay")]
    assert sorted(p.name for p in Path(settings.tryon_photo_dir).iterdir()) == [f"{customer.id}.jpg"]

    default = await client.post(f"{BASE}/products/{dress.id}/try-on", headers=auth(customer))
    assert default.status_code == 200 and default.json()["photo_type"] == "model"


@pytest.mark.db
async def test_try_on_rules(client, session, fake) -> None:  # type: ignore[no-untyped-def]
    customer = await make_user(session, "customer")
    dress = await product_in(session, "women-dresses")
    shoes = await product_in(session, "women-shoes")

    no_photo = await client.post(f"{BASE}/products/{dress.id}/try-on", headers=auth(customer))
    assert no_photo.status_code == 409
    assert no_photo.json()["error"]["code"] == "TRYON_PHOTO_REQUIRED"

    await upload(client, customer)
    unsupported = await client.post(f"{BASE}/products/{shoes.id}/try-on", headers=auth(customer))
    assert unsupported.status_code == 409
    assert unsupported.json()["error"]["code"] == "TRYON_NOT_SUPPORTED"

    bad_type = await client.post(
        f"{BASE}/products/{dress.id}/try-on", json={"photo_type": "sideways"}, headers=auth(customer)
    )
    assert bad_type.status_code == 422

    fake.fail = True
    down = await client.post(f"{BASE}/products/{dress.id}/try-on", headers=auth(customer))
    assert down.status_code == 503
    assert down.json()["error"]["code"] == "TRYON_UNAVAILABLE"
    assert fake.calls == [("one-pieces", "model")]  # only the outage reached the model


@pytest.mark.db
async def test_try_on_is_rate_limited(client, session, fake, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(settings, "tryon_hourly_limit", 2)
    customer = await make_user(session, "customer")
    dress = await product_in(session, "women-dresses")
    await upload(client, customer)
    for _ in range(2):
        ok = await client.post(f"{BASE}/products/{dress.id}/try-on", headers=auth(customer))
        assert ok.status_code == 200
    limited = await client.post(f"{BASE}/products/{dress.id}/try-on", headers=auth(customer))
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMITED"


@pytest.mark.db
async def test_try_on_needs_a_customer(client, session, fake) -> None:  # type: ignore[no-untyped-def]
    dress = await product_in(session, "women-dresses")
    assert (await client.post(f"{BASE}/products/{dress.id}/try-on")).status_code == 401
    rider = await make_user(session, "rider")
    assert (await client.post(f"{BASE}/products/{dress.id}/try-on", headers=auth(rider))).status_code == 403


# ------------------------------------------------------------------ units (no database)


async def test_garment_photo_read_from_uploads_by_full_or_relative_url(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.tryon.service import _garment_bytes

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    (tmp_path / "uploads" / "seed").mkdir(parents=True)
    (tmp_path / "uploads" / "seed" / "dress.jpg").write_bytes(b"pixels")
    assert await _garment_bytes("/uploads/seed/dress.jpg") == b"pixels"  # how seed data stores photos
    assert await _garment_bytes(f"{settings.api_base_url}/uploads/seed/dress.jpg") == b"pixels"


async def test_garment_photo_outside_uploads_is_refused(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.core.errors import DomainError
    from app.tryon.service import _garment_bytes

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    (tmp_path / "secret.txt").write_text("private")
    with pytest.raises(DomainError) as err:
        await _garment_bytes(f"{settings.api_base_url}/uploads/../secret.txt")
    assert err.value.code == "TRYON_UNAVAILABLE"
    with pytest.raises(DomainError):
        await _garment_bytes("/uploads/../../secret.txt")
    with pytest.raises(DomainError):
        await _garment_bytes("file:///etc/passwd")


class _RecordingClient:
    """Stands in for gradio_client.Client; records how the notebook's API is called."""

    instances: list[_RecordingClient] = []

    def __init__(self, url: str, verbose: bool = True) -> None:
        self.url = url
        self.calls: list[tuple[Any, ...]] = []
        self.fail = False
        _RecordingClient.instances.append(self)

    def predict(self, *args: Any, api_name: str) -> str:
        self.calls.append((*args, api_name))
        if self.fail:
            raise ValueError("queue full")
        out = Path(args[0]["path"] if isinstance(args[0], dict) else args[0]).with_name("out.png")
        Image.new("RGB", (576, 864), (1, 2, 3)).save(out)
        return str(out)


async def test_gradio_adapter_matches_the_notebook_api(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import gradio_client

    _RecordingClient.instances.clear()
    monkeypatch.setattr(gradio_client, "Client", _RecordingClient)
    adapter = GradioTryOn("https://example.gradio.live", steps=20)

    result = await adapter.generate(jpeg(), jpeg(400, 500), "bottoms", "flat-lay")
    assert Image.open(io.BytesIO(result)).size == (576, 864)
    (call,) = _RecordingClient.instances[0].calls
    # person, garment, category, photo type, steps, endpoint: the order Cell 5 of the notebook expects
    assert call[2:] == ("bottoms", "flat-lay", 20, "/tryon")

    _RecordingClient.instances[0].fail = True
    with pytest.raises(TryOnUnavailable):
        await adapter.generate(jpeg(), jpeg(), "tops", "model")
    assert adapter._client is None  # reconnects next time, in case the notebook link changed


async def test_gradio_adapter_unreachable(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import gradio_client

    def refuse(*_: Any, **__: Any) -> Any:
        raise ConnectionError("refused")

    monkeypatch.setattr(gradio_client, "Client", refuse)
    with pytest.raises(TryOnUnavailable):
        await GradioTryOn("https://gone.gradio.live").generate(jpeg(), jpeg(), "tops", "model")


def test_default_provider_is_the_fake(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(settings, "tryon_provider", "fake")
    set_tryon(None)
    assert isinstance(tryon_adapter.get_tryon(), FakeTryOn)
    set_tryon(None)
