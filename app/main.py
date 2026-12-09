"""Back-office HTTP API for a service business."""
from __future__ import annotations

import asyncio
import contextvars
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from types import SimpleNamespace

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.background import BackgroundTask
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import auth_routes
from . import books
from . import brandkit
from .brandkit import core as brand_core
from . import booking as booking_service
from . import credits as credit_service
from . import intake as intake_service
from . import mailer as mailer_service
from . import calendar_feed
from . import demand
from . import guest_routes
from . import onboarding
from . import hardening
from . import backup as backup_service
from . import documents
from . import pages
from . import exporter
from . import invoicing
from . import messaging
from . import refunds as refund_service
from . import tax as tax_service
from . import twofactor
from .i18n import LOCALES, LOCALE_NAMES, canonical, get_locale, resolve_locale, reset_locale, set_locale, t
from .config import load_settings
from .crypto import decrypt_text, encrypt_text, fernet_for
from .db import Conflict, Database, audit
from .errors import PortalError
from .payments import reject_card_material, resolve_link
from .books import idempotency as idempotency_service, staffing
from .security import clean_request_id, new_token, now_iso, password_verify, session_digest, tokens_match, totp_ok
from .presets import PRESETS

COMMON_ZONES = (
    "UTC", "Australia/Sydney", "Australia/Melbourne", "Australia/Brisbane", "Pacific/Auckland",
    "Europe/London", "Europe/Dublin", "Europe/Paris", "Europe/Berlin", "Europe/Madrid",
    "America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles",
    "America/Sao_Paulo", "America/Mexico_City", "America/Toronto",
    "Asia/Shanghai", "Asia/Singapore", "Asia/Tokyo", "Asia/Kolkata",
)
from .seed import demo_directory, seed_if_empty, seed_money
from .xero import XeroError, XeroIntegration, XeroNotConfigured

ROOT = Path(__file__).resolve().parent.parent
MANAGEMENT = {"owner", "manager"}
MFA_OPEN = auth_routes.MFA_OPEN
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_REQUEST_ID: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


def _clock(value: str) -> str:
    hour, minute = (int(part) for part in value.split(":", 1))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("Use a real 24-hour time")
    return f"{hour:02d}:{minute:02d}"


def _day(value: str) -> str:
    datetime.strptime(value, "%Y-%m-%d")
    return value


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=6)

    @field_validator("email")
    @classmethod
    def email_shape(cls, value: str) -> str:
        lowered = value.lower()
        if lowered.count("@") != 1 or lowered.startswith("@") or lowered.endswith("@") or " " in lowered:
            raise ValueError("Enter a valid email address")
        return lowered


class ParticipantIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(default="", max_length=80)
    level: str = Field(default="", max_length=80)
    care_alert: str = Field(default="", max_length=300)
    family_id: int | None = None


class ClassIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=2, max_length=120)
    level: str = Field(default="", max_length=80)
    weekday: int = Field(ge=0, le=6)
    start_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    duration_minutes: int = Field(ge=10, le=240)
    capacity: int = Field(ge=1, le=100)
    price_cents: int = Field(ge=0, le=1_000_000)
    instructor_id: int | None = None

    @field_validator("start_time")
    @classmethod
    def real_start(cls, value: str) -> str:
        return _clock(value)


class EnrolmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    participant_id: int
    class_id: int


class RosterIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    staff_id: int
    shift_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(pattern=r"^\d{2}:\d{2}$")

    @field_validator("start_time", "end_time")
    @classmethod
    def real_shift_time(cls, value: str) -> str:
        return _clock(value)

    @field_validator("shift_date")
    @classmethod
    def real_shift_date(cls, value: str) -> str:
        return _day(value)


class ClockIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str = Field(pattern=r"^(in|out)$")
    location: str = Field(default="", max_length=200)


class PayrollSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pay_cycle: str = Field(default="fortnightly", pattern=r"^(weekly|fortnightly|monthly)$")
    auto_generate: bool = True
    super_rate_pct: float = Field(default=11.5, ge=0.0, le=30.0)
    standard_day_hours: float = Field(default=8.0, ge=1.0, le=16.0)


class ParticipantUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(default="", max_length=80)
    level: str = Field(default="", max_length=80)
    care_alert: str = Field(default="", max_length=500)
    email: str = Field(default="", max_length=160)
    phone: str = Field(default="", max_length=40)


class BusinessEmailIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    to_address: str = Field(min_length=3, max_length=160)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=4000)


class AttendanceIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    enrolment_id: int
    occurrence_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    status: str = Field(pattern=r"^(present|late|absent|excused)$")

    @field_validator("occurrence_date")
    @classmethod
    def real_occurrence(cls, value: str) -> str:
        return _day(value)


class NoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    note: str = Field(min_length=2, max_length=1000)
    flagged: bool = False


class NoticeIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    audience: str = Field(pattern=r"^(families|staff|all)$")
    title: str = Field(min_length=2, max_length=140)
    body: str = Field(min_length=2, max_length=2000)
    channel: str = Field(pattern=r"^(in_app|email)$")


class MessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    body: str = Field(min_length=2, max_length=2000)
    participant_id: int | None = None


class InvoiceLineIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    description: str = Field(min_length=2, max_length=200)
    quantity: float = Field(default=1, gt=0, le=1000)
    unit_cents: int = Field(ge=0, le=10_000_000)
    taxable: bool = True


class InvoiceIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    family_id: int
    description: str | None = Field(default=None, min_length=2, max_length=200)
    amount_cents: int | None = Field(default=None, ge=1, le=10_000_000)
    lines: list[InvoiceLineIn] = Field(default_factory=list, max_length=50)
    notes: str = Field(default="", max_length=1000)
    booking_id: int | None = None
    due_date: str = Field(default="", max_length=10)

    @field_validator("due_date")
    @classmethod
    def real_due(cls, value: str) -> str:
        return _day(value) if value else ""


class RefundLineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_id: int
    quantity: float = Field(gt=0, le=100_000)


class RefundIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    invoice_id: int
    kind: str = Field(default="refund", pattern=r"^(refund|return)$")
    reason: str = Field(pattern=r"^(cancellation|no_show_waiver|service_issue|goodwill|product_return|other)$")
    method: str = Field(pattern=r"^(cash|bank|payid|card|stripe|apple_pay|google_pay|link|store_credit|pack_credit)$")
    amount_cents: int | None = Field(default=None, ge=1, le=10_000_000)
    lines: list[RefundLineIn] = Field(default_factory=list, max_length=100)
    notes: str = Field(default="", max_length=1000)
    items_returned: str = Field(default="", max_length=500)
    item_condition: str = Field(default="", pattern=r"^(|unopened|as_new|used|damaged)$")
    restock: bool = False
    pack_id: int | None = None
    pack_sessions: int = Field(default=0, ge=0, le=500)
    issue: bool = True


class RefundRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    invoice_id: int
    kind: str = Field(default="refund", pattern=r"^(refund|return)$")
    reason: str = Field(pattern=r"^(cancellation|no_show_waiver|service_issue|goodwill|product_return|other)$")
    amount_cents: int | None = Field(default=None, ge=1, le=10_000_000)
    note: str = Field(default="", max_length=1000)
    items_returned: str = Field(default="", max_length=500)


class RefundDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    method: str = Field(default="bank", pattern=r"^(cash|bank|payid|card|stripe|apple_pay|google_pay|link|store_credit|pack_credit)$")
    amount_cents: int | None = Field(default=None, ge=1, le=10_000_000)
    notes: str = Field(default="", max_length=1000)
    item_condition: str = Field(default="", pattern=r"^(|unopened|as_new|used|damaged)$")
    restock: bool = False
    pack_id: int | None = None
    pack_sessions: int = Field(default=0, ge=0, le=500)
    issue: bool = True


class PaymentIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    amount_cents: int = Field(ge=1, le=10_000_000)
    method: str = Field(pattern=r"^(cash|bank|payid|card|stripe|apple_pay|google_pay|link|other)$")
    kind: str = Field(default="payment", pattern=r"^(payment|refund)$")
    reference: str = Field(default="", max_length=120)
    received_on: str = Field(default="", max_length=10)

    @field_validator("received_on")
    @classmethod
    def real_day(cls, value: str) -> str:
        return _day(value) if value else ""


class DepositIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    amount_cents: int = Field(ge=1, le=10_000_000)
    method: str = Field(pattern=r"^(cash|bank|payid|card|stripe|apple_pay|google_pay|link|other)$")
    reference: str = Field(default="", max_length=120)


class FeeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fee: str = Field(pattern=r"^(no_show|late_cancel)$")
    amount_cents: int | None = Field(default=None, ge=1, le=10_000_000)


class RescheduleIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    class_id: int
    occurrence_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    cancel_token: str | None = Field(default=None, min_length=10, max_length=200)

    @field_validator("occurrence_date")
    @classmethod
    def real_date(cls, value: str) -> str:
        return _day(value)


class TaxSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    tax_registered: bool = False
    tax_rate_bp: int = Field(default=0, ge=0, le=5000)
    prices_include_tax: bool = True
    business_number: str = Field(default="", max_length=40)
    business_number_label: str = Field(default="", max_length=40)
    legal_name: str = Field(default="", max_length=120)
    business_address: str = Field(default="", max_length=300)
    invoice_prefix: str = Field(default="INV-", min_length=1, max_length=12, pattern=r"^[A-Za-z0-9/_.-]+$")
    receipt_prefix: str = Field(default="RCT-", min_length=1, max_length=12, pattern=r"^[A-Za-z0-9/_.-]+$")
    payment_terms_days: int = Field(default=7, ge=0, le=365)
    bank_details: str = Field(default="", max_length=500)
    invoice_footer: str = Field(default="", max_length=500)
    noshow_fee_cents: int = Field(default=0, ge=0, le=10_000_000)
    late_cancel_fee_cents: int = Field(default=0, ge=0, le=10_000_000)
    overdue_reminders: bool = False
    review_link: str = Field(default="", max_length=500)
    review_delay_hours: int = Field(default=2, ge=0, le=24 * 14)
    invoice_accent: str = Field(default="", pattern=r"^(|#[0-9a-fA-F]{6})$")
    invoice_logo: str = Field(default="", max_length=500)

    @field_validator("invoice_logo")
    @classmethod
    def logo_is_https(cls, value: str) -> str:
        if value and not (value.startswith("https://") or value.startswith("/static/")):
            raise ValueError("logo must be an https:// address")
        return value


class TestMessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    channel: str = Field(pattern=r"^(email|sms)$")
    to: str = Field(default="", max_length=254)


class CodeIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    code: str = Field(min_length=6, max_length=6)


class EnquiryIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    phone: str = Field(default="", max_length=30)
    message: str = Field(min_length=2, max_length=2000)

    @field_validator("email")
    @classmethod
    def email_shape(cls, value: str) -> str:
        lowered = value.lower()
        if lowered.count("@") != 1 or lowered.startswith("@") or lowered.endswith("@"):
            raise ValueError("Enter a valid email address")
        return lowered


class SetupIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    business_type: str = Field(pattern=r"^(general|tutoring|music|fitness|clinic|dance)$")
    business_name: str = Field(min_length=2, max_length=80)
    owner_name: str = Field(min_length=2, max_length=80)
    owner_email: str = Field(min_length=3, max_length=254)
    owner_password: str = Field(min_length=12, max_length=200)
    locale: str = "en"
    country: str = "AU"
    currency: str = "AUD"
    time_zone: str = ""
    week_start: int = Field(default=1, ge=0, le=1)
    date_style: str = Field(default="medium", pattern=r"^(short|medium|long)$")
    tax_label: str = Field(default="Tax", min_length=2, max_length=40)

    @field_validator("owner_email")
    @classmethod
    def email_shape(cls, value: str) -> str:
        lowered = value.lower()
        if lowered.count("@") != 1 or lowered.startswith("@") or lowered.endswith("@"):
            raise ValueError("Enter a valid email address")
        return lowered


class RegionIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    locale: str
    country: str = Field(min_length=2, max_length=2)
    currency: str = Field(min_length=3, max_length=3)
    time_zone: str = Field(min_length=1, max_length=80)
    week_start: int = Field(ge=0, le=1)
    date_style: str = Field(pattern=r"^(short|medium|long)$")
    tax_label: str = Field(min_length=2, max_length=40)


class PreferencesIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    locale: str = ""
    time_zone: str = ""


class DemoEnterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str = Field(pattern=r"^(family|staff|manager|owner)$")


class BookingPolicyIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    public_enabled: bool = True
    cancel_window_hours: int = Field(ge=0, le=24 * 60)
    reminder_hours: int = Field(ge=0, le=24 * 30)
    waitlist_auto: bool = True
    waitlist_claim_minutes: int = Field(default=120, ge=10, le=60 * 48)
    cancellation_policy: str = Field(min_length=8, max_length=1000)
    noshow_policy: str = Field(min_length=8, max_length=1000)
    deposit_cents: int = Field(default=0, ge=0, le=10_000_000)


class PublicBookingIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    class_id: int
    occurrence_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    phone: str = Field(default="", max_length=30)

    @field_validator("email")
    @classmethod
    def email_shape(cls, value: str) -> str:
        lowered = value.lower()
        if lowered.count("@") != 1 or lowered.startswith("@") or lowered.endswith("@"):
            raise ValueError("Enter a valid email address")
        return lowered

    @field_validator("occurrence_date")
    @classmethod
    def real_date(cls, value: str) -> str:
        return _day(value)


class CancelTokenIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    cancel_token: str = Field(min_length=10, max_length=200)


class PortalBookingIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    participant_id: int
    class_id: int
    occurrence_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")

    @field_validator("occurrence_date")
    @classmethod
    def real_date(cls, value: str) -> str:
        return _day(value)


class CreditPackIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    family_id: int
    name: str = Field(min_length=2, max_length=120)
    kind: str = Field(pattern=r"^(pack|membership)$")
    sessions: int = Field(ge=1, le=500)
    low_balance_at: int = Field(default=2, ge=0, le=500)
    amount_cents: int | None = Field(default=None, ge=0, le=10_000_000)


class IntakeAnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    participant_id: int | None = None
    waiver_accepted: bool = False
    answers: dict[str, str | bool] = Field(default_factory=dict)


class IntakeFieldIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    key: str = Field(min_length=1, max_length=40)
    label: str = Field(min_length=1, max_length=80)
    field_type: str = Field(pattern=r"^(text|textarea|checkbox|select|date)$")
    required: bool = False
    options: list[str] = Field(default_factory=list)


class IntakeTemplateIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    business_type: str = Field(pattern=r"^(general|tutoring|music|fitness|clinic|dance)$")
    title: str = Field(min_length=2, max_length=120)
    waiver_text: str = Field(default="", max_length=4000)
    required_before_booking: bool = True
    fields: list[IntakeFieldIn] = Field(default_factory=list)


class PaymentLinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    note: str = Field(default="", max_length=500)
    url: str = Field(default="", max_length=500)


