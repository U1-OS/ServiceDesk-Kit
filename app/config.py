"""Buyer configuration. Branding and words come from one JSON file plus the environment."""
from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER_SECRETS = {
    "",
    "replace-with-another-unique-secret-at-least-32-chars",
    "replace-me",
    "changeme",
    "replace-with-a-unique-secret-at-least-32-chars",
    "replace-me-for-any-shared-deploy",
}


@dataclass
class Labels:
    participant: str = "Client"
    participant_plural: str = "Clients"
    level: str = "Service"
    session: str = "Appointment"
    session_plural: str = "Appointments"
    family: str = "Client"
    staff: str = "Staff"
    manager: str = "Manager"
    owner: str = "Owner"

    def as_dict(self) -> dict[str, str]:
        return {
            "participant": self.participant,
            "participant_plural": self.participant_plural,
            "level": self.level,
            "session": self.session,
            "session_plural": self.session_plural,
            "family": self.family,
            "staff": self.staff,
            "manager": self.manager,
            "owner": self.owner,
        }


@dataclass
class Settings:
    business_name: str
    tagline: str
    logo: str
    colours: dict
    contact: dict
    currency: str
    timezone: str
    labels: Labels
    xero_enabled: bool
    xero_client_id: str
    xero_client_secret: str
    smtp_host: str
    smtp_port: int
    smtp_username: str
    smtp_password: str
    smtp_from: str
    smtp_tls: bool
    payments_enabled: bool
    payment_mode: str
    payment_link: str
    payment_instructions: str
    stripe_payment_link: str
    database_url: str
    sqlite_path: Path
    session_secret: str
    demo: bool
    environment: str
    cookie_secure: bool
    data_key: str
    smtp_ssl: bool = False
    sms_provider: str = "off"
    sms_channel: str = "sms"
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from: str = ""
    sms_webhook_url: str = ""
    sms_webhook_secret: str = ""
    outbound_interval_seconds: int = 60
    public_url: str = ""
    xero_redirect_uri: str = ""
    xero_account_code: str = "200"
    xero_tax_type_taxable: str = ""
    xero_tax_type_free: str = ""
    xero_invoice_status: str = "DRAFT"
    password_iterations: int = 600_000
    config_path: Path = field(default=ROOT / "config.example.json")
    google_client_id: str = ""
    google_client_secret: str = ""
    apple_client_id: str = ""
    apple_team_id: str = ""
    apple_key_id: str = ""
    apple_private_key: str = ""
    client_signup: bool = True
    webauthn_rp_id: str = ""
    stripe_checkout_enabled: bool = False
    trusted_proxies: str = ""

    @property
    def google_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def apple_enabled(self) -> bool:
        return bool(self.apple_client_id and self.apple_team_id and self.apple_key_id and self.apple_private_key)

    @property
    def email_signup_enabled(self) -> bool:
        """Clients can create a password account only when verification email can actually be delivered."""
        return self.client_signup and (bool(self.smtp_host and self.smtp_from) or self.demo)

    def public_config(self) -> dict:
        return {
            "business_name": self.business_name,
            "tagline": self.tagline,
            "logo": self.logo,
            "colours": self.colours,
            "contact": self.contact,
            "currency": self.currency,
            "timezone": self.timezone,
            "labels": self.labels.as_dict(),
            "xero_enabled": self.xero_enabled,
            "demo": self.demo,
            "payments_enabled": self.payments_enabled,
            "mailer_configured": bool(self.smtp_host and self.smtp_from),
            "sign_in": {
                "google": self.google_enabled,
                "apple": self.apple_enabled,
                "email_signup": self.email_signup_enabled,
                "client_signup": self.client_signup,
            },
        }


def _flag(name: str, default: str = "false") -> bool:
    return os.environ.get(name, default).strip().lower() in {"1", "true", "yes", "on"}


