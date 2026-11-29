"""The one brand source of truth.

Everything that shows the business (invoices, quotes, receipts, credit notes, statements, certificates, emails,
the booking page, the portal, sign-in, the gift page, favicon, app icon and the share card) reads `resolve()`.
Values live in `portal_settings`; the legal fields share their keys with the tax settings so there is one copy.
"""
from __future__ import annotations

import hashlib
import json

from . import colour

LAYOUTS = ("modern", "classic", "bold", "minimal", "editorial", "compact")
TEXT_FIELDS = {
    # API field: (settings key, max length)
    "business_name": ("business_name", 120),
    "tagline": ("tagline", 160),
    "legal_name": ("legal_name", 160),
    "tax_id": ("business_number", 40),
    "address": ("business_address", 300),
    # Contact keys are the ones the setup guide (app/onboarding.py) writes, so both screens edit the same values.
    "email": ("contact_email", 254),
    "phone": ("contact_phone", 40),
    "website": ("contact_website", 200),
    "footer": ("invoice_footer", 400),
    "signature": ("brand_signature", 600),
}
LOGO_SLOTS = ("light", "dark", "icon")


def _logo(stored: dict, slot: str) -> dict:
    try:
        value = json.loads(stored.get(f"brand_logo_{slot}") or "{}")
    except ValueError:
        value = {}
    return value if isinstance(value, dict) and value.get("key") else {}


def logo_url(item: dict) -> str:
    if not item:
        return ""
    ext = "svg" if item.get("mime") == "image/svg+xml" else "png"
    return f"/media/b/{item['key']}.{ext}"


def raster_url(item: dict) -> str:
    """A PNG version for email clients and generated art (an SVG upload carries a browser-made PNG twin)."""
    if not item:
        return ""
    if item.get("mime") == "image/png":
        return f"/media/b/{item['key']}.png"
    if item.get("raster"):
        return f"/media/b/{item['raster']}.png"
    return ""


def legacy_logo_url(stored: dict) -> str:
    """A logo saved by the setup guide before the brand kit existed (a raster data URL served at /brand/logo)."""
    value = stored.get("brand_logo") or ""
    if not value.startswith("data:image/"):
        return ""
    return f"/brand/logo?v={hashlib.sha256(value.encode()).hexdigest()[:10]}"


def accent(stored: dict) -> str:
    """The brand colour. `brand_accent` is shared with the setup guide and the web app manifest."""
    return stored.get("brand_accent") or stored.get("brand_primary") or ""


def resolve(stored: dict, settings) -> dict:
    config_colours = dict(getattr(settings, "colours", None) or {})
    contact = dict(getattr(settings, "contact", None) or {})
    primary_set = bool(accent(stored))
    primary = colour.clean(accent(stored) or config_colours.get("blue"))
    pal = colour.palette(primary, stored.get("brand_secondary") or (config_colours.get("gold") if not primary_set else ""))
    light, dark, icon = (_logo(stored, slot) for slot in LOGO_SLOTS)
    version = stored.get("brand_version") or "1"
    config_logo = getattr(settings, "logo", "") or ""
    legacy = legacy_logo_url(stored) if not light else ""
    logo = logo_url(light) or legacy or config_logo
    colours = {**config_colours, "blue": pal["primary"], "gold": pal["secondary"]} if primary_set else config_colours
    email = stored.get("contact_email") or contact.get("email", "")
    phone = stored.get("contact_phone") or contact.get("phone", "")
    address = stored.get("business_address") or stored.get("contact_address") or contact.get("address", "")
    layout = stored.get("brand_layout") if stored.get("brand_layout") in LAYOUTS else "modern"
    return {
        "business_name": stored.get("business_name") or getattr(settings, "business_name", ""),
        "tagline": stored.get("tagline") or getattr(settings, "tagline", ""),
        "logo": logo,
        "logo_dark": logo_url(dark) or logo,
        "logo_raster": raster_url(light) or (legacy if stored.get("brand_logo", "").startswith(("data:image/png", "data:image/jpeg")) else ""),
        "icon_upload": raster_url(icon),
        "has_logo": bool(light or legacy),
        "colours": colours,
        "contact": {**contact, "email": email, "phone": phone, "address": address, "website": stored.get("contact_website") or contact.get("website", "")},
        "kit": primary_set or bool(light or legacy),
        "accent": pal["primary"] if primary_set else "",
        "palette": pal,
        "legal_name": stored.get("legal_name", ""),
        "tax_id": stored.get("business_number", ""),
        "address": address,
        "footer": stored.get("invoice_footer", ""),
        "signature": stored.get("brand_signature", ""),
        "layout": layout,
        "version": version,
        "icon": f"/brand/icon-192.png?v={version}",
        "favicon": f"/brand/icon-64.png?v={version}",
        "og_image": f"/brand/og.png?v={version}",
    }


def public(brand: dict) -> dict:
    """What the browser needs to paint the portal, booking page and sign-in in the business's brand."""
    keys = ("business_name", "tagline", "logo", "logo_dark", "colours", "contact", "palette", "layout", "version", "icon", "favicon", "kit")
    return {key: brand[key] for key in keys}


def email_footer_lines(brand: dict, tax_label: str = "") -> list[str]:
    lines = []
    legal = brand.get("legal_name") or brand.get("business_name") or ""
    tax_id = brand.get("tax_id") or ""
    head = legal + (f" · {tax_label} {tax_id}".rstrip() if tax_id else "")
    if head.strip():
        lines.append(head.strip(" ·"))
    contact = brand.get("contact") or {}
    bits = [brand.get("address") or "", contact.get("phone") or "", contact.get("email") or "", contact.get("website") or ""]
    joined = " · ".join(bit for bit in bits if bit)
    if joined:
        lines.append(joined)
    if brand.get("footer"):
        lines.append(brand["footer"])
    return lines