def create_app():
    settings = load_settings()
    cipher = fernet_for(settings.data_key)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.db.init()
        if app.state.settings.demo:
            if seed_if_empty(app.state.db, app.state.settings):
                app.state.seed_money()
        task = None
        if app.state.settings.outbound_interval_seconds > 0:
            task = asyncio.create_task(outbound_loop(app.state.settings.outbound_interval_seconds))
        try:
            yield
        finally:
            if task:
                task.cancel()

    async def outbound_loop(interval: int):
        """Send due reminders, invoice emails and review requests without anyone pressing a button."""
        while True:
            await asyncio.sleep(interval)
            try:
                await asyncio.to_thread(background_tick)
            except Exception as exc:  # noqa: BLE001 - keep the loop alive, surface failure cleanly
                app.state.worker_health = {
                    **app.state.worker_health,
                    "last_run_at": now_iso(),
                    "last_status": "error",
                    "last_error": type(exc).__name__,
                }
                logging.getLogger("portal").exception("Background send failed")

    onboard: dict = {}
    app = FastAPI(title=settings.business_name, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.settings = settings
    app.state.worker_health = {"last_run_at": "", "last_status": "idle", "last_error": "", "runs": 0}
    app.state.db = Database(settings)
    app.state.cipher = cipher
    database = app.state.db
    app.state.xero = XeroIntegration(settings)
    app.state.mailer = mailer_service.Mailer(settings)
    try:
        app.state.sms_transport = messaging.build_transport(settings, country=os.environ.get("KIT_SMS_COUNTRY", "AU"))
    except ValueError as exc:
        logging.getLogger("portal").warning("Text messages off: %s", exc)
        app.state.sms_transport = None

    def load_xero_tokens() -> dict:
        with database.session() as conn:
            row = conn.execute("SELECT value FROM portal_settings WHERE key='xero_tokens'").fetchone()
        if not row or not row["value"]:
            return {}
        try:
            return json.loads(decrypt_text(cipher, row["value"]) or "{}")
        except ValueError:
            return {}

    def save_xero_tokens(tokens: dict) -> None:
        sealed = encrypt_text(cipher, json.dumps(tokens)) if tokens else ""
        with database.session() as conn:
            conn.execute(
                """INSERT INTO portal_settings(key, value) VALUES('xero_tokens', ?)
                   ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
                (sealed,),
            )

    app.state.xero.bind_store(load_xero_tokens, save_xero_tokens)

    def http_call(func):
        try:
            return func()
        except PortalError as exc:
            raise HTTPException(exc.status, exc.detail) from exc

    def region_settings(conn) -> dict:
        stored = {row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM portal_settings").fetchall()}
        week = stored.get("week_start", "1")
        try:
            week_start = int(week)
        except ValueError:
            week_start = 1
        if week_start not in {0, 1}:
            week_start = 1
        date_style = stored.get("date_style") or "medium"
        if date_style not in {"short", "medium", "long"}:
            date_style = "medium"
        return {
            "locale": canonical(stored.get("locale")) or canonical(os.environ.get("KIT_DEFAULT_LOCALE")) or "en",
            "country": (stored.get("country") or "AU").upper(),
            "currency": (stored.get("currency") or settings.currency or "AUD").upper(),
            "time_zone": stored.get("time_zone") or settings.timezone or "UTC",
            "week_start": week_start,
            "date_style": date_style,
            "tax_label": stored.get("tax_label") or "Tax",
        }

    def resolve_request_locale(request: Request) -> str:
        user_locale = ""
        session_id = request.cookies.get("portal_session")
        business = "en"
        try:
            with database.session() as conn:
                business = region_settings(conn)["locale"]
                if session_id:
                    row = conn.execute(
                        """SELECT p.locale FROM sessions s
                           LEFT JOIN user_preferences p ON p.user_id=s.user_id
                           WHERE s.id=?""",
                        (session_digest(session_id),),
                    ).fetchone()
                    if row and row["locale"]:
                        user_locale = row["locale"]
        except Exception:
            business = "en"
        return resolve_locale(
            user_locale=user_locale,
            cookie=request.cookies.get("portal_locale"),
            accept=request.headers.get("accept-language"),
            business=business,
        )

    def seal(value: str | None) -> str:
        return encrypt_text(cipher, value)

    def unseal(value: str | None) -> str:
        return decrypt_text(cipher, value)

    @app.middleware("http")
    async def private_api_cache(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Content-Language"] = get_locale()
        return response

    @app.middleware("http")
    async def bind_locale(request: Request, call_next):
        token = set_locale(resolve_request_locale(request))
        try:
            return await call_next(request)
        finally:
            reset_locale(token)

    @app.middleware("http")
    async def request_correlation_and_logging(request: Request, call_next):
        req_id = clean_request_id(request.headers.get("x-request-id"))
        tok = _REQUEST_ID.set(req_id)
        t0 = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            _REQUEST_ID.reset(tok)
        ms = max(1, round((time.perf_counter() - t0) * 1000))
        response.headers["X-Request-ID"] = req_id
        logging.getLogger("portal.http").info(
            json.dumps({
                "event": "http_request",
                "request_id": req_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": ms,
            })
        )
        return response

    def session_user(request: Request) -> dict:
        session_id = request.cookies.get("portal_session")
        if not session_id:
            raise HTTPException(401, t("error.signInRequired"))
        with database.session() as conn:
            row = conn.execute(
                """SELECT s.id AS session_id, s.csrf_token, s.expires_at, s.mfa_verified, s.auth_method,
                          u.id, u.email, u.role, u.first_name, u.last_name,
                          u.mfa_enabled, u.active, COALESCE(p.locale, '') AS locale, COALESCE(p.time_zone, '') AS time_zone
                   FROM sessions s JOIN users u ON u.id=s.user_id
                   LEFT JOIN user_preferences p ON p.user_id=u.id WHERE s.id=?""",
                (session_digest(session_id),),
            ).fetchone()
        if not row or not row["active"] or row["expires_at"] < now_iso():
            raise HTTPException(401, t("error.signInRequired"))
        # Everyone (owner, manager, staff and clients) passes two-factor before the portal opens.
        if not row["mfa_verified"] and request.url.path not in MFA_OPEN:
            raise HTTPException(403, t("error.mfaRequired"))
        if request.method not in {"GET", "HEAD", "OPTIONS"} and request.url.path != "/api/login":
            if not tokens_match(request.headers.get("x-csrf-token"), row["csrf_token"]):
                raise HTTPException(403, t("error.csrf"))
        return row

    def management(user: dict = Depends(session_user)) -> dict:
        if user["role"] not in MANAGEMENT:
            raise HTTPException(403, t("error.management"))
        return user

    def staff_or_management(user: dict = Depends(session_user)) -> dict:
        if user["role"] not in MANAGEMENT and user["role"] != "staff":
            raise HTTPException(403, t("error.staff"))
        return user

    def visible_participant(conn, user: dict, participant_id: int):
        row = conn.execute("SELECT * FROM participants WHERE id=? AND active=1", (participant_id,)).fetchone()
        if not row:
            return None
        if user["role"] in MANAGEMENT:
            return row
        if user["role"] == "family" and row["family_id"] == user["id"]:
            return row
        if user["role"] == "staff" and conn.execute(
            """SELECT 1 FROM enrolments e JOIN classes c ON c.id=e.class_id
               WHERE e.participant_id=? AND e.status='confirmed' AND c.instructor_id=? LIMIT 1""",
            (participant_id, user["id"]),
        ).fetchone():
            return row
        return None

    def public_user(user: dict) -> dict:
        return {"id": user["id"], "email": user["email"], "role": user["role"], "first_name": user["first_name"],
                "last_name": user["last_name"], "mfa_enabled": bool(user["mfa_enabled"]),
                "locale": user.get("locale") or "", "time_zone": user.get("time_zone") or ""}

    auth = SimpleNamespace(**auth_routes.install(
        app, settings=settings, database=database, seal=seal, unseal=unseal,
        session_user=session_user, management=management, public_user=public_user,
    ))

    @app.get("/api/health")
    def health():
        with database.session() as conn:
            conn.execute("SELECT 1 AS ok").fetchone()
        return {"status": "ok", "database": database.backend, "xero_enabled": settings.xero_enabled,
                "demo": settings.demo, "payments_enabled": settings.payments_enabled,
                "mailer_configured": bool(settings.smtp_host and settings.smtp_from),
                "sms_configured": app.state.sms_transport is not None, "time": now_iso()}

    @app.get("/api/ready")
    def ready():
        """Dependency readiness probe: verifies DB connectivity, core financial schema tables, and background worker health."""
        worker = dict(getattr(app.state, "worker_health", {"last_status": "idle"}))
        checks = {
            "database": "error",
            "schema": "error",
            "background_worker": "degraded" if worker.get("last_status") == "error" else "ok",
        }
        try:
            with database.session() as conn:
                conn.execute("SELECT 1 AS ok").fetchone()
                checks["database"] = "ok"
                for tbl in ("users", "invoices", "journal_entries", "audit_log"):
                    conn.execute(f"SELECT 1 FROM {tbl} LIMIT 1").fetchone()
                checks["schema"] = "ok"
        except Exception:
            raise HTTPException(503, detail={"status": "not_ready", "checks": checks, "worker": worker, "time": now_iso()})
        return {"status": "ready", "database": database.backend, "checks": checks, "worker": worker, "time": now_iso()}

    @app.get("/api/public-config")
    def public_config(request: Request):
        payload = settings.public_config()
        with database.session() as conn:
            stored = {row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM portal_settings").fetchall()}
            user_count = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
            if stored.get("business_name"):
                payload["business_name"] = stored["business_name"]
            if stored.get("tagline"):
                payload["tagline"] = stored["tagline"]
            if stored.get("labels"):
                import json
                payload["labels"] = {**payload["labels"], **json.loads(stored["labels"])}
            payload["business_type"] = stored.get("business_type", "")
            payload.update(brand_core.public(brand(conn)))
            stored_hours = onboard["brand_overrides"](stored).get("hours", {}) if onboard else {}
            payload["hours"] = stored_hours
            payload["needs_setup"] = user_count == 0 and not settings.demo
            payload["presets"] = {key: value for key, value in PRESETS.items()}
            region = region_settings(conn)
            payload.update(region)
            user_locale = ""
            session_id = request.cookies.get("portal_session")
            if session_id:
                pref = conn.execute(
                    "SELECT p.locale FROM sessions s LEFT JOIN user_preferences p ON p.user_id=s.user_id WHERE s.id=?",
                    (session_digest(session_id),),
                ).fetchone()
                if pref and pref["locale"]:
                    user_locale = pref["locale"]
            zones = list(COMMON_ZONES)
            if region["time_zone"] not in zones:
                zones.insert(0, region["time_zone"])
        payload["locale"] = resolve_locale(
            user_locale=user_locale,
            cookie=request.cookies.get("portal_locale"),
            accept=request.headers.get("accept-language"),
            business=region["locale"],
        )
        payload["business_locale"] = region["locale"]
        payload["locales"] = [{"id": code, "name": LOCALE_NAMES[code]} for code in LOCALES]
        payload["time_zones"] = zones
        return payload

    @app.get("/api/demo")
    def demo():
        if not settings.demo:
            raise HTTPException(404, t("error.notFound"))
        return demo_directory()

    def note_attempt(email: str, success: int) -> None:
        with database.session() as conn:
            conn.execute("INSERT INTO login_attempts(email,success,created_at) VALUES(?,?,?)", (email, success, now_iso()))

    @app.post("/api/login")
    def login(payload: LoginIn, request: Request):
        email = payload.email.lower()
        cutoff = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat()
        with database.session() as conn:
            failures = conn.execute(
                "SELECT COUNT(*) AS n FROM login_attempts WHERE email=? AND success=0 AND created_at>?",
                (email, cutoff),
            ).fetchone()["n"]
            user = conn.execute("SELECT * FROM users WHERE email=? AND active=1", (email,)).fetchone()
            user = dict(user) if user else None
        if user and user.get("mfa_secret"):
            user["mfa_secret"] = unseal(user["mfa_secret"])
        if failures >= 8:
            raise HTTPException(429, t("error.tooManySignIns"))
        if not user or not password_verify(payload.password, user["password_hash"]):
            note_attempt(email, 0)
            raise HTTPException(401, t("error.authFailed"))
        verified = False
        if payload.code:
            # One-step sign-in with the authenticator code typed on the same form.
            with database.session() as conn:
                if twofactor.too_many_failures(conn, user["id"]):
                    raise HTTPException(429, t("error.tooManySignIns"))
                verified = bool(user["mfa_enabled"] and user["mfa_secret"] and totp_ok(user["mfa_secret"], payload.code))
                twofactor.note_code(conn, user["id"], verified)
            if not verified:
                note_attempt(email, 0)
                raise HTTPException(401, t("error.authFailed"))
        with database.session() as conn:
            session_id, session = auth.begin_session(conn, request, user, "password", verified=verified)
            conn.execute("INSERT INTO login_attempts(email,success,created_at) VALUES(?,1,?)", (email, now_iso()))
            body = auth.state_payload(conn, user, session)
        response = JSONResponse(body)
        auth.set_session_cookie(response, session_id)
        return response

    @app.post("/api/logout")
    def logout(request: Request, user: dict = Depends(session_user)):
        with database.session() as conn:
            conn.execute("DELETE FROM sessions WHERE id=?", (user["session_id"],))
            audit(conn, user["id"], "logout", "user", user["id"])
        response = JSONResponse({"ok": True})
        response.delete_cookie("portal_session", path="/")
        return response

    @app.get("/api/session")
    def current_session(request: Request):
        """Like /api/me, but a signed-out visitor gets a calm 200 instead of a 401 in the console."""
        try:
            user = session_user(request)
        except HTTPException:
            return {"signed_in": False}
        return {"signed_in": True, **me(user)}

    @app.get("/api/me")
    def me(user: dict = Depends(session_user)):
        with database.session() as conn:
            full = auth.load_user(conn, user["id"])
            full["locale"], full["time_zone"] = user.get("locale") or "", user.get("time_zone") or ""
            body = auth.state_payload(conn, full, user)
        return {**body, "labels": settings.labels.as_dict()}

    @app.get("/api/participants")
    def list_participants(user: dict = Depends(session_user)):
        with database.session() as conn:
            if user["role"] == "family":
                rows = conn.execute("SELECT * FROM participants WHERE family_id=? AND active=1 ORDER BY id", (user["id"],)).fetchall()
            elif user["role"] == "staff":
                rows = conn.execute(
                    """SELECT DISTINCT p.* FROM participants p
                       JOIN enrolments e ON e.participant_id=p.id AND e.status='confirmed'
                       JOIN classes c ON c.id=e.class_id AND c.instructor_id=?
                       WHERE p.active=1 ORDER BY p.id""",
                    (user["id"],),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM participants WHERE active=1 ORDER BY id").fetchall()
        for row in rows:
            if user["role"] == "family":
                row.pop("care_alert", None)
            else:
                row["care_alert"] = unseal(row.get("care_alert"))
        return {"participants": rows}

    @app.post("/api/participants")
    def create_participant(payload: ParticipantIn, user: dict = Depends(session_user)):
        family_id = user["id"] if user["role"] == "family" else payload.family_id
        if user["role"] == "family" and payload.family_id not in (None, user["id"]):
            raise HTTPException(403, t("error.ownAccount"))
        if user["role"] == "staff":
            raise HTTPException(403, t("error.staffNoFamily"))
        if user["role"] in MANAGEMENT and not family_id:
            raise HTTPException(400, t("error.familyRequired"))
        with database.session() as conn:
            if user["role"] in MANAGEMENT and not conn.execute("SELECT 1 FROM users WHERE id=? AND role='family' AND active=1", (family_id,)).fetchone():
                raise HTTPException(404, t("error.familyMissing"))
            ident = conn.execute(
                "INSERT INTO participants(family_id,first_name,last_name,level,care_alert,active,created_at) VALUES(?,?,?,?,?,1,?)",
                (family_id, payload.first_name, payload.last_name, payload.level, seal(payload.care_alert), now_iso()),
            ).lastrowid
            audit(conn, user["id"], "create_participant", "participant", ident)
        return {"id": ident}

    @app.get("/api/participants/{participant_id}")
    def get_participant(participant_id: int, user: dict = Depends(staff_or_management)):
        with database.session() as conn:
            row = conn.execute(
                "SELECT p.*, u.email AS account_email, u.phone AS account_phone, "
                "u.first_name AS account_first_name, u.last_name AS account_last_name "
                "FROM participants p LEFT JOIN users u ON u.id=p.family_id WHERE p.id=? AND p.active=1",
                (participant_id,),
            ).fetchone()
            if not row:
                raise HTTPException(404, "Client not found.")
            profile = dict(row)
            profile["care_alert"] = unseal(profile.get("care_alert"))
            bookings = conn.execute(
                "SELECT b.id, b.occurrence_date, b.status, c.title, c.start_time "
                "FROM bookings b JOIN classes c ON c.id=b.class_id "
                "WHERE b.participant_id=? ORDER BY b.occurrence_date DESC, b.id DESC LIMIT 12",
                (participant_id,),
            ).fetchall()
            invoices = []
            if user["role"] in MANAGEMENT and profile.get("family_id"):
                invoices = conn.execute(
                    "SELECT id, number, description, amount_cents, status, due_date "
                    "FROM invoices WHERE family_id=? AND voided_at IS NULL ORDER BY id DESC LIMIT 10",
                    (profile["family_id"],),
                ).fetchall()
            notes = conn.execute(
                "SELECT id, note, flagged, created_at FROM care_notes WHERE participant_id=? AND archived_at IS NULL ORDER BY id DESC LIMIT 10",
                (participant_id,),
            ).fetchall()
        return {"participant": profile, "bookings": bookings, "invoices": invoices, "notes": notes}

    @app.put("/api/participants/{participant_id}")
    def update_participant(participant_id: int, payload: ParticipantUpdateIn, user: dict = Depends(staff_or_management)):
        with database.session() as conn:
            row = conn.execute("SELECT id, family_id FROM participants WHERE id=? AND active=1", (participant_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Client not found.")
            conn.execute(
                "UPDATE participants SET first_name=?, last_name=?, level=?, care_alert=? WHERE id=?",
                (payload.first_name, payload.last_name, payload.level, seal(payload.care_alert), participant_id),
            )
            if user["role"] in MANAGEMENT and row["family_id"]:
                if payload.email and "@" in payload.email:
                    dup = conn.execute("SELECT 1 FROM users WHERE LOWER(email)=? AND id<>?", (payload.email.lower(), row["family_id"])).fetchone()
                    if dup:
                        raise HTTPException(409, "Another account already uses this email.")
                    conn.execute("UPDATE users SET email=?, phone=? WHERE id=?", (payload.email.lower(), payload.phone, row["family_id"]))
                elif payload.phone is not None:
                    conn.execute("UPDATE users SET phone=? WHERE id=?", (payload.phone, row["family_id"]))
            audit(conn, user["id"], "update_participant", "participant", participant_id, f"{payload.first_name} {payload.last_name}".strip())
        return {"id": participant_id, "updated": True}

    @app.get("/api/classes")
    def list_classes(user: dict = Depends(session_user)):
        with database.session() as conn:
            rows = conn.execute("SELECT id,title,level,weekday,start_time,duration_minutes,capacity,price_cents,instructor_id,active FROM classes WHERE active=1 ORDER BY weekday, start_time").fetchall()
        return {"classes": rows}

    @app.post("/api/classes")
    def create_class(payload: ClassIn, user: dict = Depends(management)):
        with database.session() as conn:
            ident = conn.execute(
                """INSERT INTO classes(title,level,weekday,start_time,duration_minutes,capacity,price_cents,instructor_id,active)
                   VALUES(?,?,?,?,?,?,?,?,1)""",
                (payload.title, payload.level, payload.weekday, payload.start_time, payload.duration_minutes,
                 payload.capacity, payload.price_cents, payload.instructor_id),
            ).lastrowid
            audit(conn, user["id"], "create_class", "class", ident)
        return {"id": ident}

    @app.get("/api/enrolments")
    def list_enrolments(user: dict = Depends(session_user)):
        with database.session() as conn:
            if user["role"] == "family":
                rows = conn.execute(
                    """SELECT e.*, p.first_name, p.last_name, c.title, c.start_time, c.weekday FROM enrolments e
                       JOIN participants p ON p.id=e.participant_id JOIN classes c ON c.id=e.class_id
                       WHERE p.family_id=? ORDER BY e.id DESC""",
                    (user["id"],),
                ).fetchall()
            elif user["role"] == "staff":
                rows = conn.execute(
                    """SELECT e.*, p.first_name, p.last_name, c.title, c.start_time, c.weekday FROM enrolments e
                       JOIN participants p ON p.id=e.participant_id JOIN classes c ON c.id=e.class_id
                       WHERE c.instructor_id=? ORDER BY e.id DESC""",
                    (user["id"],),
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT e.*, p.first_name, p.last_name, c.title FROM enrolments e
                       JOIN participants p ON p.id=e.participant_id JOIN classes c ON c.id=e.class_id ORDER BY e.id DESC"""
                ).fetchall()
        return {"enrolments": rows}

    @app.post("/api/enrolments")
    def request_enrolment(payload: EnrolmentIn, user: dict = Depends(session_user)):
        with database.session() as conn:
            participant = visible_participant(conn, user, payload.participant_id)
            if not participant or (user["role"] == "staff"):
                raise HTTPException(404, t("error.personMissing"))
            if user["role"] == "family" and participant["family_id"] != user["id"]:
                raise HTTPException(404, t("error.personMissing"))
            if user["role"] == "family":
                try:
                    intake_service.require_intake(conn, participant["family_id"])
                except PortalError as exc:
                    raise HTTPException(exc.status, exc.detail) from exc
            lesson = conn.execute("SELECT id, capacity FROM classes WHERE id=? AND active=1", (payload.class_id,)).fetchone()
            if not lesson:
                raise HTTPException(404, t("error.classMissing"))
            taken = conn.execute(
                "SELECT COUNT(*) AS n FROM enrolments WHERE class_id=? AND status='confirmed'",
                (payload.class_id,),
            ).fetchone()["n"]
            if taken >= lesson["capacity"]:
                ident = conn.execute(
                    "INSERT INTO waitlist(participant_id,class_id,status,created_at) VALUES(?,?,'waiting',?)",
                    (payload.participant_id, payload.class_id, now_iso()),
                ).lastrowid
                audit(conn, user["id"], "join_waitlist", "waitlist", ident)
                return {"id": ident, "status": "waitlist"}
            try:
                ident = conn.execute(
                    "INSERT INTO enrolments(participant_id,class_id,status,created_at) VALUES(?,?,?,?)",
                    (payload.participant_id, payload.class_id, "requested", now_iso()),
                ).lastrowid
            except Conflict as exc:
                raise HTTPException(409, t("error.enrolmentSave")) from exc
            audit(conn, user["id"], "request_enrolment", "enrolment", ident)
        return {"id": ident, "status": "requested"}

    @app.post("/api/enrolments/{enrolment_id}/confirm")
    def confirm_enrolment(enrolment_id: int, user: dict = Depends(staff_or_management)):
        with database.session() as conn:
            row = conn.execute("SELECT * FROM enrolments WHERE id=?", (enrolment_id,)).fetchone()
            if not row:
                raise HTTPException(404, t("error.enrolmentMissing"))
            if user["role"] == "staff":
                lesson = conn.execute("SELECT instructor_id FROM classes WHERE id=?", (row["class_id"],)).fetchone()
                if not lesson or lesson["instructor_id"] != user["id"]:
                    raise HTTPException(404, t("error.enrolmentMissing"))
            conn.execute("UPDATE enrolments SET status='confirmed' WHERE id=?", (enrolment_id,))
            audit(conn, user["id"], "confirm_enrolment", "enrolment", enrolment_id)
        return {"id": enrolment_id, "status": "confirmed"}

    @app.get("/api/roster")
    def roster(user: dict = Depends(staff_or_management)):
        from .books import staffing
        with database.session() as conn:
            staffing.ensure_employee_codes(conn)
            if user["role"] == "staff":
                rows = conn.execute(
                    "SELECT r.*, u.first_name AS staff_first_name, u.last_name AS staff_last_name, u.role AS staff_role, "
                    "p.employee_code AS staff_code "
                    "FROM rosters r LEFT JOIN users u ON u.id=r.staff_id LEFT JOIN staff_profiles p ON p.user_id=r.staff_id "
                    "WHERE r.staff_id=? AND r.status='published' ORDER BY r.shift_date, r.start_time",
                    (user["id"],),
                ).fetchall()
                staff = [w for w in staffing.list_workers(conn) if w["id"] == user["id"]]
                leave = staffing.list_leave(conn, staff_id=user["id"])
            else:
                rows = conn.execute(
                    "SELECT r.*, u.first_name AS staff_first_name, u.last_name AS staff_last_name, u.role AS staff_role, "
                    "p.employee_code AS staff_code "
                    "FROM rosters r LEFT JOIN users u ON u.id=r.staff_id LEFT JOIN staff_profiles p ON p.user_id=r.staff_id "
                    "ORDER BY r.shift_date, r.start_time, r.id"
                ).fetchall()
                staff = staffing.list_workers(conn)
                leave = staffing.list_leave(conn)
            open_clock = conn.execute(
                "SELECT id, clock_in FROM time_entries WHERE staff_id=? AND clock_out IS NULL ORDER BY id DESC LIMIT 1",
                (user["id"],),
            ).fetchone()
        return {"shifts": rows, "staff": staff, "leave": leave, "clocked_in": open_clock}

    @app.post("/api/roster")
    def create_shift(payload: RosterIn, user: dict = Depends(management)):
        if payload.end_time <= payload.start_time:
            raise HTTPException(400, t("error.shiftOrder"))
        with database.session() as conn:
            staff = conn.execute("SELECT id, role FROM users WHERE id=? AND active=1", (payload.staff_id,)).fetchone()
            if not staff or staff["role"] not in {"staff", "manager", "owner"}:
                raise HTTPException(404, t("error.staffMissing"))
            ident = conn.execute(
                "INSERT INTO rosters(staff_id,shift_date,start_time,end_time,status,created_at) VALUES(?,?,?,?, 'draft', ?)",
                (payload.staff_id, payload.shift_date, payload.start_time, payload.end_time, now_iso()),
            ).lastrowid
            audit(conn, user["id"], "create_shift", "roster", ident)
        return {"id": ident, "status": "draft"}

    @app.post("/api/roster/{shift_id}/publish")
    def publish_shift(shift_id: int, user: dict = Depends(management)):
        with database.session() as conn:
            row = conn.execute("SELECT id FROM rosters WHERE id=?", (shift_id,)).fetchone()
            if not row:
                raise HTTPException(404, t("error.shiftMissing"))
            conn.execute("UPDATE rosters SET status='published' WHERE id=?", (shift_id,))
            audit(conn, user["id"], "publish_shift", "roster", shift_id)
        return {"id": shift_id, "status": "published"}

    @app.post("/api/clock")
    def clock(payload: ClockIn, user: dict = Depends(staff_or_management)):
        from datetime import datetime
        loc = (payload.location or "").strip()[:200]
        with database.session() as conn:
            open_row = conn.execute(
                "SELECT id, clock_in, hourly_rate_cents FROM time_entries WHERE staff_id=? AND clock_out IS NULL",
                (user["id"],),
            ).fetchone()
            prof = conn.execute("SELECT hourly_rate_cents FROM staff_profiles WHERE user_id=?", (user["id"],)).fetchone()
            fallback_rate = int(prof["hourly_rate_cents"]) if prof and prof["hourly_rate_cents"] else 0
            today_iso = business_today(conn).isoformat()
            rate = int(staffing.effective_rate_on(conn, user["id"], today_iso, fallback_rate)["hourly_rate_cents"])
            if payload.action == "in":
                if open_row:
                    raise HTTPException(409, t("error.alreadyIn"))
                try:
                    ident = conn.execute(
                        "INSERT INTO time_entries(staff_id,clock_in,clock_out,status,clock_in_location,hourly_rate_cents) VALUES(?,?,NULL,'open',?,?)",
                        (user["id"], now_iso(), loc, rate),
                    ).lastrowid
                except Conflict as exc:
                    raise HTTPException(409, t("error.alreadyIn")) from exc
                audit(conn, user["id"], "clock_in", "time_entry", ident, loc)
                return {"id": ident, "status": "open", "location": loc}
            if not open_row:
                raise HTTPException(409, t("error.notIn"))
            out_ts = now_iso()
            shift_rate = int(staffing.effective_rate_on(conn, user["id"], str(open_row["clock_in"])[:10], fallback_rate)["hourly_rate_cents"])
            use_rate = int(open_row["hourly_rate_cents"] or 0) or shift_rate
            mins = 0
            try:
                t_in = datetime.fromisoformat(open_row["clock_in"])
                t_out = datetime.fromisoformat(out_ts)
                secs = max(0, int((t_out - t_in).total_seconds()))
                mins = max(1, round(secs / 60)) if secs > 0 else 0
            except Exception:
                mins = 0
            gross = round(mins * use_rate / 60) if use_rate > 0 else 0
            conn.execute(
                "UPDATE time_entries SET clock_out=?, status='closed', clock_out_location=?, duration_minutes=?, hourly_rate_cents=?, gross_pay_cents=? WHERE id=?",
                (out_ts, loc, mins, use_rate, gross, open_row["id"]),
            )
            audit(conn, user["id"], "clock_out", "time_entry", open_row["id"], f"{mins}m {loc}".strip())
        res = {"id": open_row["id"], "status": "closed", "duration_minutes": mins}
        if user["role"] == "owner":
            res["gross_pay_cents"] = gross
        return res

    def _payroll_cfg(conn) -> dict:
        kv = stored_settings(conn)
        cycle = kv.get("payroll_cycle", "fortnightly")
        if cycle not in {"weekly", "fortnightly", "monthly"}:
            cycle = "fortnightly"
        try:
            super_pct = float(kv.get("payroll_super_pct", "11.5"))
        except ValueError:
            super_pct = 11.5
        try:
            day_hrs = float(kv.get("payroll_day_hours", "8.0"))
        except ValueError:
            day_hrs = 8.0
        return {
            "pay_cycle": cycle,
            "auto_generate": kv.get("payroll_auto_generate", "true") != "false",
            "super_rate_pct": super_pct,
            "standard_day_hours": day_hrs,
        }

    def _payroll_period_bounds(today_d, cycle: str):
        import calendar
        from datetime import date, timedelta
        if cycle == "weekly":
            start = today_d - timedelta(days=today_d.weekday())
            return start, start + timedelta(days=6)
        if cycle == "monthly":
            last_day = calendar.monthrange(today_d.year, today_d.month)[1]
            return date(today_d.year, today_d.month, 1), date(today_d.year, today_d.month, last_day)
        # fortnightly: anchored to ISO Monday fortnight
        monday = today_d - timedelta(days=today_d.weekday())
        iso_week = monday.isocalendar().week
        if iso_week % 2 == 0:
            monday = monday - timedelta(days=7)
        return monday, monday + timedelta(days=13)

    def _compute_period_payslips(conn, start_d, end_d, pcfg: dict, *, only_staff_id: int | None = None) -> list[dict]:
        from datetime import date
        from .books import staffing
        staffing.ensure_employee_codes(conn)
        start_s, end_s = start_d.isoformat(), end_d.isoformat()
        w_where = "AND u.id=?" if only_staff_id else ""
        w_params = (only_staff_id,) if only_staff_id else ()
        workers = conn.execute(
            f"SELECT u.id, u.first_name, u.last_name, u.role, p.employee_code, p.job_title, p.hourly_rate_cents "
            f"FROM users u LEFT JOIN staff_profiles p ON p.user_id=u.id "
            f"WHERE u.role IN ('owner','manager','staff') AND u.active=1 {w_where} "
            f"ORDER BY u.first_name, u.last_name",
            w_params,
        ).fetchall()
        t_rows = conn.execute(
            "SELECT staff_id, duration_minutes, gross_pay_cents, clock_in FROM time_entries "
            "WHERE status='closed' AND substr(clock_in,1,10) >= ? AND substr(clock_in,1,10) <= ?",
            (start_s, end_s),
        ).fetchall()
        l_rows = conn.execute(
            "SELECT staff_id, leave_type, start_date, end_date FROM staff_leave "
            "WHERE status='approved' AND end_date >= ? AND start_date <= ?",
            (start_s, end_s),
        ).fetchall()
        by_time: dict[int, tuple[int, int]] = {}
        for r in t_rows:
            sid = int(r["staff_id"])
            pm, pp = by_time.get(sid, (0, 0))
            by_time[sid] = (pm + int(r["duration_minutes"] or 0), pp + int(r["gross_pay_cents"] or 0))
        by_leave: dict[int, dict[str, int]] = {}
        for r in l_rows:
            sid = int(r["staff_id"])
            try:
                ls = max(start_d, date.fromisoformat(r["start_date"]))
                le = min(end_d, date.fromisoformat(r["end_date"]))
                days = max(0, (le - ls).days + 1)
            except ValueError:
                days = 0
            if days <= 0:
                continue
            bucket = by_leave.setdefault(sid, {"annual": 0, "sick": 0, "personal": 0, "unpaid": 0})
            lt = r["leave_type"]
            if lt in bucket:
                bucket[lt] += days
        day_hrs = float(pcfg["standard_day_hours"])
        super_rate = float(pcfg["super_rate_pct"]) / 100.0
        out = []
        for w in workers:
            sid = int(w["id"])
            base_rate = int(w["hourly_rate_cents"] or 0)
            eff = staffing.effective_rate_on(conn, sid, end_s, base_rate)
            rate = int(eff["hourly_rate_cents"])
            super_rate = float(eff.get("super_rate_pct") or pcfg["super_rate_pct"]) / 100.0
            worked_mins, ord_pay = by_time.get(sid, (0, 0))
            if ord_pay == 0 and worked_mins > 0 and rate > 0:
                ord_pay = round(worked_mins * rate / 60)
            lv = by_leave.get(sid, {"annual": 0, "sick": 0, "personal": 0, "unpaid": 0})
            paid_leave_days = lv["annual"] + lv["sick"] + lv["personal"]
            paid_leave_hrs = round(paid_leave_days * day_hrs, 2)
            paid_leave_pay = round(paid_leave_hrs * rate)
            gross = ord_pay + paid_leave_pay
            sup = round(gross * super_rate)
            out.append({
                "staff_id": sid,
                "employee_code": w["employee_code"] or "",
                "name": f"{w['first_name']} {w['last_name']}".strip(),
                "job_title": w["job_title"] or w["role"],
                "hourly_rate_cents": rate,
                "worked_minutes": worked_mins,
                "worked_hours": round(worked_mins / 60.0, 2),
                "ordinary_pay_cents": ord_pay,
                "annual_leave_days": lv["annual"],
                "sick_leave_days": lv["sick"],
                "personal_leave_days": lv["personal"],
                "unpaid_leave_days": lv["unpaid"],
                "paid_leave_hours": paid_leave_hrs,
                "paid_leave_pay_cents": paid_leave_pay,
                "gross_pay_cents": gross,
                "super_cents": sup,
                "period_start": start_s,
                "period_end": end_s,
            })
        return out

    @app.put("/api/payroll/settings")
    def update_payroll_settings(payload: PayrollSettingsIn, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        with database.session() as conn:
            pairs = [
                ("payroll_cycle", payload.pay_cycle),
                ("payroll_auto_generate", "true" if payload.auto_generate else "false"),
                ("payroll_super_pct", f"{payload.super_rate_pct:.2f}"),
                ("payroll_day_hours", f"{payload.standard_day_hours:.2f}"),
            ]
            for k, v in pairs:
                conn.execute(
                    "INSERT INTO portal_settings(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (k, v),
                )
            audit(conn, user["id"], "payroll_settings_update", "portal_settings", None, f"{payload.pay_cycle} auto={payload.auto_generate}")
            return _payroll_cfg(conn)

    @app.get("/api/timesheets")
    def timesheets(start: str = "", end: str = "", user: dict = Depends(staff_or_management)):
        from .books import staffing
        is_owner = user["role"] == "owner"
        with database.session() as conn:
            staffing.ensure_employee_codes(conn)
            pcfg = _payroll_cfg(conn)
            today_d = business_today(conn)
            p_start, p_end = _payroll_period_bounds(today_d, pcfg["pay_cycle"])
            if start:
                try:
                    p_start = date.fromisoformat(start)
                except ValueError:
                    pass
            if end:
                try:
                    p_end = date.fromisoformat(end)
                except ValueError:
                    pass
            if user["role"] == "staff":
                rows = conn.execute(
                    "SELECT t.*, u.first_name, u.last_name, u.role, p.employee_code "
                    "FROM time_entries t JOIN users u ON u.id=t.staff_id LEFT JOIN staff_profiles p ON p.user_id=t.staff_id "
                    "WHERE t.staff_id=? ORDER BY t.id DESC LIMIT 100",
                    (user["id"],),
                ).fetchall()
                payslips = _compute_period_payslips(conn, p_start, p_end, pcfg, only_staff_id=user["id"])
            else:
                rows = conn.execute(
                    "SELECT t.*, u.first_name, u.last_name, u.role, p.employee_code "
                    "FROM time_entries t JOIN users u ON u.id=t.staff_id LEFT JOIN staff_profiles p ON p.user_id=t.staff_id "
                    "ORDER BY t.id DESC LIMIT 150"
                ).fetchall()
                payslips = _compute_period_payslips(conn, p_start, p_end, pcfg)
            open_mine = conn.execute(
                "SELECT id, clock_in, hourly_rate_cents FROM time_entries WHERE staff_id=? AND clock_out IS NULL ORDER BY id DESC LIMIT 1",
                (user["id"],),
            ).fetchone()
        entries = [dict(r) for r in rows]
        open_entry = dict(open_mine) if open_mine else None
        if not is_owner:
            for e in entries:
                e["hourly_rate_cents"] = 0
                e["gross_pay_cents"] = 0
            if open_entry:
                open_entry["hourly_rate_cents"] = 0
            for p in payslips:
                p["hourly_rate_cents"] = 0
                p["ordinary_pay_cents"] = 0
                p["paid_leave_pay_cents"] = 0
                p["gross_pay_cents"] = 0
                p["super_cents"] = 0
        total_mins = sum(int(p["worked_minutes"]) for p in payslips)
        total_pay = sum(int(p["gross_pay_cents"]) for p in payslips) if is_owner else 0
        total_super = sum(int(p["super_cents"]) for p in payslips) if is_owner else 0
        active_now = sum(1 for e in entries if e.get("status") == "open")
        return {
            "entries": entries,
            "open_entry": open_entry,
            "can_view_pay": is_owner,
            "payroll_settings": pcfg,
            "period": {"start": p_start.isoformat(), "end": p_end.isoformat(), "cycle": pcfg["pay_cycle"]},
            "payslips": payslips,
            "summary": {
                "total_minutes": total_mins,
                "total_pay_cents": total_pay,
                "total_super_cents": total_super,
                "active_now": active_now,
            },
        }

    @app.get("/api/timesheets/csv")
    def timesheets_csv(user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        import csv, io
        from .books import staffing
        with database.session() as conn:
            staffing.ensure_employee_codes(conn)
            rows = conn.execute(
                "SELECT t.*, u.first_name, u.last_name, p.employee_code "
                "FROM time_entries t JOIN users u ON u.id=t.staff_id LEFT JOIN staff_profiles p ON p.user_id=t.staff_id "
                "ORDER BY t.id DESC LIMIT 500"
            ).fetchall()
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["EMP Code", "Worker", "Clock In", "In Location", "Clock Out", "Out Location", "Hours", "Hourly Rate", "Gross Pay", "Status"])
        for r in rows:
            mins = int(r["duration_minutes"] or 0)
            w.writerow([
                r["employee_code"] or "",
                f"{r['first_name']} {r['last_name']}".strip(),
                r["clock_in"] or "",
                r["clock_in_location"] or "",
                r["clock_out"] or "",
                r["clock_out_location"] or "",
                f"{mins / 60:.2f}",
                f"{int(r['hourly_rate_cents'] or 0) / 100:.2f}",
                f"{int(r['gross_pay_cents'] or 0) / 100:.2f}",
                r["status"],
            ])
        return Response(buf.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="timesheets-payroll.csv"'})

    @app.get("/api/payroll/payslip/{staff_id}/print")
    def payroll_payslip_print(staff_id: int, start: str = "", end: str = "", user: dict = Depends(staff_or_management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        from html import escape
        from .books import staffing
        with database.session() as conn:
            staffing.ensure_employee_codes(conn)
            worker = conn.execute(
                "SELECT u.id, u.first_name, u.last_name, u.email, u.role, p.employee_code, p.job_title, p.hourly_rate_cents "
                "FROM users u LEFT JOIN staff_profiles p ON p.user_id=u.id WHERE u.id=?",
                (staff_id,),
            ).fetchone()
            if not worker:
                raise HTTPException(404, "Worker not found.")
            pcfg = _payroll_cfg(conn)
            p_start, p_end = _payroll_period_bounds(business_today(conn), pcfg["pay_cycle"])
            if start:
                try:
                    p_start = date.fromisoformat(start)
                except ValueError:
                    pass
            if end:
                try:
                    p_end = date.fromisoformat(end)
                except ValueError:
                    pass
            slip = _compute_period_payslips(conn, p_start, p_end, pcfg, only_staff_id=staff_id)[0]
            entries = conn.execute(
                "SELECT clock_in, clock_out, duration_minutes, hourly_rate_cents, gross_pay_cents "
                "FROM time_entries WHERE staff_id=? AND status='closed' "
                "AND substr(clock_in,1,10) >= ? AND substr(clock_in,1,10) <= ? ORDER BY id DESC LIMIT 50",
                (staff_id, p_start.isoformat(), p_end.isoformat()),
            ).fetchall()
            b = brand(conn)
            tc = tax_cfg(conn)
            cur = currency_for(conn)
        biz = escape(b.get("business_name") or tc.get("legal_name") or "Business")
        abn = escape(tc.get("business_number") or "")
        abn_lbl = escape(tc.get("business_number_label") or "ABN")
        accent = escape(b.get("accent") or b.get("colours", {}).get("blue") or "#0f172a")
        logo = b.get("logo") or ""
        logo_html = f'<img src="{escape(logo)}" alt="" style="height:40px;max-width:160px;object-fit:contain;margin-bottom:6px;">' if logo else ""
        fmt = lambda c: escape(documents.money(int(c or 0), cur))
        shift_rows = "".join(
            f"<tr><td>{escape(str(e['clock_in'])[:10])}</td><td>{escape(str(e['clock_in'])[11:16])} – {escape(str(e['clock_out'] or '')[11:16])}</td>"
            f"<td class='num'>{int(e['duration_minutes'] or 0)/60:.2f}h</td>"
            f"<td class='num'>{fmt(e['hourly_rate_cents'])}</td><td class='num'>{fmt(e['gross_pay_cents'])}</td></tr>"
            for e in entries
        ) or "<tr><td colspan='5' class='muted'>No completed shifts in this pay period.</td></tr>"
        full_name = escape(f"{worker['first_name']} {worker['last_name']}".strip())
        cycle_lbl = escape(pcfg["pay_cycle"].title())
        html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Payslip — {full_name}</title>
<style>
  body{{margin:0;padding:28px;background:#f8fafc;color:#0f172a;font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;font-size:13px}}
  .bar{{max-width:820px;margin:0 auto 12px;display:flex;justify-content:flex-end}}.btn{{padding:8px 14px;border-radius:8px;border:1px solid #cbd5e1;background:#fff;font-weight:600;cursor:pointer}}
  .sheet{{max-width:820px;margin:0 auto;background:#fff;border:1px solid #cbd5e1;border-radius:10px;padding:34px 38px;border-top:6px solid {accent}}}
  .top{{display:flex;justify-content:space-between;align-items:flex-start;padding-bottom:16px;border-bottom:1.5px solid #0f172a}}
  .top h1{{margin:0;font-size:20px}}.muted{{color:#64748b;font-size:12px;margin:2px 0 0}}
  .kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:20px 0}}.kpi{{padding:12px 14px;border:1px solid #e2e8f0;border-radius:8px;background:#f8fafc}}
  .kpi.dark{{background:#0f172a;color:#fff;border-color:#0f172a}}.kpi.dark span{{color:#94a3b8}}
  .kpi span{{display:block;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:#64748b}}.kpi strong{{display:block;margin-top:4px;font-size:18px;font-variant-numeric:tabular-nums}}
  h3{{margin:22px 0 6px;font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:#475569}}
  table{{width:100%;border-collapse:collapse;margin-top:6px}}th,td{{padding:9px 10px;border-bottom:1px solid #e2e8f0;text-align:left}}
  th{{background:#f1f5f9;font-size:10.5px;text-transform:uppercase;letter-spacing:.06em;border-top:1.5px solid #0f172a;border-bottom:1.5px solid #0f172a}}.num{{text-align:right;font-variant-numeric:tabular-nums;font-weight:600}}
  @media print{{body{{background:#fff;padding:0}}.bar{{display:none}}.sheet{{border:0;padding:0}}}}
</style></head><body>
<div class="bar"><button class="btn" onclick="window.print()">Print / Save PDF</button></div>
<article class="sheet">
  <header class="top">
    <div>{logo_html}<h1>{biz}</h1>{f'<p class="muted">{abn_lbl}: {abn}</p>' if abn else ''}</div>
    <div style="text-align:right"><strong style="font-size:20px;letter-spacing:-.02em">EMPLOYEE PAYSLIP ({cycle_lbl})</strong><p class="muted">{full_name} ({escape(worker['employee_code'] or '')}) · {escape(worker['job_title'] or worker['role'])}</p><p class="muted">Pay Period: {escape(p_start.isoformat())} to {escape(p_end.isoformat())}</p></div>
  </header>
  <section class="kpis">
    <div class="kpi"><span>Hours Worked</span><strong>{slip['worked_hours']:.2f}h</strong></div>
    <div class="kpi"><span>Paid Leave</span><strong>{slip['paid_leave_hours']:.2f}h</strong></div>
    <div class="kpi"><span>Super ({pcfg['super_rate_pct']:.1f}%)</span><strong>{fmt(slip['super_cents'])}</strong></div>
    <div class="kpi dark"><span>Gross Earnings</span><strong>{fmt(slip['gross_pay_cents'])}</strong></div>
  </section>
  <h3>Earnings &amp; Leave Summary</h3>
  <table><thead><tr><th>Item</th><th class="num">Units</th><th class="num">Rate</th><th class="num">Amount</th></tr></thead><tbody>
    <tr><td>Ordinary Hours Worked</td><td class="num">{slip['worked_hours']:.2f}h</td><td class="num">{fmt(slip['hourly_rate_cents'])}/h</td><td class="num">{fmt(slip['ordinary_pay_cents'])}</td></tr>
    <tr><td>Annual Leave (Paid)</td><td class="num">{slip['annual_leave_days']} day(s)</td><td class="num">{pcfg['standard_day_hours']:.1f}h/day</td><td class="num">{fmt(round(slip['annual_leave_days'] * pcfg['standard_day_hours'] * slip['hourly_rate_cents']))}</td></tr>
    <tr><td>Sick / Personal Leave (Paid)</td><td class="num">{slip['sick_leave_days'] + slip['personal_leave_days']} day(s)</td><td class="num">{pcfg['standard_day_hours']:.1f}h/day</td><td class="num">{fmt(round((slip['sick_leave_days'] + slip['personal_leave_days']) * pcfg['standard_day_hours'] * slip['hourly_rate_cents']))}</td></tr>
    <tr><td>Unpaid Time Off</td><td class="num">{slip['unpaid_leave_days']} day(s)</td><td class="num">—</td><td class="num">{fmt(0)}</td></tr>
  </tbody></table>
  <h3>Shifts Worked in Period</h3>
  <table><thead><tr><th>Date</th><th>Shift</th><th class="num">Hours</th><th class="num">Rate</th><th class="num">Gross</th></tr></thead><tbody>{shift_rows}</tbody></table>
</article></body></html>"""
        return HTMLResponse(html)

    @app.get("/api/business-emails")
    def business_emails(user: dict = Depends(management)):
        with database.session() as conn:
            sent = conn.execute(
                "SELECT id, to_address, subject, body, status, created_at, sent_at "
                "FROM outbound_messages WHERE channel='email' ORDER BY id DESC LIMIT 100"
            ).fetchall()
            inbox = conn.execute(
                "SELECT id, name, email, phone, message, status, created_at FROM enquiries ORDER BY id DESC LIMIT 100"
            ).fetchall()
        return {"sent": [dict(r) for r in sent], "inbox": [dict(r) for r in inbox]}

    @app.post("/api/business-emails", status_code=201)
    def send_business_email(payload: BusinessEmailIn, user: dict = Depends(management)):
        if "@" not in payload.to_address:
            raise HTTPException(400, "Valid recipient email is required.")
        with database.session() as conn:
            eid = conn.execute(
                "INSERT INTO outbound_messages(channel, kind, to_address, subject, body, status, scheduled_for, created_at) "
                "VALUES('email', 'business_email', ?, ?, ?, 'queued', ?, ?)",
                (payload.to_address, payload.subject, payload.body, now_iso(), now_iso()),
            ).lastrowid
            audit(conn, user["id"], "send_business_email", "outbound_message", eid, payload.to_address)
        return {"id": eid, "status": "queued"}

    @app.get("/legal/{doc}")
    def legal_page(doc: str):
        if doc not in {"terms", "privacy", "security"}:
            raise HTTPException(404, "Page not found.")
        from html import escape
        with database.session() as conn:
            b = brand(conn)
            tc = tax_cfg(conn)
        biz = escape(b.get("business_name") or tc.get("legal_name") or "Business")
        abn = escape(tc.get("business_number") or "")
        abn_lbl = escape(tc.get("business_number_label") or "ABN")
        email = escape((b.get("contact") or {}).get("email") or "support@example.com")
        addr = escape(tc.get("business_address") or (b.get("contact") or {}).get("address") or "")
        accent = escape(b.get("accent") or b.get("colours", {}).get("blue") or "#4f46e5")
        if doc == "terms":
            title = "Terms of Service"
            body = f"""
            <p class="notice"><strong>DRAFT TEMPLATE:</strong> Replace or have a qualified lawyer review these terms before going live.</p>
            <h2>1. Services &amp; Bookings</h2><p>Bookings made through {biz} are subject to availability and the cancellation and no-show policies displayed at the time of booking.</p>
            <h2>2. Pricing, Tax &amp; Payments</h2><p>All fees are displayed in the business's operating currency. Where applicable, tax ({escape(tc.get('tax_label') or 'Tax')}) is itemised on your tax invoice and receipt. Deposits are credited toward your final balance.</p>
            <h2>3. Cancellations, Rescheduling &amp; Refunds</h2><p>You may reschedule or cancel within the published notice window using your booking management link. Refunds and credit notes are issued to the original payment method or as store credit in accordance with consumer law.</p>
            <h2>4. Acceptable Use &amp; Account Security</h2><p>You are responsible for maintaining the confidentiality of your sign-in credentials and two-factor authentication codes. Notify {biz} immediately at {email} if you suspect unauthorised access.</p>
            <h2>5. Liability &amp; Governing Law</h2><p>Nothing in these terms limits any non-excludable consumer guarantees under applicable law. Contact {biz} at {email} for any dispute or support enquiry.</p>"""
        elif doc == "privacy":
            title = "Privacy Policy"
            body = f"""
            <p class="notice"><strong>DRAFT TEMPLATE:</strong> Review against your local privacy legislation (e.g. Australian Privacy Principles, GDPR, CCPA) before going live.</p>
            <h2>1. Information We Collect</h2><p>{biz} collects only the information needed to deliver services, manage bookings, issue invoices, and keep accounts secure: name, email, phone number, booking history, payment status (card numbers are never stored on this server), and optional intake/safety records.</p>
            <h2>2. How We Use Information</h2><p>We use your information to confirm appointments, send invoices and receipts, maintain workplace safety records, and comply with tax and accounting record-keeping obligations.</p>
            <h2>3. Storage &amp; Protection</h2><p>Sensitive fields are encrypted at rest, passwords use PBKDF2-SHA256 hashing, sessions use signed HttpOnly cookies, and every administrative or financial action is recorded in an immutable audit log.</p>
            <h2>4. Your Rights &amp; Contact</h2><p>You may request access to, correction of, or deletion of your personal data (subject to statutory tax retention laws) by emailing {email}.</p>"""
        else:
            title = "Security & Data Protection"
            body = f"""
            <h2>1. Account &amp; Session Security</h2><p>{biz} protects accounts with strong PBKDF2-SHA256 password hashing (600,000 iterations), TOTP two-factor authentication (2FA), WebAuthn/Passkey support, signed HttpOnly SameSite cookies, CSRF token protection, and per-device session management with 1-click sign-out-everywhere.</p>
            <h2>2. Financial Integrity</h2><p>Invoices, receipts, credit notes, expenses, and owner treasury movements are never hard-deleted — corrections use soft-voiding and numbered adjustment notes logged permanently in the audit trail.</p>
            <h2>3. Transport &amp; Headers</h2><p>Strict Content Security Policy (CSP), X-Frame-Options, Referrer-Policy, rate limiting on authentication and public forms, and automated encrypted database backup support are built in.</p>
            <h2>4. Reporting a Security Issue</h2><p>If you discover a security concern or suspect unauthorised access, contact {biz} immediately at {email}.</p>"""
        html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} — {biz}</title>
<style>
  body{{margin:0;padding:32px 16px;background:#f8fafc;color:#0f172a;font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;line-height:1.65}}
  .wrap{{max-width:760px;margin:0 auto;background:#fff;border:1px solid #e2e8f0;border-radius:14px;padding:36px 40px;border-top:5px solid {accent};box-shadow:0 4px 20px rgba(15,23,42,.05)}}
  .top{{display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:12px;padding-bottom:16px;border-bottom:1px solid #e2e8f0;margin-bottom:20px}}
  h1{{margin:0;font-size:24px;letter-spacing:-.02em}}h2{{font-size:16px;margin:22px 0 8px;color:#0f172a}}p{{margin:0 0 12px;color:#334155}}
  .notice{{padding:12px 14px;border-radius:8px;background:#fffbeb;border:1px solid #fde68a;color:#92400e;font-size:13px}}
  .meta{{font-size:12.5px;color:#64748b}}a{{color:{accent};font-weight:600;text-decoration:none}}
  .foot{{margin-top:28px;padding-top:16px;border-top:1px solid #e2e8f0;display:flex;justify-content:space-between;flex-wrap:wrap;gap:12px;font-size:12.5px;color:#64748b}}
</style></head><body><article class="wrap">
  <header class="top"><div><h1>{title}</h1><p class="meta">{biz}{f' · {abn_lbl}: {abn}' if abn else ''}{f' · {addr}' if addr else ''}</p></div><a href="/">← Back to portal</a></header>
  {body}
  <footer class="foot"><span><a href="/legal/terms">Terms of Service</a> · <a href="/legal/privacy">Privacy Policy</a> · <a href="/legal/security">Security</a></span><span>Contact: {email}</span></footer>
</article></body></html>"""
        return HTMLResponse(html)

    @app.post("/api/attendance")
    def mark_attendance(payload: AttendanceIn, user: dict = Depends(staff_or_management)):
        with database.session() as conn:
            enrolment = conn.execute(
                """SELECT e.id, e.class_id, c.instructor_id FROM enrolments e JOIN classes c ON c.id=e.class_id
                   WHERE e.id=? AND e.status='confirmed'""",
                (payload.enrolment_id,),
            ).fetchone()
            if not enrolment:
                raise HTTPException(404, t("error.enrolmentMissing"))
            if user["role"] == "staff" and enrolment["instructor_id"] != user["id"]:
                raise HTTPException(404, t("error.enrolmentMissing"))
            conn.execute(
                """INSERT INTO attendance(enrolment_id,occurrence_date,status,recorded_by,recorded_at) VALUES(?,?,?,?,?)
                   ON CONFLICT(enrolment_id, occurrence_date) DO UPDATE SET status=excluded.status, recorded_by=excluded.recorded_by, recorded_at=excluded.recorded_at""",
                (payload.enrolment_id, payload.occurrence_date, payload.status, user["id"], now_iso()),
            )
            counts = {name: 0 for name in ("present", "late", "absent", "excused")}
            for row in conn.execute(
                """SELECT a.status, COUNT(*) AS n FROM attendance a JOIN enrolments e ON e.id=a.enrolment_id
                   WHERE e.class_id=? AND a.occurrence_date=? GROUP BY a.status""",
                (enrolment["class_id"], payload.occurrence_date),
            ).fetchall():
                counts[row["status"]] = row["n"]
            conn.execute(
                """INSERT INTO lesson_logs(class_id,occurrence_date,instructor_id,present,late,absent,excused,updated_at)
                   VALUES(?,?,?,?,?,?,?,?)
                   ON CONFLICT(class_id, occurrence_date) DO UPDATE SET
                     present=excluded.present, late=excluded.late, absent=excluded.absent, excused=excluded.excused, updated_at=excluded.updated_at""",
                (enrolment["class_id"], payload.occurrence_date, enrolment["instructor_id"], counts["present"], counts["late"],
                 counts["absent"], counts["excused"], now_iso()),
            )
            attendance_row = conn.execute(
                "SELECT id FROM attendance WHERE enrolment_id=? AND occurrence_date=?",
                (payload.enrolment_id, payload.occurrence_date),
            ).fetchone()
            credit_state = credit_service.apply_attendance(
                conn, enrolment_id=payload.enrolment_id, attendance_id=attendance_row["id"],
                status=payload.status, actor_id=user["id"],
            )
            audit(conn, user["id"], "mark_attendance", "enrolment", payload.enrolment_id, payload.status)
        return {"ok": True, "counts": counts, "credits": credit_state}

    @app.get("/api/lesson-log")
    def lesson_log(user: dict = Depends(staff_or_management)):
        with database.session() as conn:
            if user["role"] == "staff":
                rows = conn.execute(
                    """SELECT l.*, c.title FROM lesson_logs l JOIN classes c ON c.id=l.class_id
                       WHERE l.instructor_id=? OR c.instructor_id=? ORDER BY l.occurrence_date DESC""",
                    (user["id"], user["id"]),
                ).fetchall()
            else:
                rows = conn.execute("SELECT l.*, c.title FROM lesson_logs l JOIN classes c ON c.id=l.class_id ORDER BY l.occurrence_date DESC").fetchall()
        return {"entries": rows}

    @app.get("/api/participants/{participant_id}/notes")
    def list_notes(participant_id: int, user: dict = Depends(staff_or_management)):
        with database.session() as conn:
            if not visible_participant(conn, user, participant_id):
                raise HTTPException(404, t("error.personMissing"))
            rows = conn.execute(
                """SELECT n.id, n.note, n.flagged, n.created_at, u.first_name AS author_first, u.last_name AS author_last
                   FROM care_notes n JOIN users u ON u.id=n.author_id
                   WHERE n.participant_id=? AND n.archived_at IS NULL ORDER BY n.flagged DESC, n.id DESC""",
                (participant_id,),
            ).fetchall()
        for row in rows:
            row["note"] = unseal(row["note"])
        return {"notes": rows, "visibility": "Staff and management only."}

    @app.post("/api/participants/{participant_id}/notes")
    def add_note(participant_id: int, payload: NoteIn, user: dict = Depends(staff_or_management)):
        with database.session() as conn:
            if not visible_participant(conn, user, participant_id):
                raise HTTPException(404, t("error.personMissing"))
            ident = conn.execute(
                "INSERT INTO care_notes(participant_id,author_id,note,flagged,created_at) VALUES(?,?,?,?,?)",
                (participant_id, user["id"], seal(payload.note), 1 if payload.flagged else 0, now_iso()),
            ).lastrowid
            audit(conn, user["id"], "add_care_note", "participant", participant_id)
        return {"id": ident}

    @app.get("/api/notices")
    def list_notices(user: dict = Depends(session_user)):
        with database.session() as conn:
            if user["role"] in MANAGEMENT:
                rows = conn.execute("SELECT * FROM notices ORDER BY id DESC").fetchall()
            elif user["role"] == "staff":
                rows = conn.execute("SELECT * FROM notices WHERE status='published' AND audience IN ('staff','all') ORDER BY id DESC").fetchall()
            else:
                rows = conn.execute("SELECT * FROM notices WHERE status='published' AND audience IN ('families','all') ORDER BY id DESC").fetchall()
        return {"notices": rows}

    @app.post("/api/notices")
    def create_notice(payload: NoticeIn, user: dict = Depends(management)):
        status = "published" if payload.channel == "in_app" else "held"
        with database.session() as conn:
            ident = conn.execute(
                "INSERT INTO notices(audience,title,body,channel,status,created_by,created_at) VALUES(?,?,?,?,?,?,?)",
                (payload.audience, payload.title, payload.body, payload.channel, status, user["id"], now_iso()),
            ).lastrowid
            audit(conn, user["id"], "create_notice", "notice", ident, payload.channel)
        return {"id": ident, "status": status}

    @app.post("/api/notices/{notice_id}/approve")
    def approve_notice(notice_id: int, user: dict = Depends(management)):
        with database.session() as conn:
            row = conn.execute("SELECT * FROM notices WHERE id=?", (notice_id,)).fetchone()
            if not row:
                raise HTTPException(404, t("error.noticeMissing"))
            if row["channel"] != "email" or row["status"] != "held":
                raise HTTPException(409, t("error.noticeApprove"))
            conn.execute("UPDATE notices SET status='queued' WHERE id=?", (notice_id,))
            audit(conn, user["id"], "approve_notice", "notice", notice_id)
        return {"id": notice_id, "status": "queued", "delivery": t("mail.noticeHeld")}

    @app.get("/api/messages")
    def list_messages(user: dict = Depends(session_user)):
        with database.session() as conn:
            if user["role"] == "family":
                rows = conn.execute(
                    """SELECT m.* FROM messages m LEFT JOIN participants p ON p.id=m.participant_id
                       WHERE m.author_id=? OR p.family_id=? ORDER BY m.id""",
                    (user["id"], user["id"]),
                ).fetchall()
            elif user["role"] == "staff":
                rows = conn.execute(
                    """SELECT DISTINCT m.* FROM messages m
                       LEFT JOIN participants p ON p.id=m.participant_id
                       LEFT JOIN enrolments e ON e.participant_id=p.id AND e.status='confirmed'
                       LEFT JOIN classes c ON c.id=e.class_id
                       WHERE m.author_id=? OR c.instructor_id=? ORDER BY m.id""",
                    (user["id"], user["id"]),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM messages ORDER BY id").fetchall()
        return {"messages": rows}

    @app.post("/api/messages")
    def post_message(payload: MessageIn, user: dict = Depends(session_user)):
        with database.session() as conn:
            if payload.participant_id is not None and not visible_participant(conn, user, payload.participant_id):
                raise HTTPException(404, t("error.personMissing"))
            ident = conn.execute(
                "INSERT INTO messages(participant_id,author_id,body,created_at) VALUES(?,?,?,?)",
                (payload.participant_id, user["id"], payload.body, now_iso()),
            ).lastrowid
            audit(conn, user["id"], "post_message", "message", ident)
        return {"id": ident}

    def stored_settings(conn) -> dict:
        return {row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM portal_settings").fetchall()}

    def tax_cfg(conn) -> dict:
        region = region_settings(conn)
        return tax_service.read_settings(stored_settings(conn), region["country"], region["tax_label"])

    def business_today(conn):
        zone = booking_service.zone_for(region_settings(conn)["time_zone"])
        return datetime.now(zone).date()

    def demo_money() -> None:
        def issue(conn, family_id, lines, on):
            owner_id = conn.execute("SELECT id FROM users WHERE role='owner' ORDER BY id LIMIT 1").fetchone()["id"]
            created = invoicing.create_invoice(conn, family_id=family_id, lines=lines, notes="", kind="invoice", booking_id=None,
                                               actor_id=owner_id, cfg=tax_cfg(conn))
            invoicing.approve(conn, created["id"], actor_id=owner_id, cfg=tax_cfg(conn),
                              seller={"business_name": brand(conn)["business_name"]}, today=on)
            conn.execute("UPDATE invoices SET created_at=?, approved_at=? WHERE id=?", (f"{on.isoformat()}T09:00:00Z", f"{on.isoformat()}T09:05:00Z", created["id"]))
            return created["id"]

        def pay(conn, invoice_id, cents, method, on):
            owner_id = conn.execute("SELECT id FROM users WHERE role='owner' ORDER BY id LIMIT 1").fetchone()["id"]
            if cents is None:
                cents = int(conn.execute("SELECT amount_cents FROM invoices WHERE id=?", (invoice_id,)).fetchone()["amount_cents"])
            invoicing.record_payment(conn, invoice_id, amount_cents=cents, method=method, kind="payment", reference="",
                                     received_on=on.isoformat(), actor_id=owner_id, cfg=tax_cfg(conn), today=on)

        with database.session() as conn:
            today = business_today(conn)
        seed_money(database, settings, today=today, issue=issue, pay=pay)

    app.state.seed_money = demo_money

    def brand(conn) -> dict:
        # One source of truth for the business's look and legal details (see app/brandkit/core.py).
        return brand_core.resolve(stored_settings(conn), settings)

    def currency_for(conn) -> str:
        return region_settings(conn)["currency"]

    def invoice_email(conn, invoice: dict, *, kind: str) -> str:
        buyer = invoice.get("buyer") or {}
        if not buyer.get("email"):
            return ""
        currency = currency_for(conn)
        cfg = tax_cfg(conn)
        business = brand(conn)["business_name"]
        lines = [
            t("mail.body.invoice", business=business, number=invoice.get("number") or "",
              total=documents.money(invoice["balance_cents"] or invoice["amount_cents"], currency), due=invoice.get("due_date") or ""),
        ]
        if kind == "invoice_overdue":
            lines.insert(0, t("mail.body.overdue", number=invoice.get("number") or ""))
        if settings.public_url:
            lines.append(t("mail.body.invoiceLink", url=f"{settings.public_url}/invoices/{invoice['id']}/print"))
        if cfg["bank_details"]:
            lines.append(cfg["bank_details"])
        if invoice.get("payment_url"):
            lines.append(t("mail.body.link", url=invoice["payment_url"]))
        lines.append(t("invoice.reference", number=invoice.get("number") or ""))
        mailer_service.enqueue(
            conn, channel="email", kind=kind, to_address=buyer["email"],
            subject=t(f"mail.subject.{kind}", number=invoice.get("number") or "", business=business),
            body="\n".join(lines), booking_id=None, scheduled_for=now_iso(),
        )
        return buyer["email"]

    def receipt_email(conn, invoice_id: int, result: dict) -> str:
        row = conn.execute(
            "SELECT i.number, u.email FROM invoices i JOIN users u ON u.id=i.family_id WHERE i.id=?", (invoice_id,)
        ).fetchone()
        if not row or not row.get("email"):
            return ""
        payment = conn.execute("SELECT amount_cents FROM payments WHERE id=?", (result["id"],)).fetchone()
        business = brand(conn)["business_name"]
        lines = [t("mail.body.receipt", business=business, amount=documents.money(payment["amount_cents"], currency_for(conn)),
                   number=row["number"] or "", receipt=result["receipt_number"])]
        if result.get("balance_cents"):
            lines.append(t("mail.body.balance", amount=documents.money(result["balance_cents"], currency_for(conn))))
        if settings.public_url:
            lines.append(t("mail.body.receiptLink", url=f"{settings.public_url}/receipts/{result['id']}/print"))
        mailer_service.enqueue(conn, channel="email", kind="receipt", to_address=row["email"],
                               subject=t("mail.subject.receipt", number=result["receipt_number"], business=business),
                               body="\n".join(lines), booking_id=None, scheduled_for=now_iso())
        return row["email"]

    def own_invoice(conn, user: dict, invoice_id: int) -> dict:
        today = business_today(conn)
        item = invoicing.detail(conn, invoice_id, today)
        if user["role"] == "staff":
            raise HTTPException(403, t("error.invoicesLimited"))
        if user["role"] == "family" and (item["family_id"] != user["id"] or item["status"] == "draft"):
            raise HTTPException(404, t("error.invoiceMissing"))
        pay = conn.execute("SELECT payment_url, payment_note FROM invoice_payments WHERE invoice_id=?", (invoice_id,)).fetchone()
        show_pay = settings.payments_enabled or bool(getattr(getattr(app.state, "stripe", None), "enabled", False))
        item["payment_url"] = pay["payment_url"] if pay and show_pay else ""
        item["payment_note"] = pay["payment_note"] if pay and show_pay else ""
        return item

    @app.get("/api/invoices")
    def list_invoices(
        status: str = "",
        q: str = "",
        page: int = 0,
        page_size: int = 50,
        user: dict = Depends(session_user),
    ):
        if user["role"] == "staff":
            raise HTTPException(403, t("error.invoicesLimited"))
        with database.session() as conn:
            today = business_today(conn)
            rows = invoicing.list_invoices(conn, family_id=user["id"] if user["role"] == "family" else None, today=today)
            if not settings.payments_enabled:
                for row in rows:
                    row["payment_url"] = ""
                    row["payment_note"] = ""
            if user["role"] == "family":
                keep = ("id", "number", "description", "amount_cents", "status", "created_at", "sent_at", "issue_date", "due_date",
                        "payment_url", "payment_note", "paid_cents", "balance_cents", "payment_status", "tax_cents", "kind", "currency")
                rows = [{key: row.get(key) for key in keep} for row in rows]
            if status.strip():
                st = status.strip().lower()
                rows = [r for r in rows if (r.get("payment_status") or r.get("status") or "").lower() == st]
            if q.strip():
                needle = q.strip().lower()
                rows = [
                    r for r in rows
                    if needle in f"{r.get('number') or ''} {r.get('description') or ''} {r.get('client_first_name') or ''} {r.get('client_last_name') or ''}".lower()
                ]
            total = len(rows)
            clean_size = max(1, min(200, page_size))
            if page >= 1:
                off = (page - 1) * clean_size
                rows = rows[off:off + clean_size]
            currency = currency_for(conn)
            summary = invoicing.money_summary(conn, today) if user["role"] in MANAGEMENT else None
        return {
            "invoices": rows,
            "total": total,
            "page": max(1, page) if page >= 1 else 1,
            "page_size": clean_size if page >= 1 else max(total, 1),
            "currency": currency,
            "payments_enabled": settings.payments_enabled,
            "summary": summary,
        }

    @app.get("/api/invoices/{invoice_id}")
    def get_invoice(invoice_id: int, user: dict = Depends(session_user)):
        def run():
            with database.session() as conn:
                return own_invoice(conn, user, invoice_id)
        return http_call(run)

    @app.post("/api/invoices")
    def create_invoice(payload: InvoiceIn, request: Request, user: dict = Depends(management)):
        lines = [line.model_dump() for line in payload.lines]
        if not lines:
            if not payload.description or not payload.amount_cents:
                raise HTTPException(400, t("error.lineNeeded"))
            lines = [{"description": payload.description, "quantity": 1, "unit_cents": payload.amount_cents, "taxable": True}]

        def run():
            with database.session() as conn:
                return idempotency_service.run_mutating(
                    conn,
                    request=request,
                    actor_id=user["id"],
                    payload=payload.model_dump(),
                    fn=lambda: _do_create_invoice(conn, payload, lines, user["id"]),
                )
        return http_call(run)

    def _do_create_invoice(conn, payload: InvoiceIn, lines: list[dict], actor_id: int) -> dict:
        created = invoicing.create_invoice(
            conn, family_id=payload.family_id, lines=lines, notes=payload.notes, kind="invoice",
            booking_id=payload.booking_id, actor_id=actor_id, cfg=tax_cfg(conn),
            due_date=payload.due_date,
        )
        audit(conn, actor_id, "draft_invoice", "invoice", created["id"])
        return created

    @app.post("/api/invoices/{invoice_id}/approve")
    def approve_invoice(invoice_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                result = invoicing.approve(conn, invoice_id, actor_id=user["id"], cfg=tax_cfg(conn),
                                           seller={"business_name": brand(conn)["business_name"]}, today=business_today(conn))
                for hook in getattr(app.state, "invoice_approved_hooks", []):
                    hook(conn, invoice_id)
                audit(conn, user["id"], "approve_invoice", "invoice", invoice_id, result["number"])
                return result
        return http_call(run)

    @app.post("/api/invoices/{invoice_id}/send")
    def send_invoice(invoice_id: int, user: dict = Depends(management)):
        with database.session() as conn:
            row = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
            if not row:
                raise HTTPException(404, t("error.invoiceMissing"))
            if row["status"] not in ("approved", "issued") or row.get("voided_at"):
                raise HTTPException(409, t("error.invoiceApproveFirst"))
            item = own_invoice(conn, user, invoice_id)
            family = conn.execute("SELECT id, email, first_name, last_name FROM users WHERE id=?", (row["family_id"],)).fetchone()
            try:
                pushed = app.state.xero.push_approved_invoice({**dict(row), **item}, dict(family))
            except (XeroNotConfigured, XeroError):
                pushed = {"provider": "native", "provider_id": row.get("number") or f"INV-{invoice_id}", "provider_status": "issued"}
            conn.execute(
                "UPDATE invoices SET status='issued', sent_at=?, provider=?, provider_id=?, provider_contact_id=? WHERE id=?",
                (now_iso(), pushed["provider"], pushed["provider_id"], pushed.get("contact_id"), invoice_id),
            )
            emailed = invoice_email(conn, item, kind="invoice")
            delivery = deliver_due(conn)
            audit(conn, user["id"], "send_invoice", "invoice", invoice_id, pushed["provider_status"])
        return {"id": invoice_id, "status": "issued", "emailed_to": emailed, "delivery": delivery["delivery"],
                **{key: pushed[key] for key in ("provider", "provider_id", "provider_status")}}

    @app.post("/api/invoices/{invoice_id}/void")
    def void_invoice(invoice_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                result = invoicing.void_invoice(conn, invoice_id)
                audit(conn, user["id"], "void_invoice", "invoice", invoice_id)
                return result
        return http_call(run)

    @app.post("/api/invoices/{invoice_id}/duplicate", status_code=201)
    def duplicate_invoice(invoice_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                created = invoicing.duplicate_invoice(conn, invoice_id, actor_id=user["id"], cfg=tax_cfg(conn))
                audit(conn, user["id"], "duplicate_invoice", "invoice", created["id"], f"from#{invoice_id}")
                return created
        return http_call(run)

    @app.post("/api/invoices/{invoice_id}/payments")
    def add_payment(invoice_id: int, payload: PaymentIn, request: Request, user: dict = Depends(management)):
        def _exec(conn):
            result = invoicing.record_payment(
                conn, invoice_id, amount_cents=payload.amount_cents, method=payload.method, kind=payload.kind,
                reference=payload.reference, received_on=payload.received_on, actor_id=user["id"],
                cfg=tax_cfg(conn), today=business_today(conn),
            )
            audit(conn, user["id"], "record_payment", "invoice", invoice_id, f"{payload.kind} {payload.method} {payload.amount_cents}")
            if payload.kind == "payment":
                receipt_email(conn, invoice_id, result)
            return result

        def run():
            with database.session() as conn:
                return idempotency_service.run_mutating(
                    conn,
                    request=request,
                    actor_id=user["id"],
                    payload={"invoice_id": invoice_id, **payload.model_dump()},
                    fn=lambda: _exec(conn),
                )
        return http_call(run)

    @app.post("/api/payments/{payment_id}/void")
    def void_payment(payment_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                result = invoicing.void_payment(conn, payment_id)
                audit(conn, user["id"], "void_payment", "payment", payment_id)
                return result
        return http_call(run)

    @app.get("/api/payments")
    def list_payments(kind: str = "", q: str = "", page: int = 0, page_size: int = 50, user: dict = Depends(management)):
        with database.session() as conn:
            rows = conn.execute(
                """SELECT p.*, i.number AS invoice_number, u.first_name, u.last_name FROM payments p
                   LEFT JOIN invoices i ON i.id=p.invoice_id LEFT JOIN users u ON u.id=p.family_id
                   ORDER BY p.id DESC LIMIT 500"""
            ).fetchall()
        items = [dict(r) for r in rows]
        if kind.strip():
            items = [r for r in items if (r.get("kind") or "").lower() == kind.strip().lower()]
        if q.strip():
            needle = q.strip().lower()
            items = [
                r for r in items
                if needle in f"{r.get('receipt_number') or ''} {r.get('invoice_number') or ''} {r.get('reference') or ''} {r.get('first_name') or ''} {r.get('last_name') or ''}".lower()
            ]
        total = len(items)
        clean_size = max(1, min(200, page_size))
        if page >= 1:
            off = (page - 1) * clean_size
            items = items[off:off + clean_size]
        return {"payments": items, "total": total, "page": max(1, page) if page >= 1 else 1, "page_size": clean_size if page >= 1 else max(total, 1)}

    def _doc_brand(conn, layout: str = "") -> dict:
        kit = dict(brand(conn))
        if layout and layout in documents.VALID_LAYOUTS:
            kit["layout"] = layout
        return kit

    @app.get("/invoices/{invoice_id}/print", response_class=HTMLResponse)
    def print_invoice(invoice_id: int, layout: str = "", user: dict = Depends(session_user)):
        def run():
            with database.session() as conn:
                item = own_invoice(conn, user, invoice_id)
                manage = user["role"] in MANAGEMENT
                return documents.invoice_html(item, currency=currency_for(conn), brand=_doc_brand(conn, layout), cfg=tax_cfg(conn),
                                              manage=manage, csrf=user["csrf_token"] if manage else "")
        return HTMLResponse(http_call(run), headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})

    @app.get("/receipts/{payment_id}/print", response_class=HTMLResponse)
    def print_receipt(payment_id: int, layout: str = "", user: dict = Depends(session_user)):
        def run():
            with database.session() as conn:
                payment = conn.execute("SELECT * FROM payments WHERE id=?", (payment_id,)).fetchone()
                if not payment or user["role"] == "staff" or (user["role"] == "family" and payment["family_id"] != user["id"]):
                    raise PortalError(404, t("error.paymentMissing"))
                invoice = own_invoice(conn, user, payment["invoice_id"]) if payment["invoice_id"] else None
                buyer = conn.execute("SELECT first_name, last_name, email FROM users WHERE id=?", (payment["family_id"],)).fetchone() if payment["family_id"] else None
                return documents.receipt_html(payment, invoice, currency=currency_for(conn), brand=_doc_brand(conn, layout), cfg=tax_cfg(conn), buyer=buyer or {})
        return HTMLResponse(http_call(run), headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})

    def refund_followups(conn, user: dict, refund_id: int) -> dict:
        """After a credit note is issued: email the client and draft it in Xero when connected."""
        item = refund_service.get(conn, refund_id)
        extra = {"emailed_to": "", "xero": "not_configured"}
        if item.get("email"):
            currency = currency_for(conn)
            business = brand(conn)["business_name"]
            method = t("status." + item["method"])
            lines = [t("mail.body.refund", business=business, number=item["number"], invoice=item["invoice_number"],
                       amount=documents.money(item["amount_cents"], currency), method=method)]
            if settings.public_url:
                lines.append(t("mail.body.creditLink", url=f"{settings.public_url}/credit-notes/{refund_id}/print"))
            mailer_service.enqueue(conn, channel="email", kind="refund", to_address=item["email"],
                                   subject=t("mail.subject.refund", number=item["number"], business=business),
                                   body="\n".join(lines), booking_id=None, scheduled_for=now_iso())
            extra["emailed_to"] = item["email"]
            deliver_due(conn)
        if app.state.xero.enabled:
            try:
                invoice = own_invoice(conn, user, item["invoice_id"])
                pushed = app.state.xero.push_credit_note(item, invoice, invoice["buyer"])
                conn.execute("UPDATE refunds SET provider_id=? WHERE id=?", (pushed.get("provider_id"), refund_id))
                extra["xero"] = pushed.get("provider_status", "drafted")
            except (XeroNotConfigured, XeroError) as exc:
                extra["xero"] = str(exc)[:200]
        return extra

    @app.get("/api/refunds")
    def list_refunds(status: str = "", user: dict = Depends(session_user)):
        if user["role"] == "staff":
            raise HTTPException(403, t("error.invoicesLimited"))
        with database.session() as conn:
            family = user["id"] if user["role"] == "family" else None
            rows = refund_service.list_refunds(conn, family_id=family, status=status)
            out = {"refunds": rows, "currency": currency_for(conn)}
            if family is None:
                out["summary"] = refund_service.summary(conn, business_today(conn))
            else:
                for row in rows:
                    for key in ("notes", "requested_by", "decided_by", "provider_id", "pack_id"):
                        row.pop(key, None)
        return out

    @app.get("/api/refunds/{refund_id}")
    def get_refund(refund_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return refund_service.get(conn, refund_id)
        return http_call(run)

    @app.post("/api/refunds")
    def create_refund(payload: RefundIn, request: Request, user: dict = Depends(management)):
        def _exec(conn):
            result = refund_service.create(
                conn, actor_id=user["id"], invoice_id=payload.invoice_id, kind=payload.kind, reason=payload.reason,
                method=payload.method, amount_cents=payload.amount_cents,
                lines=[line.model_dump() for line in payload.lines] or None, notes=payload.notes,
                items_returned=payload.items_returned, item_condition=payload.item_condition, restock=payload.restock,
                pack_id=payload.pack_id, pack_sessions=payload.pack_sessions, issue=payload.issue,
                cfg=tax_cfg(conn), today=business_today(conn),
            )
            audit(conn, user["id"], "create_refund", "refund", result["id"],
                  f"{payload.kind} {payload.method} {result.get('amount_cents', '')} {result.get('number', '')}".strip())
            if result["status"] == "refunded":
                result.update(refund_followups(conn, user, result["id"]))
            return result

        def run():
            with database.session() as conn:
                return idempotency_service.run_mutating(
                    conn,
                    request=request,
                    actor_id=user["id"],
                    payload=payload.model_dump(),
                    fn=lambda: _exec(conn),
                )
        return http_call(run)

    @app.post("/api/refunds/request")
    def request_refund(payload: RefundRequestIn, user: dict = Depends(session_user)):
        if user["role"] != "family":
            raise HTTPException(403, t("error.refundClientsOnly"))

        def run():
            with database.session() as conn:
                result = refund_service.request_refund(
                    conn, user=user, invoice_id=payload.invoice_id, kind=payload.kind, reason=payload.reason,
                    amount_cents=payload.amount_cents, note=payload.note, items_returned=payload.items_returned,
                )
                audit(conn, user["id"], "request_refund", "refund", result["id"], payload.reason)
                return result
        return http_call(run)

    @app.post("/api/refunds/{refund_id}/approve")
    def approve_refund(refund_id: int, payload: RefundDecisionIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                result = refund_service.approve(
                    conn, refund_id, actor_id=user["id"], method=payload.method, amount_cents=payload.amount_cents,
                    notes=payload.notes, issue=payload.issue, cfg=tax_cfg(conn), today=business_today(conn),
                    item_condition=payload.item_condition, restock=payload.restock, pack_id=payload.pack_id,
                    pack_sessions=payload.pack_sessions,
                )
                audit(conn, user["id"], "approve_refund", "refund", refund_id, result.get("number", ""))
                if result["status"] == "refunded":
                    result.update(refund_followups(conn, user, refund_id))
                return result
        return http_call(run)

    @app.post("/api/refunds/{refund_id}/issue")
    def issue_refund(refund_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                result = refund_service.issue_credit(conn, refund_id, actor_id=user["id"], cfg=tax_cfg(conn), today=business_today(conn))
                audit(conn, user["id"], "issue_credit_note", "refund", refund_id, result["number"])
                result.update(refund_followups(conn, user, refund_id))
                return result
        return http_call(run)

    @app.post("/api/refunds/{refund_id}/decline")
    def decline_refund(refund_id: int, payload: RefundDecisionIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                result = refund_service.decline(conn, refund_id, actor_id=user["id"], notes=payload.notes)
                audit(conn, user["id"], "decline_refund", "refund", refund_id)
                return result
        return http_call(run)

    @app.get("/credit-notes/{refund_id}/print", response_class=HTMLResponse)
    def print_credit_note(refund_id: int, layout: str = "", user: dict = Depends(session_user)):
        def run():
            with database.session() as conn:
                item = refund_service.get(conn, refund_id)
                if user["role"] == "staff" or (user["role"] == "family" and item["family_id"] != user["id"]) or item["status"] != "refunded":
                    raise PortalError(404, t("error.refundMissing"))
                invoice = own_invoice(conn, {**user, "role": "owner"} if user["role"] != "family" else user, item["invoice_id"])
                return documents.credit_note_html(item, invoice, currency=currency_for(conn), brand=_doc_brand(conn, layout), cfg=tax_cfg(conn))
        return HTMLResponse(http_call(run), headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})

    @app.get("/returns/{refund_id}/print", response_class=HTMLResponse)
    def print_return_slip(refund_id: int, layout: str = "", user: dict = Depends(session_user)):
        def run():
            with database.session() as conn:
                item = refund_service.get(conn, refund_id)
                if user["role"] == "staff" or (user["role"] == "family" and item["family_id"] != user["id"]):
                    raise PortalError(404, t("error.refundMissing"))
                invoice = own_invoice(conn, {**user, "role": "owner"} if user["role"] != "family" else user, item["invoice_id"])
                return documents.return_slip_html(item, invoice, currency=currency_for(conn), brand=_doc_brand(conn, layout), cfg=tax_cfg(conn))
        return HTMLResponse(http_call(run), headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})

    @app.get("/api/clients")
    def list_clients(user: dict = Depends(management)):
        with database.session() as conn:
            return {"clients": invoicing.client_balances(conn, business_today(conn)), "currency": currency_for(conn)}

    @app.get("/api/tax-settings")
    def get_tax_settings(user: dict = Depends(management)):
        with database.session() as conn:
            cfg = tax_cfg(conn)
        cfg.pop("preset", None)
        cfg["abn_valid"] = tax_service.abn_valid(cfg["business_number"]) if cfg["country"] == "AU" and cfg["business_number"] else None
        return cfg

    @app.put("/api/tax-settings")
    def put_tax_settings(payload: TaxSettingsIn, user: dict = Depends(management)):
        data = payload.model_dump()
        for key in ("invoice_footer", "legal_name", "business_address"):
            reject_card_material(data[key])
        if data["review_link"] and not data["review_link"].startswith("https://"):
            raise HTTPException(400, t("error.reviewHttps"))
        with database.session() as conn:
            country = region_settings(conn)["country"]
            if country == "AU" and data["business_number"] and not tax_service.abn_valid(data["business_number"]):
                raise HTTPException(400, t("error.abnInvalid"))
            if data["tax_registered"] and country == "AU" and not data["business_number"]:
                raise HTTPException(400, t("error.abnNeeded"))
            for key, value in data.items():
                if isinstance(value, bool):
                    value = "true" if value else "false"
                save_setting(conn, key, str(value))
            audit(conn, user["id"], "update_tax_settings", "portal", country)
        return {"ok": True}

    @app.get("/api/messaging")
    def messaging_status(user: dict = Depends(management)):
        with database.session() as conn:
            return messaging.status(conn, settings, app.state.sms_transport)

    @app.post("/api/messaging/test")
    def messaging_test(payload: TestMessageIn, user: dict = Depends(management)):
        with database.session() as conn:
            account = conn.execute("SELECT email, phone FROM users WHERE id=?", (user["id"],)).fetchone()
            target = payload.to or (account["email"] if payload.channel == "email" else account["phone"])
            if not target:
                raise HTTPException(400, t("error.testTarget"))
            business = brand(conn)["business_name"]
            mailer_service.enqueue(
                conn, channel=payload.channel, kind="test", to_address=target,
                subject=t("mail.subject.test", business=business), body=t("mail.body.test", business=business),
                booking_id=None, scheduled_for=now_iso(),
            )
            delivery = deliver_due(conn)
            audit(conn, user["id"], "test_message", "outbound", None, payload.channel)
        return delivery

    @app.get("/api/export/csv")
    def export_csv(user: dict = Depends(session_user)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        with database.session() as conn:
            data = exporter.csv_zip(conn, unseal)
            audit(conn, user["id"], "export_csv", "portal", None)
        name = f"portal-export-{datetime.now(timezone.utc).strftime('%Y%m%d')}.zip"
        return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/backups")
    def backups_status(user: dict = Depends(session_user)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        rows = backup_service.list_backups(settings)
        with database.session() as conn:
            ver_row = conn.execute("SELECT value FROM portal_settings WHERE key='last_backup_verified_at'").fetchone()
            ver_detail = conn.execute("SELECT value FROM portal_settings WHERE key='last_backup_verified_detail'").fetchone()
        return {
            "latest": rows[0] if rows else None,
            "backups": rows[:20],
            "count": len(rows),
            "keep": backup_service.keep_count(),
            "backend": database.backend,
            "last_verified_at": ver_row["value"] if ver_row else "",
            "last_verified_detail": json.loads(ver_detail["value"]) if ver_detail and ver_detail["value"] else None,
        }

    @app.post("/api/backups/run")
    def backups_run(user: dict = Depends(session_user)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        try:
            created = backup_service.run(settings)
        except SystemExit as exc:
            raise HTTPException(400, str(exc)) from exc
        with database.session() as conn:
            audit(conn, user["id"], "run_backup", "portal", None, created.name)
        rows = backup_service.list_backups(settings)
        return {"created": created.name, "latest": rows[0] if rows else None, "count": len(rows)}

    @app.post("/api/backups/verify")
    def backups_verify(user: dict = Depends(session_user)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        try:
            report = backup_service.verify(settings)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        stamp = now_iso()
        with database.session() as conn:
            save_setting(conn, "last_backup_verified_at", stamp)
            save_setting(conn, "last_backup_verified_detail", json.dumps(report))
            audit(conn, user["id"], "verify_backup", "portal", None, report["file"])
        return {**report, "verified_at": stamp}

    @app.get("/api/export/database")
    def export_database(user: dict = Depends(session_user)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        if database.backend != "sqlite":
            raise HTTPException(409, t("error.exportPostgres"))
        copy = exporter.sqlite_copy(settings.sqlite_path)
        with database.session() as conn:
            audit(conn, user["id"], "export_database", "portal", None)
        name = f"portal-{datetime.now(timezone.utc).strftime('%Y%m%d')}.db"
        return FileResponse(copy, media_type="application/vnd.sqlite3", filename=name, background=BackgroundTask(copy.unlink))

    @app.get("/api/xero/status")
    def xero_status(user: dict = Depends(management)):
        with database.session() as conn:
            pending = conn.execute(
                "SELECT COUNT(*) AS n FROM invoices WHERE status='issued' AND (provider_id IS NULL OR provider_id='') AND voided_at IS NULL"
            ).fetchone()["n"]
        return {**app.state.xero.status(), "pending": pending}

    @app.post("/api/xero/connect")
    def xero_connect(user: dict = Depends(session_user)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        state_token = new_token(24)
        try:
            url = app.state.xero.authorize_url(state_token)
        except XeroNotConfigured as exc:
            raise HTTPException(409, str(exc)) from exc
        with database.session() as conn:
            save_setting(conn, "xero_oauth_state", f"{session_digest(state_token)}|{user['id']}|{now_iso()}")
        return {"url": url}

    @app.get("/xero/callback")
    def xero_callback(code: str = "", state: str = "", error: str = "", user: dict = Depends(session_user)):
        with database.session() as conn:
            row = conn.execute("SELECT value FROM portal_settings WHERE key='xero_oauth_state'").fetchone()
            save_setting(conn, "xero_oauth_state", "")
        expected = (row["value"] if row else "").split("|")
        if error or not code or len(expected) < 2 or not tokens_match(session_digest(state), expected[0]) or str(user["id"]) != expected[1]:
            return RedirectResponse("/?xero=failed", status_code=303)
        try:
            result = app.state.xero.exchange_code(code)
        except (XeroError, XeroNotConfigured):
            return RedirectResponse("/?xero=failed", status_code=303)
        with database.session() as conn:
            audit(conn, user["id"], "xero_connect", "portal", None, result.get("tenant_name", ""))
        return RedirectResponse("/?xero=connected", status_code=303)

    @app.post("/api/xero/disconnect")
    def xero_disconnect(user: dict = Depends(management)):
        app.state.xero.disconnect()
        with database.session() as conn:
            audit(conn, user["id"], "xero_disconnect", "portal", None)
        return {"connected": False}

    @app.post("/api/xero/sync")
    def xero_sync(user: dict = Depends(management)):
        if not app.state.xero.enabled:
            raise HTTPException(409, t("error.xeroOff"))
        pushed, failed, errors = 0, 0, []
        with database.session() as conn:
            rows = conn.execute(
                "SELECT id FROM invoices WHERE status='issued' AND (provider_id IS NULL OR provider_id='') AND voided_at IS NULL ORDER BY id"
            ).fetchall()
            for row in rows[:50]:
                item = own_invoice(conn, user, row["id"])
                try:
                    result = app.state.xero.push_approved_invoice(item, item["buyer"])
                except (XeroNotConfigured, XeroError) as exc:
                    failed += 1
                    errors.append(f"{item.get('number')}: {exc}")
                    if isinstance(exc, XeroNotConfigured):
                        break
                    continue
                conn.execute("UPDATE invoices SET provider=?, provider_id=?, provider_contact_id=? WHERE id=?",
                             (result["provider"], result["provider_id"], result.get("contact_id"), row["id"]))
                pushed += 1
            notes = conn.execute(
                "SELECT id FROM refunds WHERE status='refunded' AND (provider_id IS NULL OR provider_id='') ORDER BY id"
            ).fetchall()
            for row in notes[:50]:
                item = refund_service.get(conn, row["id"])
                invoice = own_invoice(conn, user, item["invoice_id"])
                try:
                    result = app.state.xero.push_credit_note(item, invoice, invoice["buyer"])
                except (XeroNotConfigured, XeroError) as exc:
                    failed += 1
                    errors.append(f"{item.get('number')}: {exc}")
                    if isinstance(exc, XeroNotConfigured):
                        break
                    continue
                conn.execute("UPDATE refunds SET provider_id=? WHERE id=?", (result["provider_id"], row["id"]))
                pushed += 1
            audit(conn, user["id"], "xero_sync", "portal", None, f"pushed {pushed} failed {failed}")
        return {"pushed": pushed, "failed": failed, "errors": errors[:5]}

    @app.get("/api/audit")
    def audit_feed(
        page: int = 1,
        page_size: int = 50,
        action: str = "",
        entity_type: str = "",
        q: str = "",
        user: dict = Depends(management),
    ):
        clean_page = max(1, page)
        clean_size = max(1, min(200, page_size))
        clauses = ["1=1"]
        params: list = []
        if action.strip():
            clauses.append("LOWER(a.action)=LOWER(?)")
            params.append(action.strip())
        if entity_type.strip():
            clauses.append("LOWER(a.entity_type)=LOWER(?)")
            params.append(entity_type.strip())
        if q.strip():
            like = f"%{q.strip().lower()}%"
            clauses.append("(LOWER(a.action) LIKE ? OR LOWER(a.entity_type) LIKE ? OR LOWER(COALESCE(a.entity_id,'')) LIKE ? OR LOWER(a.detail) LIKE ?)")
            params.extend([like, like, like, like])
        where = " AND ".join(clauses)
        offset = (clean_page - 1) * clean_size
        with database.session() as conn:
            total = int(conn.execute(f"SELECT COUNT(*) AS n FROM audit_log a WHERE {where}", tuple(params)).fetchone()["n"] or 0)
            rows = conn.execute(
                f"""SELECT a.id, a.user_id, a.action, a.entity_type, a.entity_id, a.detail, a.created_at,
                           TRIM(COALESCE(u.first_name,'') || ' ' || COALESCE(u.last_name,'')) AS actor_name,
                           u.email AS actor_email, u.role AS actor_role
                    FROM audit_log a
                    LEFT JOIN users u ON u.id = a.user_id
                    WHERE {where}
                    ORDER BY a.id DESC LIMIT ? OFFSET ?""",
                tuple([*params, clean_size, offset]),
            ).fetchall()
        return {"events": [dict(r) for r in rows], "total": total, "page": clean_page, "page_size": clean_size}

    def _device_label(ua: str) -> str:
        low = (ua or "").lower()
        browser = (
            "Edge" if "edg/" in low else
            "Chrome" if "chrome/" in low else
            "Firefox" if "firefox/" in low else
            "Safari" if "safari/" in low else
            "Browser"
        )
        os_name = (
            "iPhone" if "iphone" in low else
            "iPad" if "ipad" in low else
            "Android" if "android" in low else
            "macOS" if "mac os" in low or "macintosh" in low else
            "Windows" if "windows" in low else
            "Linux" if "linux" in low else
            "Unknown device"
        )
        return f"{browser} on {os_name}" if ua else "Web session"

    @app.get("/api/security/overview")
    def security_overview(user: dict = Depends(session_user)):
        now = now_iso()
        with database.session() as conn:
            u = conn.execute("SELECT id, role, mfa_enabled, email_verified FROM users WHERE id=?", (user["id"],)).fetchone()
            passkeys = conn.execute("SELECT COUNT(*) AS n FROM webauthn_credentials WHERE user_id=?", (user["id"],)).fetchone()["n"]
            mfa_on = bool(u["mfa_enabled"]) or int(passkeys or 0) > 0
            sess_rows = conn.execute(
                "SELECT id, created_at, expires_at, mfa_verified, auth_method, user_agent, ip_address "
                "FROM sessions WHERE user_id=? AND expires_at>? ORDER BY created_at DESC",
                (user["id"], now),
            ).fetchall()
            sessions = [
                {
                    "id": r["id"],
                    "current": r["id"] == user["session_id"],
                    "device": _device_label(r["user_agent"]),
                    "ip_address": r["ip_address"] or "—",
                    "auth_method": r["auth_method"] or "password",
                    "mfa_verified": bool(r["mfa_verified"]),
                    "created_at": r["created_at"],
                    "expires_at": r["expires_at"],
                }
                for r in sess_rows
            ]
            failed_recent = conn.execute(
                "SELECT COUNT(*) AS n FROM login_attempts WHERE success=0"
            ).fetchone()["n"]
            is_mgr = user["role"] in {"owner", "manager"}
            if is_mgr:
                act_rows = conn.execute(
                    "SELECT id, action, entity_type, detail, created_at FROM audit_log "
                    "WHERE action IN ('login','logout','revoke_session','revoke_other_sessions','treasury_deposit','treasury_withdrawal','treasury_tax_reserve','treasury_transfer','treasury_void','mfa_enable','mfa_disable','password_change') "
                    "ORDER BY id DESC LIMIT 25"
                ).fetchall()
            else:
                act_rows = conn.execute(
                    "SELECT id, action, entity_type, detail, created_at FROM audit_log "
                    "WHERE user_id=? ORDER BY id DESC LIMIT 20",
                    (user["id"],),
                ).fetchall()
            backups_ok = False
            if user["role"] == "owner":
                try:
                    backups_ok = len(backup_service.list_backups(settings)) > 0
                except Exception:
                    backups_ok = False
            no_mfa_users = conn.execute(
                "SELECT COUNT(*) AS n FROM users u WHERE u.active=1 AND u.mfa_enabled=0 "
                "AND NOT EXISTS (SELECT 1 FROM webauthn_credentials w WHERE w.user_id=u.id)"
            ).fetchone()["n"]

        checks = [
            {
                "id": "mfa",
                "ok": mfa_on,
                "points": 30,
                "action": "mfa",
            },
            {
                "id": "all_mfa",
                "ok": int(no_mfa_users or 0) == 0,
                "points": 15,
                "count": int(no_mfa_users or 0),
                "action": "staff" if user["role"] in {"owner", "manager"} else "mfa",
            },
            {
                "id": "sessions",
                "ok": len(sessions) <= 5,
                "points": 15,
                "count": len(sessions),
            },
            {
                "id": "encryption",
                "ok": True,
                "points": 15,
            },
            {
                "id": "audit",
                "ok": True,
                "points": 15,
            },
            {
                "id": "backups",
                "ok": backups_ok if user["role"] == "owner" else True,
                "points": 10,
                "action": "settings" if user["role"] == "owner" else "",
            },
        ]
        score = sum(c["points"] for c in checks if c["ok"])
        grade = "strong" if score >= 80 else ("good" if score >= 60 else "attention")
        return {
            "score": score,
            "grade": grade,
            "mfa_enabled": mfa_on,
            "failed_logins": int(failed_recent or 0),
            "checks": checks,
            "sessions": sessions,
            "activity": [dict(r) for r in act_rows],
        }

    @app.delete("/api/security/sessions/{session_id}")
    def security_revoke_session(session_id: str, user: dict = Depends(session_user)):
        if session_id == user["session_id"]:
            raise HTTPException(400, "Use sign out to end your current session.")
        with database.session() as conn:
            row = conn.execute("SELECT id FROM sessions WHERE id=? AND user_id=?", (session_id, user["id"])).fetchone()
            if not row:
                raise HTTPException(404, "Session not found.")
            conn.execute("DELETE FROM sessions WHERE id=? AND user_id=?", (session_id, user["id"]))
            audit(conn, user["id"], "revoke_session", "session", None, session_id[:12])
        return {"revoked": True}

    @app.post("/api/security/sessions/revoke-others")
    def security_revoke_others(user: dict = Depends(session_user)):
        with database.session() as conn:
            count = conn.execute(
                "SELECT COUNT(*) AS n FROM sessions WHERE user_id=? AND id<>?",
                (user["id"], user["session_id"]),
            ).fetchone()["n"]
            conn.execute("DELETE FROM sessions WHERE user_id=? AND id<>?", (user["id"], user["session_id"]))
            audit(conn, user["id"], "revoke_other_sessions", "user", user["id"], f"revoked {count}")
        return {"revoked": int(count or 0)}

    @app.get("/api/dashboard")
    def dashboard(user: dict = Depends(session_user)):
        def metric(label: str, value: int) -> dict:
            return {"label": label, "value": value}

        labels = settings.labels
        with database.session() as conn:
            stored = {row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM portal_settings").fetchall()}
            if stored.get("labels"):
                import json
                labels_map = {**labels.as_dict(), **json.loads(stored["labels"])}
            else:
                labels_map = labels.as_dict()
            kind = stored.get("business_type") or "general"
            def word(key: str) -> str:
                translated = t(f"labels.{kind}.{key}")
                if translated.startswith("labels."):
                    return labels_map.get(key, key)
                return translated
            if user["role"] == "family":
                people = conn.execute("SELECT COUNT(*) AS n FROM participants WHERE family_id=? AND active=1", (user["id"],)).fetchone()["n"]
                places = conn.execute(
                    """SELECT COUNT(*) AS n FROM enrolments e JOIN participants p ON p.id=e.participant_id
                       WHERE p.family_id=? AND e.status='confirmed'""",
                    (user["id"],),
                ).fetchone()["n"]
                waiting = conn.execute(
                    """SELECT COUNT(*) AS n FROM waitlist w JOIN participants p ON p.id=w.participant_id
                       WHERE p.family_id=? AND w.status='waiting'""",
                    (user["id"],),
                ).fetchone()["n"]
                owing = sum(row["balance_cents"] for row in invoicing.list_invoices(conn, family_id=user["id"], today=business_today(conn))
                            if row["payment_status"] in {"unpaid", "partial", "overdue"})
                metrics = [
                    metric(word("participant_plural"), people),
                    metric(t("home.confirmedPlaces"), places),
                    metric(t("booking.waitlist"), waiting),
                    {**metric(t("home.owing"), owing), "kind": "money"},
                ]
            elif user["role"] == "staff":
                metrics = [
                    metric(word("session_plural"), conn.execute("SELECT COUNT(*) AS n FROM classes WHERE instructor_id=? AND active=1", (user["id"],)).fetchone()["n"]),
                    metric(t("home.publishedShifts"), conn.execute("SELECT COUNT(*) AS n FROM rosters WHERE staff_id=? AND status='published'", (user["id"],)).fetchone()["n"]),
                    metric(t("home.openClock"), conn.execute("SELECT COUNT(*) AS n FROM time_entries WHERE staff_id=? AND clock_out IS NULL", (user["id"],)).fetchone()["n"]),
                ]
            else:
                metrics = [
                    metric(word("participant_plural"), conn.execute("SELECT COUNT(*) AS n FROM participants WHERE active=1").fetchone()["n"]),
                    metric(word("session_plural"), conn.execute("SELECT COUNT(*) AS n FROM classes WHERE active=1").fetchone()["n"]),
                    metric(t("home.draftInvoices"), conn.execute("SELECT COUNT(*) AS n FROM invoices WHERE status='draft'").fetchone()["n"]),
                    metric(t("home.heldNotices"), conn.execute("SELECT COUNT(*) AS n FROM notices WHERE status='held'").fetchone()["n"]),
                    metric(t("home.newEnquiries"), conn.execute("SELECT COUNT(*) AS n FROM enquiries WHERE status='new'").fetchone()["n"]),
                ]
                money = invoicing.money_summary(conn, business_today(conn))
                metrics = [
                    {**metric(t("home.outstanding"), money["outstanding_cents"]), "kind": "money"},
                    {**metric(t("home.overdue"), money["overdue_cents"]), "kind": "money", "alert": money["overdue_cents"] > 0},
                    {**metric(t("home.receivedMonth"), money["received_month_cents"]), "kind": "money"},
                ] + metrics
                refunds_now = refund_service.summary(conn, business_today(conn))
                metrics += [
                    metric(t("home.refundsPending"), refunds_now["pending"]),
                    {**metric(t("home.refundedMonth"), refunds_now["refunded_month_cents"]), "kind": "money"},
                ]
                weeks = invoicing.weekly_received(conn, business_today(conn), weeks=12)
                metrics[2]["trend"] = [week["cents"] for week in weeks[-8:]]
                return {"metrics": metrics, "revenue_weeks": weeks}
        return {"metrics": metrics}

    @app.get("/api/waitlist")
    def list_waitlist(user: dict = Depends(session_user)):
        with database.session() as conn:
            if user["role"] == "family":
                rows = conn.execute(
                    """SELECT w.*, p.first_name, p.last_name, c.title FROM waitlist w
                       JOIN participants p ON p.id=w.participant_id JOIN classes c ON c.id=w.class_id
                       WHERE p.family_id=? ORDER BY w.id""",
                    (user["id"],),
                ).fetchall()
            elif user["role"] == "staff":
                rows = conn.execute(
                    """SELECT w.*, p.first_name, p.last_name, c.title FROM waitlist w
                       JOIN participants p ON p.id=w.participant_id JOIN classes c ON c.id=w.class_id
                       WHERE c.instructor_id=? ORDER BY w.id""",
                    (user["id"],),
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT w.*, p.first_name, p.last_name, c.title FROM waitlist w
                       JOIN participants p ON p.id=w.participant_id JOIN classes c ON c.id=w.class_id ORDER BY w.id"""
                ).fetchall()
        return {"waitlist": rows}

    @app.post("/api/waitlist/{entry_id}/book")
    def book_waitlist(entry_id: int, user: dict = Depends(staff_or_management)):
        with database.session() as conn:
            entry = conn.execute("SELECT * FROM waitlist WHERE id=? AND status='waiting'", (entry_id,)).fetchone()
            if not entry:
                raise HTTPException(404, t("error.waitlistMissing"))
            lesson = conn.execute("SELECT capacity, instructor_id FROM classes WHERE id=?", (entry["class_id"],)).fetchone()
            if user["role"] == "staff" and lesson["instructor_id"] != user["id"]:
                raise HTTPException(404, t("error.waitlistMissing"))
            taken = conn.execute("SELECT COUNT(*) AS n FROM enrolments WHERE class_id=? AND status='confirmed'", (entry["class_id"],)).fetchone()["n"]
            if taken >= lesson["capacity"]:
                raise HTTPException(409, t("error.stillFull"))
            enrolment_id = conn.execute(
                "INSERT INTO enrolments(participant_id,class_id,status,created_at) VALUES(?,?, 'confirmed', ?)",
                (entry["participant_id"], entry["class_id"], now_iso()),
            ).lastrowid
            conn.execute("UPDATE waitlist SET status='booked' WHERE id=?", (entry_id,))
            audit(conn, user["id"], "book_waitlist", "waitlist", entry_id)
        return {"id": entry_id, "enrolment_id": enrolment_id, "status": "booked"}

    @app.post("/api/enrolments/{enrolment_id}/rebook")
    def rebook(enrolment_id: int, user: dict = Depends(session_user)):
        with database.session() as conn:
            row = conn.execute("SELECT * FROM enrolments WHERE id=?", (enrolment_id,)).fetchone()
            if not row:
                raise HTTPException(404, t("error.enrolmentMissing"))
            participant = visible_participant(conn, user, row["participant_id"])
            if not participant or user["role"] == "staff":
                raise HTTPException(404, t("error.enrolmentMissing"))
            if user["role"] == "family":
                try:
                    intake_service.require_intake(conn, participant["family_id"])
                except PortalError as exc:
                    raise HTTPException(exc.status, exc.detail) from exc
            lesson = conn.execute("SELECT capacity FROM classes WHERE id=? AND active=1", (row["class_id"],)).fetchone()
            if not lesson:
                raise HTTPException(404, t("error.classMissing"))
            taken = conn.execute("SELECT COUNT(*) AS n FROM enrolments WHERE class_id=? AND status='confirmed'", (row["class_id"],)).fetchone()["n"]
            if taken >= lesson["capacity"]:
                ident = conn.execute(
                    "INSERT INTO waitlist(participant_id,class_id,status,created_at) VALUES(?,?,'waiting',?)",
                    (row["participant_id"], row["class_id"], now_iso()),
                ).lastrowid
                audit(conn, user["id"], "rebook_waitlist", "waitlist", ident)
                return {"id": ident, "status": "waitlist"}
            ident = conn.execute(
                "INSERT INTO enrolments(participant_id,class_id,status,created_at) VALUES(?,?, 'requested', ?)",
                (row["participant_id"], row["class_id"], now_iso()),
            ).lastrowid
            audit(conn, user["id"], "rebook", "enrolment", ident)
        return {"id": ident, "status": "requested"}

    @app.post("/api/enquiries")
    def create_enquiry(payload: EnquiryIn):
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        with database.session() as conn:
            recent = conn.execute(
                "SELECT COUNT(*) AS n FROM enquiries WHERE email=? AND created_at>?",
                (payload.email, cutoff),
            ).fetchone()["n"]
            if recent >= 5:
                raise HTTPException(429, t("error.enquiryWait"))
            ident = conn.execute(
                "INSERT INTO enquiries(name,email,phone,message,status,created_at) VALUES(?,?,?,?, 'new', ?)",
                (payload.name, payload.email, payload.phone, payload.message, now_iso()),
            ).lastrowid
            audit(conn, None, "create_enquiry", "enquiry", ident)
        return {"id": ident, "status": "new"}

    @app.get("/api/enquiries")
    def list_enquiries(user: dict = Depends(staff_or_management)):
        with database.session() as conn:
            rows = conn.execute("SELECT * FROM enquiries ORDER BY id DESC").fetchall()
        return {"enquiries": rows}

    @app.post("/api/setup")
    def setup(payload: SetupIn):
        if settings.demo:
            raise HTTPException(409, t("error.demoPrepared"))
        from .seed import add_user
        import json
        with database.session() as conn:
            if conn.execute("SELECT id FROM users LIMIT 1").fetchone():
                raise HTTPException(409, t("error.alreadySetup"))
        labels = PRESETS[payload.business_type]
        first, _, last = payload.owner_name.partition(" ")
        add_user(
            database, email=payload.owner_email, password=payload.owner_password, role="owner",
            first_name=first, last_name=last, iterations=settings.password_iterations,
        )
        with database.session() as conn:
            locale = canonical(payload.locale) or "en"
            country = payload.country.upper()
            currency = payload.currency.upper()
            zone = payload.time_zone or settings.timezone or "UTC"
            try:
                ZoneInfo(zone)
            except Exception as exc:
                raise HTTPException(400, t("error.timeZone")) from exc
            if len(country) != 2 or not country.isalpha() or len(currency) != 3 or not currency.isalpha():
                raise HTTPException(400, t("error.currency"))
            for key, value in {
                "business_name": payload.business_name,
                "business_type": payload.business_type,
                "tagline": "Your schedule, your team, your clients.",
                "labels": json.dumps(labels),
                "locale": locale,
                "country": country,
                "currency": currency,
                "time_zone": zone,
                "week_start": str(payload.week_start),
                "date_style": payload.date_style,
                "tax_label": payload.tax_label,
            }.items():
                conn.execute("INSERT INTO portal_settings(key, value) VALUES(?, ?)", (key, value))
            intake_service.install_defaults(conn, payload.business_type, required=True)
            audit(conn, None, "first_run_setup", "portal", payload.business_type)
        return {"ok": True, "labels": labels}

    @app.post("/api/demo/enter")
    def demo_enter(payload: DemoEnterIn, request: Request):
        if not settings.demo:
            raise HTTPException(404, t("error.notFound"))
        emails = {
            "owner": "rowan.blake@example.test",
            "manager": "quinn.adeyemi@example.test",
            "staff": "jordan.hale@example.test",
            "family": "priya.shah@example.test",
        }
        with database.session() as conn:
            user = conn.execute("SELECT * FROM users WHERE email=? AND active=1", (emails[payload.role],)).fetchone()
        if not user:
            raise HTTPException(404, t("error.demoMissing"))
        # DEMO-ONLY BYPASS. KIT_DEMO cannot be switched on when KIT_ENV=production (see config.py), so this
        # one-click door, which skips the password and the second factor, never exists on a real install.
        # The fictional demo accounts are still enrolled in TOTP, so the full sign-in flow can be shown too.
        with database.session() as conn:
            session_id, session = auth.begin_session(conn, request, dict(user), "demo-bypass", verified=True)
            audit(conn, user["id"], "demo_enter", "user", user["id"], payload.role)
            body = auth.state_payload(conn, dict(user), session)
        response = JSONResponse(body)
        auth.set_session_cookie(response, session_id)
        return response

    def save_setting(conn, key: str, value: str) -> None:
        conn.execute(
            """INSERT INTO portal_settings(key, value) VALUES(?, ?)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
            (key, value),
        )

    @app.put("/api/region")
    def update_region(payload: RegionIn, user: dict = Depends(management)):
        locale = canonical(payload.locale)
        if not locale:
            raise HTTPException(400, t("error.unknownLocale"))
        country = payload.country.upper()
        currency = payload.currency.upper()
        if not country.isalpha() or not currency.isalpha():
            raise HTTPException(400, t("error.currency"))
        try:
            ZoneInfo(payload.time_zone)
        except Exception as exc:
            raise HTTPException(400, t("error.timeZone")) from exc
        with database.session() as conn:
            for key, value in {
                "locale": locale,
                "country": country,
                "currency": currency,
                "time_zone": payload.time_zone,
                "week_start": str(payload.week_start),
                "date_style": payload.date_style,
                "tax_label": payload.tax_label,
            }.items():
                save_setting(conn, key, value)
            audit(conn, user["id"], "update_region", "portal", locale)
        return {"ok": True, "locale": locale}

    @app.post("/api/me/preferences")
    def save_preferences(payload: PreferencesIn, user: dict = Depends(session_user)):
        locale = ""
        if payload.locale:
            locale = canonical(payload.locale) or ""
            if not locale:
                raise HTTPException(400, t("error.unknownLocale"))
        zone = payload.time_zone.strip()
        if zone:
            try:
                ZoneInfo(zone)
            except Exception as exc:
                raise HTTPException(400, t("error.timeZone")) from exc
        with database.session() as conn:
            conn.execute(
                """INSERT INTO user_preferences(user_id, locale, time_zone) VALUES(?,?,?)
                   ON CONFLICT(user_id) DO UPDATE SET locale=excluded.locale, time_zone=excluded.time_zone""",
                (user["id"], locale, zone),
            )
            audit(conn, user["id"], "update_preferences", "user", user["id"], locale)
        return {"locale": locale, "time_zone": zone}

    def policy_payload(conn) -> dict:
        policy = booking_service.read_policy(conn)
        policy["payments_enabled"] = settings.payments_enabled
        policy["stripe_enabled"] = bool(getattr(getattr(app.state, "stripe", None), "enabled", False))
        policy["mailer_configured"] = bool(settings.smtp_host and settings.smtp_from)
        return policy

    def deliver_due(conn) -> dict:
        return mailer_service.process_due(conn, app.state.mailer, app.state.sms_transport)

    @app.get("/api/booking-policy")
    def booking_policy():
        with database.session() as conn:
            return policy_payload(conn)

    @app.put("/api/booking-policy")
    def update_booking_policy(payload: BookingPolicyIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                saved = booking_service.save_policy(conn, payload.model_dump())
                audit(conn, user["id"], "update_booking_policy", "portal", None, str(saved["cancel_window_hours"]))
                saved["payments_enabled"] = settings.payments_enabled
                saved["mailer_configured"] = bool(settings.smtp_host and settings.smtp_from)
                return saved
        return http_call(run)

    @app.get("/api/public/open-times")
    def public_open_times(weeks: int = 4, include_full: bool = False):
        with database.session() as conn:
            policy = policy_payload(conn)
            times = booking_service.open_times(conn, region_settings(conn)["time_zone"], weeks, policy, include_full=include_full)
        return {"times": times, "policy": policy}

    @app.get("/api/open-times")
    def member_open_times(weeks: int = 4, include_full: bool = False, user: dict = Depends(session_user)):
        with database.session() as conn:
            policy = policy_payload(conn)
            listed = dict(policy)
            listed["public_enabled"] = True
            times = booking_service.open_times(conn, region_settings(conn)["time_zone"], weeks, listed, include_full=include_full)
        return {"times": times, "policy": policy}

    @app.post("/api/public/bookings")
    def public_book(payload: PublicBookingIn):
        def run():
            with database.session() as conn:
                family = conn.execute(
                    "SELECT id, phone FROM users WHERE email=? AND role='family' AND active=1",
                    (payload.email,),
                ).fetchone()
                if family:
                    intake_service.require_intake(conn, family["id"])
                result = booking_service.create_booking(
                    conn, settings, class_id=payload.class_id, occurrence_date=payload.occurrence_date,
                    name=payload.name, email=payload.email,
                    phone=payload.phone or (family["phone"] if family else ""),
                    participant_id=None, family_id=family["id"] if family else None, enforce_public=True,
                )
                delivery = deliver_due(conn)
                audit(conn, family["id"] if family else None, "public_booking", "booking", result["id"])
                result["delivery"] = delivery["delivery"]
                return result
        return http_call(run)

    @app.post("/api/public/bookings/cancel")
    def public_cancel(payload: CancelTokenIn):
        def run():
            with database.session() as conn:
                result = booking_service.cancel_with_token(conn, settings, payload.cancel_token)
                guest.seat_freed(conn, result["class_id"], result["occurrence_date"])
                delivery = deliver_due(conn)
                audit(conn, None, "cancel_booking", "booking", result["id"], "token")
                result["delivery"] = delivery["delivery"]
                return result
        return http_call(run)

    @app.get("/api/bookings")
    def get_bookings(user: dict = Depends(session_user)):
        with database.session() as conn:
            rows = booking_service.list_bookings(conn, role=user["role"], user_id=user["id"], tz_name=region_settings(conn)["time_zone"])
        return {"bookings": rows, "stripe_enabled": bool(getattr(getattr(app.state, "stripe", None), "enabled", False))}

    @app.post("/api/bookings")
    def portal_book(payload: PortalBookingIn, user: dict = Depends(session_user)):
        def run():
            with database.session() as conn:
                participant = visible_participant(conn, user, payload.participant_id)
                if not participant or user["role"] == "staff":
                    raise PortalError(404, t("error.personMissing"))
                if user["role"] == "family":
                    intake_service.require_intake(conn, participant["family_id"])
                account = conn.execute(
                    "SELECT email, phone FROM users WHERE id=?",
                    (participant["family_id"],),
                ).fetchone()
                result = booking_service.create_booking(
                    conn, settings, class_id=payload.class_id, occurrence_date=payload.occurrence_date,
                    name=f"{participant['first_name']} {participant['last_name']}".strip(),
                    email=account["email"] if account else "",
                    phone=(account["phone"] if account else "") or "",
                    participant_id=participant["id"], family_id=participant["family_id"], enforce_public=False,
                )
                delivery = deliver_due(conn)
                audit(conn, user["id"], "create_booking", "booking", result["id"])
                result["delivery"] = delivery["delivery"]
                return result
        return http_call(run)

    @app.post("/api/bookings/{booking_id}/cancel")
    def portal_cancel(booking_id: int, user: dict = Depends(session_user)):
        def run():
            with database.session() as conn:
                result = booking_service.cancel_booking(conn, settings, booking_id, user)
                guest.seat_freed(conn, result["class_id"], result["occurrence_date"])
                delivery = deliver_due(conn)
                audit(conn, user["id"], "cancel_booking", "booking", booking_id)
                result["delivery"] = delivery["delivery"]
                return result
        return http_call(run)

    @app.post("/api/bookings/{booking_id}/no-show")
    def booking_no_show(booking_id: int, user: dict = Depends(staff_or_management)):
        def run():
            with database.session() as conn:
                result = booking_service.set_outcome(conn, booking_id, user, "no_show")
                result["credits"] = credit_service.apply_booking(
                    conn, booking_id=booking_id, family_id=result.get("family_id"), present=False, actor_id=user["id"],
                )
                audit(conn, user["id"], "booking_no_show", "booking", booking_id)
                return result
        return http_call(run)

    @app.post("/api/bookings/{booking_id}/attend")
    def booking_attend(booking_id: int, user: dict = Depends(staff_or_management)):
        def run():
            with database.session() as conn:
                result = booking_service.set_outcome(conn, booking_id, user, "attended")
                result["credits"] = credit_service.apply_booking(
                    conn, booking_id=booking_id, family_id=result.get("family_id"), present=True, actor_id=user["id"],
                )
                cfg = tax_cfg(conn)
                result["review_requested"] = booking_service.queue_review_request(
                    conn, booking_id, business=brand(conn)["business_name"], review_link=cfg["review_link"],
                    delay_hours=cfg["review_delay_hours"],
                )
                audit(conn, user["id"], "booking_attended", "booking", booking_id)
                return result
        return http_call(run)

    @app.post("/api/bookings/{booking_id}/fee")
    def booking_fee(booking_id: int, payload: FeeIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                result = invoicing.fee_invoice(conn, booking_id, fee=payload.fee, amount_cents=payload.amount_cents,
                                               actor_id=user["id"], cfg=tax_cfg(conn))
                audit(conn, user["id"], "draft_fee", "invoice", result["id"], payload.fee)
                return result
        return http_call(run)

    @app.post("/api/bookings/{booking_id}/deposit")
    def booking_deposit(booking_id: int, payload: DepositIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                result = invoicing.record_deposit(conn, booking_id, amount_cents=payload.amount_cents, method=payload.method,
                                                  reference=payload.reference, received_on="", actor_id=user["id"],
                                                  cfg=tax_cfg(conn), today=business_today(conn))
                audit(conn, user["id"], "record_deposit", "booking", booking_id, f"{payload.method} {payload.amount_cents}")
                return result
        return http_call(run)

    @app.post("/api/bookings/{booking_id}/reschedule")
    def booking_reschedule(booking_id: int, payload: RescheduleIn, user: dict = Depends(session_user)):
        def run():
            with database.session() as conn:
                before = conn.execute("SELECT class_id, occurrence_date FROM bookings WHERE id=?", (booking_id,)).fetchone()
                result = booking_service.reschedule_booking(conn, settings, booking_id, user, class_id=payload.class_id,
                                                            occurrence_date=payload.occurrence_date)
                if before:
                    guest.seat_freed(conn, before["class_id"], before["occurrence_date"])
                result["delivery"] = deliver_due(conn)["delivery"]
                audit(conn, user["id"], "reschedule_booking", "booking", booking_id, str(result["id"]))
                if user["role"] != "family":
                    result.pop("cancel_token", None)
                return result
        return http_call(run)

    @app.post("/api/public/bookings/reschedule")
    def public_reschedule(payload: RescheduleIn):
        def run():
            with database.session() as conn:
                result = booking_service.reschedule_with_token(conn, settings, payload.cancel_token or "",
                                                               class_id=payload.class_id, occurrence_date=payload.occurrence_date)
                before = conn.execute("SELECT class_id, occurrence_date FROM bookings WHERE id=?", (result["rescheduled_from"],)).fetchone()
                guest.seat_freed(conn, before["class_id"], before["occurrence_date"])
                result["delivery"] = deliver_due(conn)["delivery"]
                audit(conn, None, "public_reschedule", "booking", result["rescheduled_from"], str(result["id"]))
                return {key: result.get(key) for key in ("id", "status", "occurrence_date", "title", "start_time", "cancel_token", "manage_url", "delivery")}
        return http_call(run)

    def calendar_rows(conn, role: str, user_id: int) -> list[dict]:
        rows = booking_service.list_bookings(conn, role=role, user_id=user_id)
        durations = {row["id"]: row["duration_minutes"] for row in conn.execute("SELECT id, duration_minutes FROM classes").fetchall()}
        for row in rows:
            row["duration_minutes"] = durations.get(row["class_id"], 60)
        return [row for row in rows if row["status"] in {"booked", "attended", "cancelled"}]

    def calendar_host() -> str:
        from urllib.parse import urlparse
        return urlparse(settings.public_url).hostname or "portal.local"

    @app.get("/api/bookings/{booking_id}/ics")
    def booking_ics(booking_id: int, user: dict = Depends(session_user)):
        with database.session() as conn:
            rows = [row for row in calendar_rows(conn, user["role"], user["id"]) if row["id"] == booking_id]
            if not rows:
                raise HTTPException(404, t("error.bookingMissing"))
            body = calendar_feed.calendar(rows, tz_name=settings.timezone, business=brand(conn)["business_name"], host=calendar_host())
        return Response(body, media_type="text/calendar; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="booking-{booking_id}.ics"'})

    def feed_url(token: str) -> str:
        return f"{settings.public_url}/calendar/{token}.ics" if settings.public_url else f"/calendar/{token}.ics"

    @app.post("/api/calendar-feed")
    def make_calendar_feed(user: dict = Depends(session_user)):
        token = new_token(24)
        with database.session() as conn:
            conn.execute("DELETE FROM calendar_feeds WHERE user_id=?", (user["id"],))
            conn.execute("INSERT INTO calendar_feeds(user_id, token_hash, created_at) VALUES(?,?,?)",
                         (user["id"], session_digest(token), now_iso()))
            audit(conn, user["id"], "calendar_feed", "user", user["id"])
        return {"url": feed_url(token)}

    @app.get("/calendar/{token}.ics")
    def calendar_subscription(token: str):
        with database.session() as conn:
            row = conn.execute(
                """SELECT u.id, u.role, u.active FROM calendar_feeds f JOIN users u ON u.id=f.user_id WHERE f.token_hash=?""",
                (session_digest(token),),
            ).fetchone()
            if not row or not row["active"]:
                raise HTTPException(404, t("error.notFound"))
            body = calendar_feed.calendar(calendar_rows(conn, row["role"], row["id"]), tz_name=settings.timezone,
                                          business=brand(conn)["business_name"], host=calendar_host())
        return Response(body, media_type="text/calendar; charset=utf-8", headers={"Cache-Control": "private, max-age=900"})

    def queue_overdue(conn) -> int:
        cfg = tax_cfg(conn)
        if not cfg["overdue_reminders"]:
            return 0
        today = business_today(conn)
        cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        queued = 0
        for row in invoicing.list_invoices(conn, family_id=None, today=today):
            if row["payment_status"] != "overdue" or row["status"] != "issued":
                continue
            if row.get("last_chased_at") and row["last_chased_at"] > cutoff:
                continue
            item = own_invoice(conn, {"role": "owner", "id": 0}, row["id"])
            if invoice_email(conn, item, kind="invoice_overdue"):
                conn.execute("UPDATE invoices SET last_chased_at=? WHERE id=?", (now_iso(), row["id"]))
                queued += 1
        return queued

    def background_tick() -> dict:
        try:
            with database.session() as conn:
                chased = queue_overdue(conn)
                extra = {}
                for hook in getattr(app.state, "tick_hooks", []):
                    extra.update(hook(conn) or {})
                summary = deliver_due(conn)
            summary["chased"] = chased
            summary.update(extra)
            prev_runs = int(app.state.worker_health.get("runs") or 0)
            app.state.worker_health = {
                "last_run_at": now_iso(),
                "last_status": "ok",
                "last_error": "",
                "runs": prev_runs + 1,
            }
            return summary
        except Exception as exc:
            prev_runs = int(app.state.worker_health.get("runs") or 0)
            app.state.worker_health = {
                "last_run_at": now_iso(),
                "last_status": "error",
                "last_error": type(exc).__name__,
                "runs": prev_runs + 1,
            }
            raise

    app.state.background_tick = background_tick

    @app.get("/api/outbound")
    def list_outbound(user: dict = Depends(management)):
        with database.session() as conn:
            rows = conn.execute(
                """SELECT id, channel, kind, to_address, subject, status, booking_id, scheduled_for, created_at, sent_at, detail
                   FROM outbound_messages ORDER BY id DESC LIMIT 200"""
            ).fetchall()
        return {"messages": rows, "mailer_configured": bool(settings.smtp_host and settings.smtp_from)}

    @app.post("/api/outbound/process")
    def process_outbound(user: dict = Depends(management)):
        with database.session() as conn:
            summary = deliver_due(conn)
            audit(conn, user["id"], "process_outbound", "outbound", None, summary["delivery"][:200])
        return summary

    @app.get("/api/credit-packs")
    def get_packs(user: dict = Depends(session_user)):
        if user["role"] == "staff":
            raise HTTPException(403, t("error.creditsLimited"))
        with database.session() as conn:
            family_id = user["id"] if user["role"] == "family" else None
            packs = credit_service.list_packs(conn, family_id)
        return {"packs": packs}

    @app.post("/api/credit-packs")
    def post_pack(payload: CreditPackIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                payment_url, payment_note = "", ""
                if payload.amount_cents and settings.payments_enabled:
                    try:
                        payment_url, payment_note = resolve_link(settings)
                    except PortalError:
                        payment_url, payment_note = "", ""
                created = credit_service.create_pack(
                    conn, family_id=payload.family_id, name=payload.name, kind=payload.kind,
                    sessions=payload.sessions, low_balance_at=payload.low_balance_at, actor_id=user["id"],
                    amount_cents=payload.amount_cents, payment_url=payment_url, payment_note=payment_note,
                )
                audit(conn, user["id"], "record_credit_pack", "credit_pack", created["pack_id"], payload.kind)
                return created
        return http_call(run)

    @app.get("/api/intake")
    def get_intake(user: dict = Depends(session_user)):
        with database.session() as conn:
            template = intake_service.active_template(conn)
            submission = None
            if template and user["role"] == "family":
                submission = intake_service.submission_for(conn, template["id"], user["id"], unseal)
        return {
            "required": bool(template and template["required_before_booking"]),
            "submitted": bool(submission),
            "template": template,
            "submission": submission,
        }

    @app.post("/api/intake")
    def post_intake(payload: IntakeAnswerIn, user: dict = Depends(session_user)):
        if user["role"] != "family":
            raise HTTPException(403, t("error.intakeOwn"))

        def run():
            with database.session() as conn:
                template = intake_service.active_template(conn)
                if not template:
                    raise PortalError(404, t("error.intakeInactive"))
                saved = intake_service.store_submission(
                    conn, template=template, family_id=user["id"], participant_id=payload.participant_id,
                    answers=payload.answers, waiver_accepted=payload.waiver_accepted, seal=seal,
                )
                audit(conn, user["id"], "submit_intake", "intake", saved["id"])
                return saved
        return http_call(run)

    @app.put("/api/intake/template")
    def put_intake_template(payload: IntakeTemplateIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                saved = intake_service.save_template(
                    conn, business_type_name=payload.business_type, title=payload.title,
                    waiver_text=payload.waiver_text, required=payload.required_before_booking,
                    fields=[field.model_dump() for field in payload.fields],
                )
                audit(conn, user["id"], "save_intake_template", "intake", saved["id"], payload.business_type)
                return saved
        return http_call(run)

    @app.get("/api/intake/submissions")
    def get_intake_submissions(user: dict = Depends(staff_or_management)):
        with database.session() as conn:
            family_ids = None
            if user["role"] == "staff":
                linked = conn.execute(
                    """SELECT DISTINCT p.family_id FROM participants p
                       JOIN enrolments e ON e.participant_id=p.id AND e.status='confirmed'
                       JOIN classes c ON c.id=e.class_id AND c.instructor_id=?""",
                    (user["id"],),
                ).fetchall()
                family_ids = {row["family_id"] for row in linked}
            items = intake_service.list_submissions(conn, unseal, family_ids)
        return {"submissions": items}

    @app.post("/api/invoices/{invoice_id}/payment-link")
    def attach_payment_link(invoice_id: int, payload: PaymentLinkIn, user: dict = Depends(management)):
        def run():
            reject_card_material(payload.note)
            reject_card_material(payload.url)
            with database.session() as conn:
                row = conn.execute("SELECT id FROM invoices WHERE id=?", (invoice_id,)).fetchone()
                if not row:
                    raise PortalError(404, t("error.invoiceMissing"))
                if payload.url:
                    if not settings.payments_enabled:
                        raise PortalError(409, t("error.paymentsOff"))
                    if not payload.url.startswith("https://") or " " in payload.url:
                        raise PortalError(400, t("error.paymentHttps"))
                    url, note = payload.url, payload.note
                else:
                    url, note = resolve_link(settings)
                    if payload.note:
                        note = payload.note
                conn.execute(
                    """INSERT INTO invoice_payments(invoice_id,payment_url,payment_note,created_at) VALUES(?,?,?,?)
                       ON CONFLICT(invoice_id) DO UPDATE SET payment_url=excluded.payment_url, payment_note=excluded.payment_note""",
                    (invoice_id, url, note, now_iso()),
                )
                audit(conn, user["id"], "attach_payment_link", "invoice", invoice_id, settings.payment_mode)
            return {"id": invoice_id, "payment_url": url, "payment_note": note}
        return http_call(run)

    from starlette.exceptions import HTTPException as StarletteHTTPException
    from fastapi.exception_handlers import http_exception_handler

    @app.exception_handler(StarletteHTTPException)
    async def friendly_pages(request: Request, exc: StarletteHTTPException):
        wants_page = (request.method == "GET" and not request.url.path.startswith(("/api/", "/static/"))
                      and "text/html" in request.headers.get("accept", ""))
        if wants_page and exc.status_code in (401, 403, 404):
            return HTMLResponse(pages.error_page(exc.status_code), status_code=exc.status_code, headers={"Cache-Control": "no-store"})
        return await http_exception_handler(request, exc)

    demand.register(
        app, settings=settings, database=database, session_user=session_user, management=management,
        staff_or_management=staff_or_management, http_call=http_call, tax_cfg=tax_cfg, business_today=business_today,
        brand=brand, currency_for=currency_for, own_invoice=own_invoice, invoice_email=invoice_email, deliver_due=deliver_due,
        visible_participant=visible_participant, region_settings=region_settings,
    )
    brand_hooks = brandkit.register(
        app, settings=settings, database=database, session_user=session_user, management=management, http_call=http_call,
        stored_settings=stored_settings, save_setting=save_setting, brand=brand, tax_cfg=tax_cfg,
    )
    books.register(
        app, settings=settings, database=database, session_user=session_user, management=management, http_call=http_call,
        stored_settings=stored_settings, save_setting=save_setting, brand=brand, tax_cfg=tax_cfg, business_today=business_today,
        currency_for=currency_for, region_settings=region_settings, deliver_due=deliver_due,
    )

    def payments_status() -> dict:
        stripe = getattr(app.state, "stripe", None)
        return {"card": bool(stripe and stripe.enabled), "test_mode": bool(stripe and stripe.enabled and stripe.test_mode),
                "mode": settings.payment_mode, "link": bool(settings.payment_link or settings.stripe_payment_link),
                "mailer": bool(settings.smtp_host and settings.smtp_from)}

    onboard.update(onboarding.register(
        app, settings=settings, database=database, management=management, stored_settings=stored_settings,
        save_setting=save_setting, payments_status=payments_status, store_logo=brand_hooks["setup_guide_logo"],
        brand_changed=brand_hooks["bump"],
    ))

    @app.exception_handler(PortalError)
    async def portal_error(request: Request, exc: PortalError):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status)

    guest = SimpleNamespace(**guest_routes.register(
        app, settings=settings, database=database, session_user=session_user, management=management,
        staff_or_management=staff_or_management, http_call=http_call, deliver_due=deliver_due,
        region_settings=region_settings, visible_participant=visible_participant,
    ))

    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
    xero_dist = ROOT / "frontend" / "dist"
    if xero_dist.is_dir():
        app.mount("/app-assets", StaticFiles(directory=xero_dist), name="app-assets")

    hardening.install(app, settings=settings, document_script=documents.SCRIPT, database=database, stored_settings=stored_settings,
                      brand={**brand_hooks, "resolve": brand})

    @app.api_route("/", methods=["GET", "HEAD"])
    def home_xero(request: Request):
        idx = xero_dist / "index.html"
        source = idx.read_text(encoding="utf-8") if idx.is_file() else None
        return HTMLResponse(app.state.render_index(str(request.base_url), source=source), headers={"Cache-Control": "no-cache"})

    @app.api_route("/classic", methods=["GET", "HEAD"])
    @app.api_route("/manage", methods=["GET", "HEAD"])
    @app.api_route("/claim", methods=["GET", "HEAD"])
    def home(request: Request):
        return HTMLResponse(app.state.render_index(str(request.base_url)), headers={"Cache-Control": "no-cache"})

    return app