def _data_key(environment: str, secret: str, generated_session_secret: bool, sqlite_path: Path) -> str:
    explicit = os.environ.get("KIT_DATA_KEY", "").strip()
    if environment == "production":
        if explicit in PLACEHOLDER_SECRETS or len(explicit) < 32:
            raise RuntimeError("Set KIT_DATA_KEY to a unique value of at least 32 characters and keep a backup. It encrypts care notes.")
        return explicit
    if explicit and explicit not in PLACEHOLDER_SECRETS and len(explicit) >= 16:
        return explicit
    if secret and not generated_session_secret:
        return "derived-from-session:" + secret
    key_path = sqlite_path.with_name(sqlite_path.name + ".data-key")
    if key_path.is_file():
        stored = key_path.read_text().strip()
        if len(stored) >= 16:
            return stored
    key_path.parent.mkdir(parents=True, exist_ok=True)
    generated = secrets.token_urlsafe(32)
    key_path.write_text(generated + "\n")
    try:
        key_path.chmod(0o600)
    except OSError:
        pass
    return generated


def _apple_key() -> str:
    """The .p8 key, either pasted into the environment (newlines as \\n are fine) or read from a file path."""
    inline = os.environ.get("KIT_APPLE_PRIVATE_KEY", "").strip()
    if inline:
        return inline.replace("\\n", "\n")
    path = os.environ.get("KIT_APPLE_PRIVATE_KEY_PATH", "").strip()
    if path and Path(path).is_file():
        return Path(path).read_text().strip()
    return ""


