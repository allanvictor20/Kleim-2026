"""Push adapter: fake for development/tests, Firebase Cloud Messaging HTTP v1 in production."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
import jwt

from app.core.config import settings

log = logging.getLogger("kleim.push")


class PushProvider(Protocol):
    async def send(self, token: str, title: str, body: str, data: dict[str, str] | None = None) -> bool: ...


@dataclass
class FakePush:
    sent: list[dict[str, Any]] = field(default_factory=list)

    async def send(self, token: str, title: str, body: str, data: dict[str, str] | None = None) -> bool:
        self.sent.append({"token": token, "title": title, "body": body, "data": data or {}})
        log.info("Push: %s", title)
        return True


class FcmPush:
    """Signs a service-account assertion with PyJWT to get an OAuth token, then calls messages:send."""

    def __init__(self, credentials_json: str) -> None:
        self.creds = json.loads(credentials_json)
        self._token: str | None = None
        self._expires = 0.0

    async def _access_token(self) -> str:
        if self._token and time.time() < self._expires - 60:
            return self._token
        issued = int(time.time())
        assertion = jwt.encode(
            {
                "iss": self.creds["client_email"],
                "scope": "https://www.googleapis.com/auth/firebase.messaging",
                "aud": "https://oauth2.googleapis.com/token",
                "iat": issued,
                "exp": issued + 3600,
            },
            self.creds["private_key"],
            algorithm="RS256",
        )
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion},
            )
        resp.raise_for_status()
        payload = resp.json()
        self._token = str(payload["access_token"])
        self._expires = time.time() + int(payload.get("expires_in", 3600))
        return self._token

    async def send(self, token: str, title: str, body: str, data: dict[str, str] | None = None) -> bool:
        url = f"https://fcm.googleapis.com/v1/projects/{self.creds['project_id']}/messages:send"
        message = {
            "message": {"token": token, "notification": {"title": title, "body": body}, "data": data or {}}
        }
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                url, json=message, headers={"Authorization": f"Bearer {await self._access_token()}"}
            )
        return resp.status_code < 300


_provider: PushProvider | None = None


def get_push() -> PushProvider:
    global _provider
    if _provider is None:
        _provider = FcmPush(settings.fcm_credentials_json) if settings.fcm_credentials_json else FakePush()
    return _provider


def set_push(provider: PushProvider | None) -> None:
    global _provider
    _provider = provider
