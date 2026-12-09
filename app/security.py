"""Sessions, password hashing, CSRF comparison and authenticator codes."""
from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import re
import secrets
import struct
import time
from datetime import datetime, timedelta, timezone

PBKDF2_ITERATIONS = 600_000
_REQ_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def clean_request_id(raw: str | None) -> str:
    candidate = (raw or "").strip()
    if candidate and _REQ_ID_RE.fullmatch(candidate):
        return candidate
    return secrets.token_hex(12)


def _in_trusted_proxy(addr: str, networks: list) -> bool:
    try:
        ip = ipaddress.ip_address(addr.strip())
    except ValueError:
        return False
    return any(ip in net for net in networks)


def resolve_client_ip(remote_host: str | None, forwarded_for: str | None = None, trusted_proxies: str = "") -> str:
    """Resolve real client IP, honouring X-Forwarded-For only when the direct peer is configured in trusted_proxies."""
    peer = (remote_host or "").strip() or "unknown"
    if not forwarded_for or not trusted_proxies:
        return peer[:64]
    nets = []
    for raw_net in trusted_proxies.split(","):
        token = raw_net.strip()
        if not token:
            continue
        try:
            nets.append(ipaddress.ip_network(token, strict=False))
        except ValueError:
            continue
    if not nets or not _in_trusted_proxy(peer, nets):
        return peer[:64]
    hops = [h.strip() for h in forwarded_for.split(",") if h.strip()]
    for hop in reversed(hops):
        if not _in_trusted_proxy(hop, nets):
            return hop[:64]
    return (hops[0] if hops else peer)[:64]


def csv_safe_cell(value) -> str:
    """Neutralize spreadsheet formula triggers without altering ordinary numbers."""
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r") and not text.lstrip("-").replace(".", "", 1).isdigit():
        return "'" + text
    return text


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def expires_iso(days: int = 14) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def password_hash(password: str, iterations: int = PBKDF2_ITERATIONS) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=32)
    return "pbkdf2_sha256${}${}${}".format(
        iterations,
        base64.urlsafe_b64encode(salt).decode("ascii"),
        base64.urlsafe_b64encode(digest).decode("ascii"),
    )


def password_verify(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_b64, digest_b64 = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.urlsafe_b64decode(salt_b64.encode("ascii"))
        expected = base64.urlsafe_b64decode(digest_b64.encode("ascii"))
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations), dklen=len(expected))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def new_mfa_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp(secret: str, at: float | None = None, step: int = 30, digits: int = 6) -> str:
    moment = time.time() if at is None else at
    padded = secret.upper() + "=" * ((8 - len(secret) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    counter = int(moment // step)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{code % (10 ** digits):0{digits}d}"


def totp_ok(secret: str, code: str, window: int = 1) -> bool:
    if not code or not code.isdigit() or len(code) != 6:
        return False
    now = time.time()
    return any(hmac.compare_digest(totp(secret, now + shift * 30), code) for shift in range(-window, window + 1))


def tokens_match(presented: str | None, expected: str | None) -> bool:
    if not presented or not expected or not presented.isascii():
        return False
    return hmac.compare_digest(presented, expected)


def session_digest(token: str) -> str:
    """Store this, not the cookie value, so a database copy is not a set of live sessions."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
