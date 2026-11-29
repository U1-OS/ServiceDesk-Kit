"""Optional online card payments through the buyer's own Stripe account (Stripe Checkout plus a signed webhook).

Off unless KIT_STRIPE_SECRET_KEY and KIT_STRIPE_WEBHOOK_SECRET are both set.
Card details go straight to Stripe's hosted page; this app never sees them.
A payment is recorded only when Stripe's signed webhook says the session is
paid, and each session is recorded once even if Stripe retries.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import time

import httpx

from ..errors import PortalError
from ..i18n import t
from ..security import now_iso

API = "https://api.stripe.com/v1"
TOLERANCE_SECONDS = 300


class StripeConfig:
    def __init__(self):
        self.secret_key = os.environ.get("KIT_STRIPE_SECRET_KEY", "").strip()
        self.webhook_secret = os.environ.get("KIT_STRIPE_WEBHOOK_SECRET", "").strip()
        self.vouchers_online = os.environ.get("KIT_STRIPE_SELL_VOUCHERS", "true").strip().lower() in {"1", "true", "yes", "on"}

    @property
    def enabled(self) -> bool:
        return bool(self.secret_key and self.webhook_secret)

    @property
    def test_mode(self) -> bool:
        return self.secret_key.startswith(("sk_test_", "rk_test_"))


def _flatten(data: dict, prefix: str = "") -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for key, value in data.items():
        name = f"{prefix}[{key}]" if prefix else str(key)
        if isinstance(value, dict):
            out.extend(_flatten(value, name))
        elif isinstance(value, list):
            for index, item in enumerate(value):
                if isinstance(item, dict):
                    out.extend(_flatten(item, f"{name}[{index}]"))
                else:
                    out.append((f"{name}[{index}]", str(item)))
        elif value is not None:
            out.append((name, str(value)))
    return out


def default_post(config: StripeConfig, path: str, data: dict) -> dict:
    response = httpx.post(f"{API}{path}", data=_flatten(data), auth=(config.secret_key, ""), timeout=20)
    body = response.json() if response.content else {}
    if response.status_code >= 400:
        message = (body.get("error") or {}).get("message") or f"Stripe {response.status_code}"
        raise PortalError(502, t("demand.pay.stripeError", detail=message[:200]))
    return body


def create_session(conn, config: StripeConfig, post, *, purpose: str, invoice_id: int | None, amount_cents: int, currency: str,
                   name: str, email: str, success_url: str, cancel_url: str, details: dict | None = None,
                   booking_id: int | None = None) -> dict:
    if not config.enabled:
        raise PortalError(409, t("demand.pay.off"))
    if amount_cents < 50:
        raise PortalError(409, t("demand.pay.tooSmall"))
    metadata = {"purpose": purpose, "invoice_id": str(invoice_id or ""), "booking_id": str(booking_id or "")}
    payload = {
        "mode": "payment",
        "success_url": success_url,
        "cancel_url": cancel_url,
        "client_reference_id": str(invoice_id or booking_id or ""),
        "line_items": [{"quantity": 1, "price_data": {"currency": currency.lower(), "unit_amount": amount_cents,
                                                      "product_data": {"name": name[:120]}}}],
        "metadata": metadata,
        "payment_intent_data": {"metadata": metadata, "description": name[:120]},
    }
    if email:
        payload["customer_email"] = email
    session = post(config, "/checkout/sessions", payload)
    if not session.get("id") or not session.get("url"):
        raise PortalError(502, t("demand.pay.stripeError", detail="no session"))
    conn.execute(
        """INSERT INTO stripe_checkouts(session_id,purpose,invoice_id,booking_id,amount_cents,currency,status,details,created_at)
           VALUES(?,?,?,?,?,?,'open',?,?)""",
        (session["id"], purpose, invoice_id, booking_id, amount_cents, currency.upper(), json.dumps(details or {}), now_iso()),
    )
    return {"id": session["id"], "url": session["url"]}


def verify(payload: bytes, header: str, secret: str, now: float | None = None) -> dict:
    """Check Stripe's signature header (t=...,v1=...) the way Stripe documents it."""
    if not header or not secret:
        raise PortalError(400, t("demand.pay.badSignature"))
    parts: dict[str, list[str]] = {}
    for item in header.split(","):
        key, _, value = item.strip().partition("=")
        parts.setdefault(key, []).append(value)
    try:
        stamp = int((parts.get("t") or ["0"])[0])
    except ValueError as exc:
        raise PortalError(400, t("demand.pay.badSignature")) from exc
    expected = hmac.new(secret.encode(), f"{stamp}.".encode() + payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, given) for given in parts.get("v1", [])):
        raise PortalError(400, t("demand.pay.badSignature"))
    if abs((now or time.time()) - stamp) > TOLERANCE_SECONDS:
        raise PortalError(400, t("demand.pay.badSignature"))
    try:
        return json.loads(payload.decode("utf-8"))
    except ValueError as exc:
        raise PortalError(400, t("demand.pay.badSignature")) from exc


def pending_for(conn, session_id: str) -> dict | None:
    return conn.execute("SELECT * FROM stripe_checkouts WHERE session_id=?", (session_id,)).fetchone()


def mark_paid(conn, session_id: str, result_id: int | None) -> None:
    conn.execute("UPDATE stripe_checkouts SET status='paid', completed_at=?, result_id=? WHERE session_id=?",
                 (now_iso(), result_id, session_id))


def mark_expired(conn, session_id: str) -> None:
    conn.execute("UPDATE stripe_checkouts SET status='expired', completed_at=? WHERE session_id=? AND status='open'",
                 (now_iso(), session_id))


def pay_token(secret: str, invoice_id: int) -> str:
    return hmac.new(secret.encode(), f"pay-invoice:{invoice_id}".encode(), hashlib.sha256).hexdigest()[:32]


def deposit_token(secret: str, booking_id: int) -> str:
    return hmac.new(secret.encode(), f"pay-deposit:{booking_id}".encode(), hashlib.sha256).hexdigest()[:32]
