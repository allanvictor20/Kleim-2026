"""Unit tests for security, geo, config validation, pagination and logging helpers."""

import struct
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.core import clock
from app.core.config_store import CONFIG_SPECS, validate_value
from app.core.errors import DomainError
from app.core.geo import haversine_m, point_in_polygon, point_latlng, polygon_ring
from app.core.logging import mask_phone, mask_text
from app.core.pagination import decode_cursor, encode_cursor
from app.core.ratelimit import hit
from app.core.security import (
    create_access_token,
    decode_access_token,
    derive_code,
    hash_secret,
    verify_secret,
)


def test_access_token_round_trip_and_expiry() -> None:
    uid = uuid.uuid4()
    start = datetime(2026, 10, 2, 12, 0, tzinfo=UTC)
    with clock.frozen(start):
        token = create_access_token(uid, ["customer"])
        assert decode_access_token(token)["sub"] == str(uid)
    with clock.frozen(start + timedelta(minutes=16)), pytest.raises(DomainError) as exc:
        decode_access_token(token)
    assert exc.value.code == "UNAUTHORIZED"


def test_secret_hash_is_keyed_and_purpose_bound() -> None:
    digest = hash_secret("123456", purpose="dropoff")
    assert verify_secret("123456", digest, purpose="dropoff")
    assert not verify_secret("123457", digest, purpose="dropoff")
    assert not verify_secret("123456", digest, purpose="pickup")


def test_derived_codes_are_stable_four_digits() -> None:
    a = derive_code("d1", "pickup", "nonce")
    assert a == derive_code("d1", "pickup", "nonce")
    assert len(a) == 4 and a.isdigit()
    assert a != derive_code("d1", "dropoff", "nonce") or a != derive_code("d2", "pickup", "nonce")


def test_ewkb_point_parsing() -> None:
    ewkb = b"\x01" + struct.pack("<I", 0x20000001) + struct.pack("<I", 4326) + struct.pack("<dd", 32.58, 0.31)
    assert point_latlng(ewkb) == (0.31, 32.58)
    assert point_latlng(ewkb.hex()) == (0.31, 32.58)


def test_ewkb_polygon_parsing() -> None:
    ring = [(32.5, 0.3), (32.6, 0.3), (32.6, 0.4), (32.5, 0.3)]
    body = (
        struct.pack("<I", 1) + struct.pack("<I", len(ring)) + b"".join(struct.pack("<dd", *p) for p in ring)
    )
    ewkb = b"\x01" + struct.pack("<I", 0x20000003) + struct.pack("<I", 4326) + body
    assert polygon_ring(ewkb)[1] == (0.3, 32.6)


def test_haversine_and_point_in_polygon() -> None:
    # Kampala CBD to Makerere is about 3 km.
    assert 2500 < haversine_m((0.3136, 32.5811), (0.3350, 32.5680)) < 3200
    square = [(0.30, 32.55), (0.30, 32.60), (0.35, 32.60), (0.35, 32.55)]
    assert point_in_polygon((0.32, 32.58), square)
    assert not point_in_polygon((0.40, 32.58), square)


def test_config_validation() -> None:
    assert validate_value("delivery.base_fee", 3000) == 3000
    for bad in [
        ("delivery.base_fee", "3000"),
        ("delivery.base_fee", -1),
        ("nope", 1),
        ("deliver_today.cutoff", "25:00"),
        ("payments.mobile_money_enabled", 1),
    ]:
        with pytest.raises(DomainError):
            validate_value(*bad)
    assert all(spec.default is not None for spec in CONFIG_SPECS.values())


def test_cursor_round_trip_and_garbage() -> None:
    assert decode_cursor(encode_cursor({"o": 20})) == {"o": 20}
    with pytest.raises(DomainError):
        decode_cursor("!!!not-base64")


def test_phone_masking() -> None:
    assert mask_phone("+256700000001") == "+25670****001"
    assert "+256700000001" not in mask_text("Code sent to +256700000001")


async def test_rate_limit() -> None:
    for _ in range(3):
        await hit("t:phone", 3, 900)
    with pytest.raises(DomainError) as exc:
        await hit("t:phone", 3, 900)
    assert exc.value.code == "RATE_LIMITED"
    assert exc.value.headers and "Retry-After" in exc.value.headers
