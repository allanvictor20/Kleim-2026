"""SMS adapter: console fake for development/tests, Africa's Talking for staging/production."""

from __future__ import annotations

import asyncio
import logging
import smtplib
import uuid
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Protocol

import httpx

from app.core.config import settings
from app.core.logging import mask_phone

log = logging.getLogger("kleim.sms")


class SmsError(Exception):
    pass


class SmsProvider(Protocol):
    async def send(self, to: str, message: str) -> str: ...


@dataclass
class ConsoleSms:
    """Logs messages (OTP codes appear in API logs) and copies them to Mailpit when reachable."""

    outbox: list[tuple[str, str]] = field(default_factory=list)
    mailpit: bool = True

    async def send(self, to: str, message: str) -> str:
        self.outbox.append((to, message))
        log.info("SMS to %s: %s", mask_phone(to), message)
        if self.mailpit:
            await asyncio.to_thread(self._to_mailpit, to, message)
        return f"console-{uuid.uuid4().hex[:12]}"

    def _to_mailpit(self, to: str, message: str) -> None:
        try:
            mail = EmailMessage()
            mail["From"] = "sms@kleim.local"
            mail["To"] = f"{to.lstrip('+')}@sms.kleim.local"
            mail["Subject"] = message[:60]
            mail.set_content(message)
            with smtplib.SMTP(settings.mail_smtp_host, settings.mail_smtp_port, timeout=2) as smtp:
                smtp.send_message(mail)
        except OSError:
            pass  # the catcher is optional

    def last_to(self, phone: str) -> str | None:
        for to, msg in reversed(self.outbox):
            if to == phone:
                return msg
        return None


class AfricasTalkingSms:
    def __init__(self, username: str, api_key: str, sender_id: str = "") -> None:
        self.username = username
        self.api_key = api_key
        self.sender_id = sender_id
        host = "api.sandbox.africastalking.com" if username == "sandbox" else "api.africastalking.com"
        self.url = f"https://{host}/version1/messaging"

    async def send(self, to: str, message: str) -> str:
        data = {"username": self.username, "to": to, "message": message}
        if self.sender_id:
            data["from"] = self.sender_id
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                self.url, data=data, headers={"apiKey": self.api_key, "Accept": "application/json"}
            )
        if resp.status_code >= 300:
            raise SmsError(f"Africa's Talking returned {resp.status_code}")
        recipients = resp.json().get("SMSMessageData", {}).get("Recipients", [])
        if not recipients or recipients[0].get("status") not in ("Success", "Sent"):
            raise SmsError("Message not accepted")
        return str(recipients[0].get("messageId", ""))


_provider: SmsProvider | None = None


def get_sms() -> SmsProvider:
    global _provider
    if _provider is None:
        if settings.sms_provider == "africastalking":
            _provider = AfricasTalkingSms(
                settings.africastalking_username,
                settings.africastalking_api_key,
                settings.africastalking_sender_id,
            )
        else:
            _provider = ConsoleSms()
    return _provider


def set_sms(provider: SmsProvider | None) -> None:
    global _provider
    _provider = provider
