"""Optional payment links. Card numbers are never accepted or stored."""
from __future__ import annotations

import re

from .errors import PortalError

_CARDISH = re.compile(r"\d(?:[ -]?\d){12,18}")


def reject_card_material(value: str) -> None:
    if value and _CARDISH.search(value):
        raise PortalError(400, "Do not enter card numbers. Share a payment link instead.")


def _https(url: str, detail: str) -> str:
    cleaned = (url or "").strip()
    if not cleaned.startswith("https://") or " " in cleaned:
        raise PortalError(409, detail)
    reject_card_material(cleaned)
    return cleaned


def resolve_link(settings) -> tuple[str, str]:
    """Return (url, note) for the configured payment mode.

    Stripe mode uses a Payment Link the owner created in Stripe. This kit does
    not call Stripe and does not collect card details. Link mode is a plain
    https address plus an optional pay-by-bank note.
    """
    if not settings.payments_enabled or settings.payment_mode == "off":
        raise PortalError(409, "Payments are off")
    if settings.payment_mode == "stripe":
        return _https(settings.stripe_payment_link, "Add an https Stripe Payment Link before sharing one."), ""
    if settings.payment_mode == "link":
        url = (settings.payment_link or "").strip()
        note = (settings.payment_instructions or "").strip()
        if url:
            url = _https(url, "Payment link must start with https://")
        reject_card_material(note)
        if not url and not note:
            raise PortalError(409, "Add a payment link or pay-by-bank note before sharing one.")
        return url, note
    raise PortalError(409, "Payments are off")


def deposit_attachment(settings, deposit_cents: int) -> tuple[int, str, str]:
    """Apply a deposit only when payments are on. Booking still succeeds without a link."""
    cents = int(deposit_cents or 0)
    if cents <= 0 or not settings.payments_enabled or settings.payment_mode == "off":
        return 0, "", ""
    try:
        url, note = resolve_link(settings)
    except PortalError:
        return cents, "", ""
    return cents, url, note
