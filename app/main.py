"""Back-office HTTP API for a service business."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import booking as booking_service
from . import credits as credit_service
from . import intake as intake_service
from . import mailer as mailer_service
from .i18n import LOCALES, LOCALE_NAMES, canonical, get_locale, resolve_locale, reset_locale, set_locale, t
from .config import load_settings
from .crypto import decrypt_text, encrypt_text, fernet_for
from .db import Conflict, Database, audit
from .errors import PortalError
from .payments import reject_card_material, resolve_link
from .security import expires_iso, new_mfa_secret, new_token, now_iso, password_verify, session_digest, tokens_match, totp_ok
from .presets import PRESETS

COMMON_ZONES = (
    "UTC", "Australia/Sydney", "Australia/Melbourne", "Australia/Brisbane", "Pacific/Auckland",
    "Europe/London", "Europe/Dublin", "Europe/Paris", "Europe/Berlin", "Europe/Madrid",
    "America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles",
    "America/Sao_Paulo", "America/Mexico_City", "America/Toronto",
    "Asia/Shanghai", "Asia/Singapore", "Asia/Tokyo", "Asia/Kolkata",
)
from .seed import demo_directory, seed_if_empty
from .xero import XeroIntegration, XeroNotConfigured

ROOT = Path(__file__).resolve().parent.parent
MANAGEMENT = {"owner", "manager"}
MFA_OPEN = {"/api/me", "/api/logout", "/api/mfa/setup", "/api/mfa/confirm"}
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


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


class InvoiceIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    family_id: int
    description: str = Field(min_length=2, max_length=200)
    amount_cents: int = Field(ge=1, le=10_000_000)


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
            seed_if_empty(app.state.db, app.state.settings)
        yield

    app = FastAPI(title=settings.business_name, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.settings = settings
    app.state.db = Database(settings)
    app.state.cipher = cipher
    database = app.state.db
    app.state.xero = XeroIntegration(settings)
    app.state.mailer = mailer_service.Mailer(settings)
    app.state.sms_transport = None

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

    def session_user(request: Request) -> dict:
        session_id = request.cookies.get("portal_session")
        if not session_id:
            raise HTTPException(401, t("error.signInRequired"))
        with database.session() as conn:
            row = conn.execute(
                """SELECT s.id AS session_id, s.csrf_token, s.expires_at, u.id, u.email, u.role, u.first_name, u.last_name,
                          u.mfa_enabled, u.active, COALESCE(p.locale, '') AS locale, COALESCE(p.time_zone, '') AS time_zone
                   FROM sessions s JOIN users u ON u.id=s.user_id
                   LEFT JOIN user_preferences p ON p.user_id=u.id WHERE s.id=?""",
                (session_digest(session_id),),
            ).fetchone()
        if not row or not row["active"] or row["expires_at"] < now_iso():
            raise HTTPException(401, t("error.signInRequired"))
        if row["role"] in MANAGEMENT and not row["mfa_enabled"] and request.url.path not in MFA_OPEN:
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

    @app.get("/api/health")
    def health():
        with database.session() as conn:
            conn.execute("SELECT 1 AS ok").fetchone()
        return {"status": "ok", "database": database.backend, "xero_enabled": settings.xero_enabled,
                "demo": settings.demo, "payments_enabled": settings.payments_enabled,
                "mailer_configured": bool(settings.smtp_host and settings.smtp_from), "time": now_iso()}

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
    def login(payload: LoginIn):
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
        if user["mfa_enabled"]:
            if not payload.code:
                raise HTTPException(401, t("error.codeRequired"))
            if not user["mfa_secret"] or not totp_ok(user["mfa_secret"], payload.code):
                note_attempt(email, 0)
                raise HTTPException(401, t("error.authFailed"))
        session_id, csrf = new_token(32), new_token(24)
        with database.session() as conn:
            conn.execute(
                "INSERT INTO sessions(id,user_id,csrf_token,created_at,expires_at) VALUES(?,?,?,?,?)",
                (session_digest(session_id), user["id"], csrf, now_iso(), expires_iso()),
            )
            conn.execute("INSERT INTO login_attempts(email,success,created_at) VALUES(?,1,?)", (email, now_iso()))
            audit(conn, user["id"], "login", "user", user["id"])
        response_user = public_user(user)
        response = JSONResponse({"user": response_user, "csrf_token": csrf, "mfa_setup_required": user["role"] in MANAGEMENT and not user["mfa_enabled"]})
        response.set_cookie("portal_session", session_id, httponly=True, samesite="lax", secure=settings.cookie_secure, path="/", max_age=14 * 24 * 3600)
        return response

    @app.post("/api/logout")
    def logout(request: Request, user: dict = Depends(session_user)):
        with database.session() as conn:
            conn.execute("DELETE FROM sessions WHERE id=?", (user["session_id"],))
            audit(conn, user["id"], "logout", "user", user["id"])
        response = JSONResponse({"ok": True})
        response.delete_cookie("portal_session", path="/")
        return response

    @app.get("/api/me")
    def me(user: dict = Depends(session_user)):
        return {"user": public_user(user), "labels": settings.labels.as_dict(),
                "mfa_setup_required": user["role"] in MANAGEMENT and not user["mfa_enabled"]}

    @app.post("/api/mfa/setup")
    def mfa_setup(user: dict = Depends(session_user)):
        if user["role"] not in MANAGEMENT and user["role"] != "staff":
            raise HTTPException(403, t("error.mfaStaff"))
        secret = new_mfa_secret()
        with database.session() as conn:
            conn.execute("UPDATE users SET mfa_secret=?, mfa_enabled=0 WHERE id=?", (seal(secret), user["id"]))
            audit(conn, user["id"], "mfa_setup", "user", user["id"])
        return {"secret": secret, "issuer": settings.business_name}

    @app.post("/api/mfa/confirm")
    def mfa_confirm(payload: CodeIn, user: dict = Depends(session_user)):
        with database.session() as conn:
            row = conn.execute("SELECT mfa_secret FROM users WHERE id=?", (user["id"],)).fetchone()
            secret = unseal(row["mfa_secret"]) if row and row["mfa_secret"] else ""
            if not secret or not totp_ok(secret, payload.code):
                raise HTTPException(400, t("error.codeRejected"))
            conn.execute("UPDATE users SET mfa_enabled=1 WHERE id=?", (user["id"],))
            audit(conn, user["id"], "mfa_confirm", "user", user["id"])
        return {"mfa_enabled": True}

    @app.post("/api/mfa/disable")
    def mfa_disable(user: dict = Depends(session_user)):
        if user["role"] in MANAGEMENT:
            raise HTTPException(409, t("error.mfaLocked"))
        with database.session() as conn:
            conn.execute("UPDATE users SET mfa_enabled=0, mfa_secret=NULL WHERE id=?", (user["id"],))
            audit(conn, user["id"], "mfa_disable", "user", user["id"])
        return {"mfa_enabled": False}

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
        with database.session() as conn:
            if user["role"] == "staff":
                rows = conn.execute("SELECT * FROM rosters WHERE staff_id=? AND status='published' ORDER BY shift_date", (user["id"],)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM rosters ORDER BY shift_date, id").fetchall()
        return {"shifts": rows}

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
        with database.session() as conn:
            open_row = conn.execute("SELECT id FROM time_entries WHERE staff_id=? AND clock_out IS NULL", (user["id"],)).fetchone()
            if payload.action == "in":
                if open_row:
                    raise HTTPException(409, t("error.alreadyIn"))
                try:
                    ident = conn.execute(
                        "INSERT INTO time_entries(staff_id,clock_in,clock_out,status) VALUES(?,?,NULL,'open')",
                        (user["id"], now_iso()),
                    ).lastrowid
                except Conflict as exc:
                    raise HTTPException(409, t("error.alreadyIn")) from exc
                audit(conn, user["id"], "clock_in", "time_entry", ident)
                return {"id": ident, "status": "open"}
            if not open_row:
                raise HTTPException(409, t("error.notIn"))
            conn.execute("UPDATE time_entries SET clock_out=?, status='closed' WHERE id=?", (now_iso(), open_row["id"]))
            audit(conn, user["id"], "clock_out", "time_entry", open_row["id"])
        return {"id": open_row["id"], "status": "closed"}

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

    @app.get("/api/invoices")
    def list_invoices(user: dict = Depends(session_user)):
        if user["role"] == "staff":
            raise HTTPException(403, t("error.invoicesLimited"))
        with database.session() as conn:
            if user["role"] == "family":
                rows = conn.execute(
                    """SELECT i.id, i.description, i.amount_cents, i.status, i.created_at, i.sent_at,
                              COALESCE(p.payment_url, '') AS payment_url, COALESCE(p.payment_note, '') AS payment_note
                       FROM invoices i LEFT JOIN invoice_payments p ON p.invoice_id=i.id
                       WHERE i.family_id=? ORDER BY i.id DESC""",
                    (user["id"],),
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT i.*, COALESCE(p.payment_url, '') AS payment_url, COALESCE(p.payment_note, '') AS payment_note
                       FROM invoices i LEFT JOIN invoice_payments p ON p.invoice_id=i.id
                       ORDER BY i.id DESC"""
                ).fetchall()
            if not settings.payments_enabled:
                for row in rows:
                    row["payment_url"] = ""
                    row["payment_note"] = ""
        return {"invoices": rows, "currency": settings.currency, "payments_enabled": settings.payments_enabled}

    @app.post("/api/invoices")
    def create_invoice(payload: InvoiceIn, user: dict = Depends(management)):
        with database.session() as conn:
            family = conn.execute("SELECT id FROM users WHERE id=? AND role='family' AND active=1", (payload.family_id,)).fetchone()
            if not family:
                raise HTTPException(404, t("error.familyMissing"))
            ident = conn.execute(
                """INSERT INTO invoices(family_id,description,amount_cents,status,created_by,created_at)
                   VALUES(?,?,?,'draft',?,?)""",
                (payload.family_id, payload.description, payload.amount_cents, user["id"], now_iso()),
            ).lastrowid
            audit(conn, user["id"], "draft_invoice", "invoice", ident)
        return {"id": ident, "status": "draft"}

    @app.post("/api/invoices/{invoice_id}/approve")
    def approve_invoice(invoice_id: int, user: dict = Depends(management)):
        with database.session() as conn:
            row = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
            if not row:
                raise HTTPException(404, t("error.invoiceMissing"))
            if row["status"] != "draft":
                raise HTTPException(409, t("error.invoiceDraft"))
            conn.execute("UPDATE invoices SET status='approved', approved_by=?, approved_at=? WHERE id=?", (user["id"], now_iso(), invoice_id))
            audit(conn, user["id"], "approve_invoice", "invoice", invoice_id)
        return {"id": invoice_id, "status": "approved"}

    @app.post("/api/invoices/{invoice_id}/send")
    def send_invoice(invoice_id: int, user: dict = Depends(management)):
        with database.session() as conn:
            row = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
            if not row:
                raise HTTPException(404, t("error.invoiceMissing"))
            if row["status"] != "approved":
                raise HTTPException(409, t("error.invoiceApproveFirst"))
            family = conn.execute("SELECT id, email, first_name, last_name FROM users WHERE id=?", (row["family_id"],)).fetchone()
            try:
                pushed = app.state.xero.push_approved_invoice(dict(row), dict(family))
            except XeroNotConfigured as exc:
                raise HTTPException(409, str(exc)) from exc
            conn.execute(
                "UPDATE invoices SET status='issued', sent_at=?, provider=?, provider_id=? WHERE id=?",
                (now_iso(), pushed["provider"], pushed["provider_id"], invoice_id),
            )
            audit(conn, user["id"], "send_invoice", "invoice", invoice_id, pushed["provider_status"])
        return {"id": invoice_id, "status": "issued", **pushed}

    @app.get("/api/audit")
    def audit_feed(user: dict = Depends(management)):
        with database.session() as conn:
            rows = conn.execute("SELECT id,user_id,action,entity_type,entity_id,detail,created_at FROM audit_log ORDER BY id DESC LIMIT 100").fetchall()
        return {"events": rows}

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
                metrics = [
                    metric(word("participant_plural"), people),
                    metric(t("home.confirmedPlaces"), places),
                    metric(t("booking.waitlist"), waiting),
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
    def demo_enter(payload: DemoEnterIn):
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
        session_id, csrf = new_token(32), new_token(24)
        with database.session() as conn:
            conn.execute(
                "INSERT INTO sessions(id,user_id,csrf_token,created_at,expires_at) VALUES(?,?,?,?,?)",
                (session_digest(session_id), user["id"], csrf, now_iso(), expires_iso()),
            )
            audit(conn, user["id"], "demo_enter", "user", user["id"], payload.role)
        response = JSONResponse({"user": public_user(user), "csrf_token": csrf, "mfa_setup_required": False})
        response.set_cookie("portal_session", session_id, httponly=True, samesite="lax", secure=settings.cookie_secure, path="/", max_age=14 * 24 * 3600)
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
    def public_open_times(weeks: int = 4):
        with database.session() as conn:
            policy = policy_payload(conn)
            times = booking_service.open_times(conn, region_settings(conn)["time_zone"], weeks, policy)
        return {"times": times, "policy": policy}

    @app.get("/api/open-times")
    def member_open_times(weeks: int = 4, user: dict = Depends(session_user)):
        with database.session() as conn:
            policy = policy_payload(conn)
            listed = dict(policy)
            listed["public_enabled"] = True
            times = booking_service.open_times(conn, region_settings(conn)["time_zone"], weeks, listed)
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
                delivery = deliver_due(conn)
                audit(conn, None, "cancel_booking", "booking", result["id"], "token")
                result["delivery"] = delivery["delivery"]
                return result
        return http_call(run)

    @app.get("/api/bookings")
    def get_bookings(user: dict = Depends(session_user)):
        with database.session() as conn:
            rows = booking_service.list_bookings(conn, role=user["role"], user_id=user["id"], tz_name=region_settings(conn)["time_zone"])
        return {"bookings": rows}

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
                audit(conn, user["id"], "booking_attended", "booking", booking_id)
                return result
        return http_call(run)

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

    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

    @app.get("/")
    def home():
        return FileResponse(ROOT / "static" / "index.html")

    return app
