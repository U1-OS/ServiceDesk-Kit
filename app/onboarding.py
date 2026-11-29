"""First-run setup guide for a new owner: business details, logo and colour, services, opening hours, payments,
booking rules and going live. Everything is stored in portal_settings, so no config file editing is needed."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re

from fastapi import Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import booking as booking_service
from .db import audit
from .i18n import t
from .payments import reject_card_material
from .security import now_iso

LOGO_LIMIT = 400_000
LOGO_TYPES = {  # Raster only: an uploaded SVG can carry script.
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/jpeg": b"\xff\xd8\xff",
    "image/webp": b"RIFF",
}
STEPS = ("business", "brand", "services", "hours", "payments", "booking", "live")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class BusinessIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    business_name: str = Field(min_length=2, max_length=80)
    tagline: str = Field(default="", max_length=140)
    contact_email: str = Field(default="", max_length=254)
    contact_phone: str = Field(default="", max_length=40)
    contact_address: str = Field(default="", max_length=200)
    website: str = Field(default="", max_length=200)

    @field_validator("contact_email")
    @classmethod
    def email_shape(cls, value: str) -> str:
        if value and (value.count("@") != 1 or value.startswith("@") or value.endswith("@")):
            raise ValueError("Enter a valid email address")
        return value.lower()

    @field_validator("website")
    @classmethod
    def https_only(cls, value: str) -> str:
        if value and not value.startswith(("https://", "http://")):
            value = "https://" + value
        return value


class BrandIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    logo: str | None = Field(default=None, max_length=LOGO_LIMIT * 2)
    accent: str = Field(default="", max_length=7)

    @field_validator("accent")
    @classmethod
    def hex_colour(cls, value: str) -> str:
        if value and not HEX.match(value):
            raise ValueError("Pick a colour like #6d4aff")
        return value.lower()


class HoursIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    hours: dict[str, list[list[str]]]

    @field_validator("hours")
    @classmethod
    def sane(cls, value: dict) -> dict:
        clean = {}
        for day, spans in value.items():
            if day not in {str(n) for n in range(7)}:
                raise ValueError("Days are 0 (Monday) to 6 (Sunday)")
            rows = []
            for span in spans[:3]:
                if len(span) != 2 or not all(TIME.match(part or "") for part in span) or span[0] >= span[1]:
                    raise ValueError("Use opening and closing times like 09:00 and 17:00")
                rows.append([span[0], span[1]])
            clean[day] = rows
        return clean


class PaymentsIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    bank_details: str = Field(default="", max_length=500)
    payment_terms_days: int = Field(default=7, ge=0, le=365)


def _decode_logo(value: str) -> tuple[str, bytes]:
    match = re.match(r"^data:(image/[a-z+]+);base64,(.+)$", value or "", re.S)
    if not match:
        raise HTTPException(400, t("onboard.logoType"))
    mime = match.group(1)
    if mime not in LOGO_TYPES:
        raise HTTPException(400, t("onboard.logoType"))
    try:
        raw = base64.b64decode(match.group(2), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(400, t("onboard.logoType")) from exc
    if len(raw) > LOGO_LIMIT:
        raise HTTPException(400, t("onboard.logoBig"))
    if not raw.startswith(LOGO_TYPES[mime]) or (mime == "image/webp" and raw[8:12] != b"WEBP"):
        raise HTTPException(400, t("onboard.logoType"))
    return mime, raw


def register(app, *, settings, database, management, stored_settings, save_setting, payments_status, store_logo=None, brand_changed=None) -> dict:
    """`store_logo(conn, raw_or_None, actor_id)` (from app.brandkit) keeps one logo for every branded surface, and
    `brand_changed(conn)` refreshes the generated icons and share card after a colour change."""
    def logo_url(stored: dict) -> str:
        from .brandkit import core as brand_core
        kit_logo = brand_core.logo_url(brand_core._logo(stored, "light"))
        if kit_logo:
            return kit_logo
        if stored.get("brand_logo"):
            return f"/brand/logo?v={hashlib.sha256(stored['brand_logo'].encode()).hexdigest()[:10]}"
        return ""

    def brand_overrides(stored: dict) -> dict:
        """What the setup guide saved, layered over config.json, for the public config, emails and documents."""
        out: dict = {}
        logo = logo_url(stored)
        if logo:
            out["logo"] = logo
        if stored.get("brand_accent"):
            out["accent"] = stored["brand_accent"]
        contact = {key: stored.get(f"contact_{key}", "") for key in ("email", "phone", "address", "website")}
        if any(contact.values()):
            out["contact"] = {key: value for key, value in contact.items() if value}
        if stored.get("opening_hours"):
            try:
                out["hours"] = json.loads(stored["opening_hours"])
            except ValueError:
                pass
        return out

    def status(conn) -> dict:
        stored = stored_settings(conn)
        classes = conn.execute("SELECT COUNT(*) AS n FROM classes WHERE active=1").fetchone()["n"]
        done = {
            "business": bool(stored.get("contact_email") or stored.get("contact_phone")),
            "brand": bool(logo_url(stored) or stored.get("brand_accent")),
            "services": classes > 0,
            "hours": bool(stored.get("opening_hours")),
            "payments": bool(stored.get("bank_details")) or payments_status()["card"],
            "booking": bool(stored.get("booking_cancel_window_hours")),
            "live": bool(stored.get("onboarding_done")),
        }
        policy = booking_service.read_policy(conn)
        return {
            "steps": [{"id": step, "done": done[step]} for step in STEPS],
            "done": sum(done.values()),
            "total": len(STEPS),
            "finished": bool(stored.get("onboarding_done")),
            "business": {
                "business_name": stored.get("business_name") or settings.business_name,
                "tagline": stored.get("tagline") or settings.tagline,
                # Prefilled with the owner's sign-in email until the business saves its own.
                "contact_email": stored.get("contact_email") or (conn.execute(
                    "SELECT email FROM users WHERE role='owner' AND active=1 ORDER BY id LIMIT 1").fetchone() or {}).get("email", ""),
                "contact_phone": stored.get("contact_phone", ""),
                "contact_address": stored.get("contact_address", ""),
                "website": stored.get("contact_website", ""),
            },
            "brand": {"logo": logo_url(stored), "accent": stored.get("brand_accent", "")},
            "hours": json.loads(stored["opening_hours"]) if stored.get("opening_hours") else {},
            "payments": {**payments_status(), "bank_details": stored.get("bank_details", ""),
                         "payment_terms_days": int(stored.get("payment_terms_days") or 7)},
            "policy": policy,
            "booking_url": (settings.public_url or "").rstrip("/") + "/#public-booking" if settings.public_url else "/#public-booking",
        }

    @app.get("/api/onboarding")
    def get_status(user: dict = Depends(management)):
        with database.session() as conn:
            return status(conn)

    @app.put("/api/onboarding/business")
    def put_business(payload: BusinessIn, user: dict = Depends(management)):
        for value in (payload.tagline, payload.contact_address):
            reject_card_material(value)
        with database.session() as conn:
            save_setting(conn, "business_name", payload.business_name)
            save_setting(conn, "tagline", payload.tagline)
            for key in ("email", "phone", "address"):
                save_setting(conn, f"contact_{key}", getattr(payload, f"contact_{key}"))
            save_setting(conn, "contact_website", payload.website)
            if payload.contact_address and not stored_settings(conn).get("business_address"):
                save_setting(conn, "business_address", payload.contact_address)
            audit(conn, user["id"], "onboarding_business", "portal", None)
            return status(conn)

    @app.put("/api/onboarding/brand")
    def put_brand(payload: BrandIn, user: dict = Depends(management)):
        with database.session() as conn:
            if payload.logo is not None:
                raw = _decode_logo(payload.logo)[1] if payload.logo else None
                if store_logo is not None:
                    store_logo(conn, raw, user["id"])
                elif raw is None:
                    save_setting(conn, "brand_logo", "")
                else:
                    mime, raw = _decode_logo(payload.logo)
                    save_setting(conn, "brand_logo", f"data:{mime};base64,{base64.b64encode(raw).decode()}")
            save_setting(conn, "brand_accent", payload.accent)
            if payload.accent:
                save_setting(conn, "invoice_accent", payload.accent)
            if brand_changed is not None:
                brand_changed(conn)
            audit(conn, user["id"], "onboarding_brand", "portal", None)
            return status(conn)

    @app.put("/api/onboarding/hours")
    def put_hours(payload: HoursIn, user: dict = Depends(management)):
        with database.session() as conn:
            save_setting(conn, "opening_hours", json.dumps(payload.hours, sort_keys=True))
            audit(conn, user["id"], "onboarding_hours", "portal", None)
            return status(conn)

    @app.put("/api/onboarding/payments")
    def put_payments(payload: PaymentsIn, user: dict = Depends(management)):
        with database.session() as conn:
            save_setting(conn, "bank_details", payload.bank_details)
            save_setting(conn, "payment_terms_days", str(payload.payment_terms_days))
            audit(conn, user["id"], "onboarding_payments", "portal", None)
            return status(conn)

    @app.post("/api/onboarding/finish")
    def finish(user: dict = Depends(management)):
        with database.session() as conn:
            save_setting(conn, "onboarding_done", now_iso())
            audit(conn, user["id"], "onboarding_finished", "portal", None)
            return status(conn)

    @app.get("/api/onboarding/qr")
    def booking_qr(request: Request, user: dict = Depends(management)):
        from . import qr
        url = (settings.public_url or str(request.base_url)).rstrip("/") + "/#public-booking"
        return Response(qr.svg(url, size=220, label=t("onboard.scanToBook")), media_type="image/svg+xml",
                        headers={"Cache-Control": "no-store"})

    @app.get("/brand/logo")
    def brand_logo(request: Request):
        with database.session() as conn:
            value = stored_settings(conn).get("brand_logo", "")
        if not value:
            raise HTTPException(404, t("error.notFound"))
        mime, _, data = value.partition(";base64,")
        raw = base64.b64decode(data)
        etag = '"' + hashlib.sha256(raw).hexdigest()[:16] + '"'
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers={"ETag": etag})
        return Response(raw, media_type=mime.removeprefix("data:"),
                        headers={"Cache-Control": "public, max-age=31536000, immutable", "ETag": etag, "X-Content-Type-Options": "nosniff"})

    return {"brand_overrides": brand_overrides, "status": status}
