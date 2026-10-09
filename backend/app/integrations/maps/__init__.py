"""Maps adapter: road distance between two points (ADR-011).

Returns ``None`` when no routing service answers; pricing then uses straight-line × road factor.
Results are cached in Redis to control API cost (SDD §14).
"""

from __future__ import annotations

import contextlib
import logging
from typing import Protocol

import httpx

from app.core.config import settings
from app.core.redis import get_redis

log = logging.getLogger("kleim.maps")

LatLng = tuple[float, float]


class MapsProvider(Protocol):
    async def road_distance_m(self, origin: LatLng, dest: LatLng) -> int | None: ...


def _cache_key(origin: LatLng, dest: LatLng) -> str:
    return f"maps:dist:{origin[0]:.4f},{origin[1]:.4f}:{dest[0]:.4f},{dest[1]:.4f}"


class _Cached:
    async def road_distance_m(self, origin: LatLng, dest: LatLng) -> int | None:
        key = _cache_key(origin, dest)
        try:
            cached = await get_redis().get(key)
            if cached is not None:
                return int(cached) if cached != "none" else None
        except Exception:
            cached = None
        try:
            value = await self._fetch(origin, dest)
        except (httpx.HTTPError, KeyError, ValueError, IndexError):
            log.warning("Routing lookup failed; using straight-line fallback")
            value = None
        with contextlib.suppress(Exception):
            await get_redis().set(key, str(value) if value is not None else "none", ex=7 * 24 * 3600)
        return value

    async def _fetch(self, origin: LatLng, dest: LatLng) -> int | None:
        raise NotImplementedError


class OsmMaps(_Cached):
    """OSRM routing when OSRM_URL is set; otherwise no road distance (fallback used)."""

    def __init__(self, osrm_url: str = "") -> None:
        self.osrm_url = osrm_url.rstrip("/")

    async def _fetch(self, origin: LatLng, dest: LatLng) -> int | None:
        if not self.osrm_url:
            return None
        url = f"{self.osrm_url}/route/v1/driving/{origin[1]},{origin[0]};{dest[1]},{dest[0]}?overview=false"
        async with httpx.AsyncClient(timeout=3) as client:
            data = (await client.get(url)).json()
        return int(data["routes"][0]["distance"])


class GoogleMaps(_Cached):
    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    async def _fetch(self, origin: LatLng, dest: LatLng) -> int | None:
        params = {
            "origins": f"{origin[0]},{origin[1]}",
            "destinations": f"{dest[0]},{dest[1]}",
            "mode": "driving",
            "key": self.api_key,
        }
        async with httpx.AsyncClient(timeout=3) as client:
            data = (
                await client.get("https://maps.googleapis.com/maps/api/distancematrix/json", params=params)
            ).json()
        element = data["rows"][0]["elements"][0]
        return int(element["distance"]["value"]) if element.get("status") == "OK" else None


class FakeMaps:
    """Tests: a fixed road distance, or None to exercise the fallback."""

    def __init__(self, distance_m: int | None = None) -> None:
        self.distance_m = distance_m

    async def road_distance_m(self, origin: LatLng, dest: LatLng) -> int | None:
        return self.distance_m


_provider: MapsProvider | None = None


def get_maps() -> MapsProvider:
    global _provider
    if _provider is None:
        if settings.maps_provider == "google" and settings.google_maps_api_key:
            _provider = GoogleMaps(settings.google_maps_api_key)
        else:
            _provider = OsmMaps(settings.osrm_url)
    return _provider


def set_maps(provider: MapsProvider | None) -> None:
    global _provider
    _provider = provider