def load_settings() -> Settings:
    config_path = Path(os.environ.get("KIT_CONFIG", ROOT / "config.example.json"))
    if not config_path.is_file():
        raise RuntimeError(f"Config file not found: {config_path}")
    raw = json.loads(config_path.read_text())
    labels = Labels(**{**Labels().as_dict(), **(raw.get("labels") or {})})
    environment = os.environ.get("KIT_ENV", "development").strip().lower()
    demo = _flag("KIT_DEMO", "false")
    if environment == "production" and demo:
        raise RuntimeError("Demo mode cannot run when KIT_ENV=production")
    secret = os.environ.get("KIT_SESSION_SECRET", "")
    generated_session_secret = False
    if environment == "production" or not demo:
        if secret in PLACEHOLDER_SECRETS or len(secret) < 32:
            raise RuntimeError("Set KIT_SESSION_SECRET to a unique value of at least 32 characters")
    elif secret in PLACEHOLDER_SECRETS:
        secret = secrets.token_urlsafe(32)
        generated_session_secret = True
    xero_enabled = _flag("KIT_XERO_ENABLED", "true" if raw.get("xero_enabled") else "false")
    payment_mode = os.environ.get("KIT_PAYMENT_MODE", "off").strip().lower()
    if payment_mode not in {"off", "stripe", "link"}:
        payment_mode = "off"
    try:
        smtp_port = int(os.environ.get("KIT_SMTP_PORT", "587"))
    except ValueError:
        smtp_port = 587
    database_url = os.environ.get("KIT_DATABASE_URL") or os.environ.get("DATABASE_URL") or ""
    sqlite_path = Path(os.environ.get("KIT_SQLITE_PATH", ROOT / "data" / "portal.db"))
    iterations = int(os.environ.get("KIT_PASSWORD_ITERATIONS", "600000"))
    sms_provider = os.environ.get("KIT_SMS_PROVIDER", "off").strip().lower()
    if sms_provider not in {"off", "twilio", "webhook"}:
        sms_provider = "off"
    sms_channel = os.environ.get("KIT_SMS_CHANNEL", "sms").strip().lower()
    if sms_channel not in {"sms", "whatsapp"}:
        sms_channel = "sms"
    try:
        interval = max(0, int(os.environ.get("KIT_OUTBOUND_INTERVAL_SECONDS", "60")))
    except ValueError:
        interval = 60
    public_url = os.environ.get("KIT_PUBLIC_URL", "").strip().rstrip("/")
    xero_status = os.environ.get("KIT_XERO_INVOICE_STATUS", "DRAFT").strip().upper()
    if xero_status not in {"DRAFT", "SUBMITTED", "AUTHORISED"}:
        xero_status = "DRAFT"
    if iterations < 100_000 and environment == "production":
        raise RuntimeError("Production password hashing must use at least 100000 iterations")
    return Settings(
        business_name=os.environ.get("KIT_BUSINESS_NAME", raw.get("business_name") or "Lesson Studio"),
        tagline=raw.get("tagline") or "",
        logo=raw.get("logo") or "/static/logo.svg",
        colours=raw.get("colours") or {},
        contact=raw.get("contact") or {},
        currency=os.environ.get("KIT_CURRENCY", raw.get("currency") or "AUD"),
        timezone=os.environ.get("KIT_TIMEZONE", raw.get("timezone") or "UTC"),
        labels=labels,
        xero_enabled=xero_enabled,
        xero_client_id=os.environ.get("KIT_XERO_CLIENT_ID", ""),
        xero_client_secret=os.environ.get("KIT_XERO_CLIENT_SECRET", ""),
        smtp_host=os.environ.get("KIT_SMTP_HOST", "").strip(),
        smtp_port=smtp_port,
        smtp_username=os.environ.get("KIT_SMTP_USERNAME", "").strip(),
        smtp_password=os.environ.get("KIT_SMTP_PASSWORD", ""),
        smtp_from=os.environ.get("KIT_SMTP_FROM", "").strip(),
        smtp_tls=_flag("KIT_SMTP_TLS", "true"),
        payments_enabled=_flag("KIT_PAYMENTS_ENABLED", "false"),
        payment_mode=payment_mode,
        payment_link=os.environ.get("KIT_PAYMENT_LINK", "").strip(),
        payment_instructions=os.environ.get("KIT_PAYMENT_INSTRUCTIONS", "").strip(),
        stripe_payment_link=os.environ.get("KIT_STRIPE_PAYMENT_LINK", "").strip(),
        database_url=database_url,
        sqlite_path=sqlite_path,
        session_secret=secret,
        demo=demo,
        environment=environment,
        cookie_secure=_flag("KIT_COOKIE_SECURE", "true" if environment == "production" else "false"),
        data_key=_data_key(environment, secret, generated_session_secret, sqlite_path),
        smtp_ssl=_flag("KIT_SMTP_SSL", "true" if smtp_port == 465 else "false"),
        sms_provider=sms_provider,
        sms_channel=sms_channel,
        twilio_account_sid=os.environ.get("KIT_TWILIO_ACCOUNT_SID", "").strip(),
        twilio_auth_token=os.environ.get("KIT_TWILIO_AUTH_TOKEN", "").strip(),
        twilio_from=os.environ.get("KIT_TWILIO_FROM", "").strip(),
        sms_webhook_url=os.environ.get("KIT_SMS_WEBHOOK_URL", "").strip(),
        sms_webhook_secret=os.environ.get("KIT_SMS_WEBHOOK_SECRET", ""),
        outbound_interval_seconds=interval,
        public_url=public_url,
        xero_redirect_uri=os.environ.get("KIT_XERO_REDIRECT_URI", "").strip() or (public_url + "/xero/callback" if public_url else ""),
        xero_account_code=os.environ.get("KIT_XERO_ACCOUNT_CODE", "200").strip() or "200",
        xero_tax_type_taxable=os.environ.get("KIT_XERO_TAX_TYPE_TAXABLE", "").strip(),
        xero_tax_type_free=os.environ.get("KIT_XERO_TAX_TYPE_FREE", "").strip(),
        xero_invoice_status=xero_status,
        password_iterations=iterations,
        config_path=config_path,
        google_client_id=os.environ.get("KIT_GOOGLE_CLIENT_ID", "").strip(),
        google_client_secret=os.environ.get("KIT_GOOGLE_CLIENT_SECRET", "").strip(),
        apple_client_id=os.environ.get("KIT_APPLE_CLIENT_ID", "").strip(),
        apple_team_id=os.environ.get("KIT_APPLE_TEAM_ID", "").strip(),
        apple_key_id=os.environ.get("KIT_APPLE_KEY_ID", "").strip(),
        apple_private_key=_apple_key(),
        client_signup=_flag("KIT_CLIENT_SIGNUP", "true"),
        webauthn_rp_id=os.environ.get("KIT_WEBAUTHN_RP_ID", "").strip(),
        trusted_proxies=os.environ.get("KIT_TRUSTED_PROXIES", "").strip(),
    )
