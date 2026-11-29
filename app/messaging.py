"""Text-message adapters for reminders: Twilio (SMS or WhatsApp) or any webhook.

Nothing is sent unless the owner configures a provider. Each adapter is a
callable ``(phone, body) -> None`` that raises on failure, which is the shape
``app.state.sms_transport`` already uses, so a buyer can still plug in their own.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

Opener = Callable[[urllib.request.Request], bytes]


def _default_open(request: urllib.request.Request) -> bytes:
    with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - fixed https endpoints or owner-set URL
        return response.read()


def normalise_phone(phone: str, country: str = "") -> str:
    """Best-effort E.164: keep a leading +, drop spaces and dashes, turn an AU 04xx number into +614xx."""
    raw = (phone or "").strip()
    digits = re.sub(r"[^\d+]", "", raw)
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if not digits.startswith("+") and country.upper() == "AU" and digits.startswith("0") and len(digits) == 10:
        digits = "+61" + digits[1:]
    if not digits.startswith("+") and country.upper() == "NZ" and digits.startswith("0"):
        digits = "+64" + digits[1:]
    if not digits.startswith("+") and country.upper() == "GB" and digits.startswith("0"):
        digits = "+44" + digits[1:]
    return digits


class TwilioTransport:
    def __init__(self, account_sid: str, auth_token: str, sender: str, *, whatsapp: bool = False, country: str = "",
                 opener: Opener | None = None):
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.sender = sender
        self.whatsapp = whatsapp
        self.country = country
        self.opener = opener or _default_open

    def __call__(self, phone: str, body: str) -> None:
        to = normalise_phone(phone, self.country)
        if not to.startswith("+"):
            raise ValueError("Phone number needs a country code, for example +61 400 000 000")
        sender = self.sender
        if self.whatsapp:
            to = "whatsapp:" + to
            if not sender.startswith("whatsapp:"):
                sender = "whatsapp:" + sender
        data = urllib.parse.urlencode({"From": sender, "To": to, "Body": body[:1500]}).encode()
        url = f"https://api.twilio.com/2010-04-01/Accounts/{urllib.parse.quote(self.account_sid)}/Messages.json"
        request = urllib.request.Request(url, data=data, method="POST")
        token = base64.b64encode(f"{self.account_sid}:{self.auth_token}".encode()).decode()
        request.add_header("Authorization", f"Basic {token}")
        request.add_header("Content-Type", "application/x-www-form-urlencoded")
        try:
            self.opener(request)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"Twilio refused the message (HTTP {exc.code})") from exc


class WebhookTransport:
    """POST JSON to any URL (n8n, Make, Zapier, ClickSend, MessageBird, a WhatsApp gateway...).

    The body is signed with HMAC-SHA256 in ``X-Kit-Signature: sha256=<hex>`` when a secret is set.
    """

    def __init__(self, url: str, secret: str = "", *, channel: str = "sms", country: str = "", opener: Opener | None = None):
        if not url.startswith("https://") and not url.startswith("http://localhost") and not url.startswith("http://127.0.0.1"):
            raise ValueError("KIT_SMS_WEBHOOK_URL must use https")
        self.url = url
        self.secret = secret
        self.channel = channel
        self.country = country
        self.opener = opener or _default_open

    def __call__(self, phone: str, body: str) -> None:
        payload = json.dumps({"to": normalise_phone(phone, self.country), "body": body[:1500], "channel": self.channel}).encode()
        request = urllib.request.Request(self.url, data=payload, method="POST")
        request.add_header("Content-Type", "application/json")
        if self.secret:
            digest = hmac.new(self.secret.encode(), payload, hashlib.sha256).hexdigest()
            request.add_header("X-Kit-Signature", f"sha256={digest}")
        try:
            self.opener(request)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"Message webhook returned HTTP {exc.code}") from exc


def build_transport(settings, country: str = "", opener: Opener | None = None):
    provider = settings.sms_provider
    whatsapp = settings.sms_channel == "whatsapp"
    if provider == "twilio":
        if not (settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_from):
            return None
        return TwilioTransport(settings.twilio_account_sid, settings.twilio_auth_token, settings.twilio_from,
                               whatsapp=whatsapp, country=country, opener=opener)
    if provider == "webhook" and settings.sms_webhook_url:
        return WebhookTransport(settings.sms_webhook_url, settings.sms_webhook_secret,
                                channel="whatsapp" if whatsapp else "sms", country=country, opener=opener)
    return None


def status(conn, settings, sms_transport) -> dict:
    counts = {row["status"]: row["n"] for row in conn.execute(
        "SELECT status, COUNT(*) AS n FROM outbound_messages GROUP BY status").fetchall()}
    last_failed = conn.execute(
        "SELECT channel, to_address, detail, created_at FROM outbound_messages WHERE status='failed' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    last_sent = conn.execute("SELECT sent_at FROM outbound_messages WHERE status='sent' ORDER BY id DESC LIMIT 1").fetchone()
    if last_failed:
        last_failed = {**last_failed, "to_address": _mask(last_failed["to_address"])}
    return {
        "email": {"configured": bool(settings.smtp_host and settings.smtp_from), "from": settings.smtp_from,
                  "host": settings.smtp_host},
        "sms": {"configured": sms_transport is not None, "provider": settings.sms_provider if sms_transport is not None else "off",
                "channel": settings.sms_channel},
        "auto_send_seconds": settings.outbound_interval_seconds,
        "queued": counts.get("queued", 0), "sent": counts.get("sent", 0), "failed": counts.get("failed", 0),
        "skipped": counts.get("skipped", 0), "last_failed": last_failed,
        "last_sent_at": last_sent["sent_at"] if last_sent else None,
    }


def _mask(address: str) -> str:
    if "@" in address:
        name, _, domain = address.partition("@")
        return (name[:1] + "***@" + domain) if name else address
    return ("***" + address[-3:]) if len(address) > 3 else address
