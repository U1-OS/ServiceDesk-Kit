"""Mandatory two-factor: authenticator apps, passkeys, recovery codes, trusted devices and email codes."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from .db import audit
from .security import now_iso

RECOVERY_COUNT = 10
RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
DEVICE_DAYS = 30
DEVICE_COOKIE = "portal_device"
CODE_FAILURE_LIMIT = 5
CODE_WINDOW_MINUTES = 15
EMAIL_CODE_MINUTES = 10


def otpauth_uri(secret: str, account: str, issuer: str) -> str:
    label = quote(f"{issuer}:{account}", safe="")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer, safe='')}&algorithm=SHA1&digits=6&period=30"


def qr_svg(data: str) -> str:
    """Inline SVG QR code, rendered on the server so the secret never goes to a third-party QR service."""
    import segno
    return segno.make(data, error="m").svg_inline(scale=5, border=2, dark="#0b0c1a", light="#ffffff", omitsize=True)


def _pepper(secret: str, value: str) -> str:
    return hmac.new(secret.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def normalise_recovery(code: str) -> str:
    return "".join(ch for ch in (code or "").lower() if ch.isalnum())


def new_recovery_codes(conn, user_id: int, secret: str) -> list[str]:
    conn.execute("DELETE FROM mfa_recovery_codes WHERE user_id=?", (user_id,))
    codes = []
    for _ in range(RECOVERY_COUNT):
        raw = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(10))
        codes.append(f"{raw[:5]}-{raw[5:]}")
        conn.execute("INSERT INTO mfa_recovery_codes(user_id,code_hash,created_at) VALUES(?,?,?)",
                     (user_id, _pepper(secret, raw), now_iso()))
    return codes


def use_recovery_code(conn, user_id: int, code: str, secret: str) -> bool:
    cleaned = normalise_recovery(code)
    if len(cleaned) != 10:
        return False
    digest = _pepper(secret, cleaned)
    match = None
    for row in conn.execute("SELECT id, code_hash FROM mfa_recovery_codes WHERE user_id=? AND used_at IS NULL", (user_id,)).fetchall():
        if hmac.compare_digest(row["code_hash"], digest):
            match = row["id"]
    if match is None:
        return False
    conn.execute("UPDATE mfa_recovery_codes SET used_at=? WHERE id=?", (now_iso(), match))
    return True


def recovery_left(conn, user_id: int) -> int:
    return conn.execute("SELECT COUNT(*) AS n FROM mfa_recovery_codes WHERE user_id=? AND used_at IS NULL", (user_id,)).fetchone()["n"]


# --- Rate limits --------------------------------------------------------------

def _key(user_id: int) -> str:
    return f"mfa:{user_id}"


def too_many_failures(conn, user_id: int) -> bool:
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=CODE_WINDOW_MINUTES)).isoformat()
    return conn.execute(
        "SELECT COUNT(*) AS n FROM login_attempts WHERE email=? AND success=0 AND created_at>?",
        (_key(user_id), cutoff),
    ).fetchone()["n"] >= CODE_FAILURE_LIMIT


def note_code(conn, user_id: int, success: bool) -> None:
    conn.execute("INSERT INTO login_attempts(email,success,created_at) VALUES(?,?,?)", (_key(user_id), 1 if success else 0, now_iso()))


# --- Remember this device -----------------------------------------------------

def _device_sig(secret: str, body: str) -> str:
    return base64.urlsafe_b64encode(hmac.new(secret.encode(), ("device|" + body).encode(), hashlib.sha256).digest()).decode().rstrip("=")


def issue_device(conn, user_id: int, secret: str, label: str = "") -> str:
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(days=DEVICE_DAYS)).isoformat()
    conn.execute("INSERT INTO trusted_devices(user_id,token_hash,label,created_at,expires_at) VALUES(?,?,?,?,?)",
                 (user_id, hashlib.sha256(token.encode()).hexdigest(), label[:120], now_iso(), expires))
    body = f"{user_id}.{token}"
    return f"{body}.{_device_sig(secret, body)}"


def device_trusted(conn, cookie: str | None, user_id: int, secret: str) -> bool:
    if not cookie or cookie.count(".") != 2 or len(cookie) > 300:
        return False
    uid, token, sig = cookie.split(".")
    body = f"{uid}.{token}"
    if not hmac.compare_digest(sig, _device_sig(secret, body)) or uid != str(user_id):
        return False
    row = conn.execute("SELECT expires_at FROM trusted_devices WHERE token_hash=? AND user_id=?",
                       (hashlib.sha256(token.encode()).hexdigest(), user_id)).fetchone()
    return bool(row) and row["expires_at"] > now_iso()


# --- Reset --------------------------------------------------------------------

def reset_user(conn, user_id: int, *, actor_id: int) -> None:
    conn.execute("UPDATE users SET mfa_enabled=0, mfa_secret=NULL, mfa_pending_secret=NULL WHERE id=?", (user_id,))
    conn.execute("DELETE FROM mfa_recovery_codes WHERE user_id=?", (user_id,))
    conn.execute("DELETE FROM webauthn_credentials WHERE user_id=?", (user_id,))
    conn.execute("DELETE FROM trusted_devices WHERE user_id=?", (user_id,))
    conn.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
    audit(conn, actor_id, "mfa_reset", "user", user_id)


def enrolled(conn, user: dict) -> bool:
    if user.get("mfa_enabled"):
        return True
    return bool(conn.execute("SELECT 1 FROM webauthn_credentials WHERE user_id=? LIMIT 1", (user["id"],)).fetchone())


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def unb64url(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
