"""Geography helpers: points in WGS84 (lng, lat), Uganda bounds, distance (SDD §14)."""

from __future__ import annotations

import math
import struct
from typing import Any

from pydantic import BaseModel, Field

# Uganda bounding box (openapi GeoPoint).
LAT_MIN, LAT_MAX = -1.5, 4.3
LNG_MIN, LNG_MAX = 29.5, 35.1

KAMPALA_CENTRE = (0.3136, 32.5811)  # lat, lng — fallback origin when no address is chosen


class GeoPoint(BaseModel):
    lat: float = Field(ge=LAT_MIN, le=LAT_MAX, description="Uganda bounds")
    lng: float = Field(ge=LNG_MIN, le=LNG_MAX)


def point_wkt(lat: float, lng: float) -> str:
    return f"SRID=4326;POINT({lng:.7f} {lat:.7f})"


def polygon_wkt(ring: list[tuple[float, float]]) -> str:
    """``ring`` is a list of (lat, lng); closes the ring if needed."""
    pts = list(ring)
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    coords = ", ".join(f"{lng:.7f} {lat:.7f}" for lat, lng in pts)
    return f"SRID=4326;POLYGON(({coords}))"


def _ewkb_bytes(value: Any) -> bytes | None:
    if value is None:
        return None
    data = getattr(value, "data", value)
    if isinstance(data, memoryview):
        data = data.tobytes()
    if isinstance(data, str):
        data = bytes.fromhex(data)
    return data if isinstance(data, bytes) else None


def point_latlng(value: Any) -> tuple[float, float] | None:
    """Parse an (E)WKB point from a geography column into (lat, lng) without shapely."""
    data = _ewkb_bytes(value)
    if not data:
        return None
    endian = "<" if data[0] == 1 else ">"
    (gtype,) = struct.unpack(endian + "I", data[1:5])
    offset = 5
    if gtype & 0x20000000:  # SRID flag
        offset += 4
    x, y = struct.unpack(endian + "dd", data[offset : offset + 16])
    return (y, x)


def polygon_ring(value: Any) -> list[tuple[float, float]]:
    """Parse the outer ring of an (E)WKB polygon into [(lat, lng), ...]."""
    data = _ewkb_bytes(value)
    if not data:
        return []
    endian = "<" if data[0] == 1 else ">"
    (gtype,) = struct.unpack(endian + "I", data[1:5])
    offset = 5 + (4 if gtype & 0x20000000 else 0)
    (rings,) = struct.unpack(endian + "I", data[offset : offset + 4])
    offset += 4
    if rings == 0:
        return []
    (npts,) = struct.unpack(endian + "I", data[offset : offset + 4])
    offset += 4
    out = []
    for _ in range(npts):
        x, y = struct.unpack(endian + "dd", data[offset : offset + 16])
        offset += 16
        out.append((y, x))
    return out


def haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance in metres between two (lat, lng) points."""
    lat1, lng1 = map(math.radians, a)
    lat2, lng2 = map(math.radians, b)
    dlat, dlng = lat2 - lat1, lng2 - lng1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(h))


def point_in_polygon(point: tuple[float, float], ring: list[tuple[float, float]]) -> bool:
    """Ray casting on (lat, lng); good enough for city-scale zones when PostGIS is not at hand."""
    lat, lng = point
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        yi, xi = ring[i]
        yj, xj = ring[j]
        if (yi > lat) != (yj > lat) and lng < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside
