"""One client, many ways in: Google, Apple and email + password.

The rules, in one place so they can be tested on their own:

* A Google or Apple account is identified by (provider, subject). Once linked, it always
  opens the same client account, whatever email the provider reports later.
* A new provider sign-in whose email the provider has VERIFIED, and which matches an
  existing client (owner-created, signed up earlier, or a guest booker), is linked to
  that client automatically, so bookings, invoices and credits are already there.
* An unverified email never links anything. The person must click a link sent to the
  existing account's address first. Staff, manager and owner accounts are never
  auto-linked either; they link from their profile or by email link.
* Apple private relay addresses (@privaterelay.appleid.com) rarely match an existing
  account, so the details step lets the client claim their usual address by email link.
* Every link, unlink and merge goes into the audit log.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .db import audit
from .i18n import canonical
from .oidc import ProviderProfile, is_relay_email
from .security import new_token, now_iso

UNUSABLE_PASSWORD = "!"
PROFILE_FIELDS = ("first_name", "last_name", "avatar_url")


class LinkError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass
class Outcome:
    kind: str  # existing | linked | created | verify_email | signup_closed | no_email | inactive
    user_id: int | None = None
    target_email: str = ""


def has_password(user: dict) -> bool:
    return str(user.get("password_hash") or "").startswith("pbkdf2_sha256$")


def find_identity(conn, provider: str, subject: str):
    return conn.execute("SELECT * FROM auth_identities WHERE provider=? AND subject=?", (provider, subject)).fetchone()


def user_by_email(conn, email: str):
    if not email:
        return None
    row = conn.execute("SELECT * FROM users WHERE email=?", (email.lower(),)).fetchone()
    if row:
        return row
    linked = conn.execute(
        """SELECT u.* FROM auth_identities i JOIN users u ON u.id=i.user_id
           WHERE i.email=? AND i.email_verified=1 ORDER BY i.id LIMIT 1""",
        (email.lower(),),
    ).fetchone()
    return linked


def methods(conn, user_id: int) -> list[dict]:
    user = conn.execute("SELECT email, password_hash FROM users WHERE id=?", (user_id,)).fetchone()
    found = []
    if user and has_password(user):
        found.append({"id": "password", "provider": "email", "email": user["email"], "private_relay": False,
                      "created_at": None, "last_used_at": None})
    for row in conn.execute(
        "SELECT id, provider, email, private_relay, created_at, last_used_at FROM auth_identities WHERE user_id=? ORDER BY id",
        (user_id,),
    ).fetchall():
        found.append({"id": str(row["id"]), "provider": row["provider"], "email": row["email"],
                      "private_relay": bool(row["private_relay"]), "created_at": row["created_at"],
                      "last_used_at": row["last_used_at"]})
    return found


def attach_guest_bookings(conn, user_id: int, email: str) -> int:
    """Guest bookings made with this (verified) email now show in the client's account."""
    if not email:
        return 0
    rows = conn.execute(
        "SELECT id FROM bookings WHERE family_id IS NULL AND participant_id IS NULL AND lower(guest_email)=?",
        (email.lower(),),
    ).fetchall()
    for row in rows:
        conn.execute("UPDATE bookings SET family_id=? WHERE id=?", (user_id, row["id"]))
    if rows:
        audit(conn, user_id, "guest_bookings_attached", "user", user_id, f"{len(rows)} booking(s)")
    return len(rows)


def _claims(user: dict) -> dict:
    try:
        return json.loads(user.get("profile_claims") or "{}") or {}
    except ValueError:
        return {}


def apply_profile(conn, user_id: int, profile: ProviderProfile) -> list[str]:
    """Fill blanks and follow provider changes, but never overwrite something the client edited.

    A field is refreshed only while it still holds exactly what the provider gave us last time
    (or is empty). Apple sends the name only once, so an empty Apple name changes nothing.
    """
    user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not user:
        return []
    claims = _claims(user)
    changed = []
    for name in PROFILE_FIELDS:
        incoming = (getattr(profile, name) or "").strip()
        if not incoming:
            continue
        current = (user.get(name) or "").strip()
        previous = claims.get(name)
        if current == "" or (previous is not None and current == previous):
            if current != incoming:
                conn.execute(f"UPDATE users SET {name}=? WHERE id=?", (incoming, user_id))  # noqa: S608 - fixed names
                changed.append(name)
        claims[name] = incoming
    locale = canonical(profile.locale) if profile.locale else None
    if locale:
        pref = conn.execute("SELECT locale FROM user_preferences WHERE user_id=?", (user_id,)).fetchone()
        current = pref["locale"] if pref else ""
        if not current or current == claims.get("locale"):
            if pref:
                conn.execute("UPDATE user_preferences SET locale=? WHERE user_id=?", (locale, user_id))
            else:
                conn.execute("INSERT INTO user_preferences(user_id, locale, time_zone) VALUES(?,?,'')", (user_id, locale))
            if current != locale:
                changed.append("locale")
        claims["locale"] = locale
    conn.execute("UPDATE users SET profile_claims=? WHERE id=?", (json.dumps(claims, sort_keys=True), user_id))
    return changed


def remember_edit(conn, user_id: int) -> None:
    """Called after the client saves their own details; nothing provider-side overrides them now."""
    user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    claims = _claims(user)
    for name in PROFILE_FIELDS:
        if name in claims and (user.get(name) or "") != claims[name]:
            claims[name] = None
    conn.execute("UPDATE users SET profile_claims=? WHERE id=?", (json.dumps(claims, sort_keys=True), user_id))


def create_client(conn, *, email: str, first_name: str, last_name: str = "", password_hash: str = UNUSABLE_PASSWORD,
                  email_verified: bool, details_confirmed: bool) -> int:
    return conn.execute(
        """INSERT INTO users(email,password_hash,role,first_name,last_name,phone,mfa_secret,mfa_enabled,active,created_at,
                             email_verified,details_confirmed)
           VALUES(?,?,'family',?,?,'',NULL,0,1,?,?,?)""",
        (email.lower(), password_hash, first_name or "", last_name or "", now_iso(),
         1 if email_verified else 0, 1 if details_confirmed else 0),
    ).lastrowid


def link_identity(conn, user_id: int, profile: ProviderProfile, *, actor_id: int | None, how: str) -> int:
    existing = find_identity(conn, profile.provider, profile.subject)
    if existing:
        if existing["user_id"] != user_id:
            raise LinkError("elsewhere")
        return existing["id"]
    identity_id = conn.execute(
        """INSERT INTO auth_identities(user_id,provider,subject,email,email_verified,private_relay,created_at,last_used_at)
           VALUES(?,?,?,?,?,?,?,?)""",
        (user_id, profile.provider, profile.subject, profile.email, 1 if profile.email_verified else 0,
         1 if profile.private_relay else 0, now_iso(), now_iso()),
    ).lastrowid
    audit(conn, actor_id, "identity_linked", "user", user_id, f"{profile.provider} ({how})")
    return identity_id


def touch_identity(conn, identity: dict, profile: ProviderProfile) -> None:
    conn.execute(
        "UPDATE auth_identities SET email=?, email_verified=?, private_relay=?, last_used_at=? WHERE id=?",
        (profile.email or identity["email"], 1 if profile.email_verified else 0, 1 if profile.private_relay else 0,
         now_iso(), identity["id"]),
    )


def unlink(conn, user_id: int, method_id: str, *, actor_id: int) -> str:
    current = methods(conn, user_id)
    if len(current) <= 1:
        raise LinkError("last")
    if method_id == "password":
        if not any(item["id"] == "password" for item in current):
            raise LinkError("missing")
        conn.execute("UPDATE users SET password_hash=? WHERE id=?", (UNUSABLE_PASSWORD, user_id))
        audit(conn, actor_id, "identity_unlinked", "user", user_id, "email password")
        return "email"
    row = conn.execute("SELECT * FROM auth_identities WHERE id=? AND user_id=?", (int(method_id), user_id)).fetchone()
    if not row:
        raise LinkError("missing")
    conn.execute("DELETE FROM auth_identities WHERE id=?", (row["id"],))
    audit(conn, actor_id, "identity_unlinked", "user", user_id, row["provider"])
    return row["provider"]


def resolve_sign_in(conn, profile: ProviderProfile, *, allow_signup: bool) -> Outcome:
    identity = find_identity(conn, profile.provider, profile.subject)
    if identity:
        user = conn.execute("SELECT * FROM users WHERE id=?", (identity["user_id"],)).fetchone()
        if not user or not user["active"]:
            return Outcome("inactive")
        touch_identity(conn, identity, profile)
        if profile.email_verified and profile.email == (user["email"] or "").lower() and not user.get("email_verified"):
            conn.execute("UPDATE users SET email_verified=1 WHERE id=?", (user["id"],))
            attach_guest_bookings(conn, user["id"], profile.email)
        apply_profile(conn, user["id"], profile)
        return Outcome("existing", user["id"])
    if not profile.email:
        return Outcome("no_email")
    match = user_by_email(conn, profile.email)
    if match:
        if not match["active"]:
            return Outcome("inactive")
        if profile.email_verified and match["role"] == "family":
            link_identity(conn, match["id"], profile, actor_id=match["id"], how="automatic: verified email match")
            if (match["email"] or "").lower() == profile.email:
                conn.execute("UPDATE users SET email_verified=1 WHERE id=?", (match["id"],))
            attach_guest_bookings(conn, match["id"], profile.email)
            apply_profile(conn, match["id"], profile)
            return Outcome("linked", match["id"])
        return Outcome("verify_email", match["id"], match["email"])
    if not allow_signup:
        return Outcome("signup_closed")
    user_id = create_client(conn, email=profile.email, first_name=profile.first_name, last_name=profile.last_name,
                            email_verified=profile.email_verified, details_confirmed=False)
    audit(conn, user_id, "client_signup", "user", user_id, profile.provider)
    link_identity(conn, user_id, profile, actor_id=user_id, how="new account")
    if profile.email_verified:
        attach_guest_bookings(conn, user_id, profile.email)
    apply_profile(conn, user_id, profile)
    return Outcome("created", user_id)


def merge_into(conn, source_id: int, target_id: int, *, actor_id: int) -> None:
    """Fold a brand-new relay-address account into the client's existing one after they proved the real address."""
    source = conn.execute("SELECT * FROM users WHERE id=?", (source_id,)).fetchone()
    target = conn.execute("SELECT * FROM users WHERE id=?", (target_id,)).fetchone()
    if not source or not target or source_id == target_id or source["role"] != "family" or target["role"] != "family":
        raise LinkError("merge")
    conn.execute("UPDATE auth_identities SET user_id=? WHERE user_id=?", (target_id, source_id))
    for table in ("participants", "bookings", "invoices", "credit_packs", "payments"):
        conn.execute(f"UPDATE {table} SET family_id=? WHERE family_id=?", (target_id, source_id))  # noqa: S608 - fixed names
    conn.execute(
        """DELETE FROM intake_submissions WHERE family_id=? AND template_id IN
           (SELECT template_id FROM intake_submissions WHERE family_id=?)""",
        (source_id, target_id),
    )
    conn.execute("UPDATE intake_submissions SET family_id=? WHERE family_id=?", (target_id, source_id))
    conn.execute("DELETE FROM sessions WHERE user_id=?", (source_id,))
    conn.execute("UPDATE users SET active=0 WHERE id=?", (source_id,))
    audit(conn, actor_id, "account_merged", "user", target_id, f"from user {source_id}")


# --- Email links ------------------------------------------------------------

def token_digest(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_email_token(conn, *, purpose: str, email: str, user_id: int | None = None, payload: dict | None = None,
                       minutes: int = 60, raw: str | None = None) -> str:
    raw = raw or new_token(32)
    expires = (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()
    conn.execute(
        "INSERT INTO email_tokens(purpose,token_hash,user_id,email,payload,created_at,expires_at) VALUES(?,?,?,?,?,?,?)",
        (purpose, token_digest(raw), user_id, email.lower(), json.dumps(payload or {}), now_iso(), expires),
    )
    return raw


def consume_email_token(conn, raw: str, purposes: tuple[str, ...]):
    if not raw or len(raw) > 200:
        return None
    row = conn.execute("SELECT * FROM email_tokens WHERE token_hash=?", (token_digest(raw),)).fetchone()
    if not row or row["purpose"] not in purposes or row["used_at"] or row["expires_at"] < now_iso():
        return None
    conn.execute("UPDATE email_tokens SET used_at=? WHERE id=? AND used_at IS NULL", (now_iso(), row["id"]))
    row = dict(row)
    try:
        row["payload"] = json.loads(row["payload"] or "{}")
    except ValueError:
        row["payload"] = {}
    return row


def recent_tokens(conn, email: str, purpose: str, minutes: int = 15) -> int:
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
    return conn.execute(
        "SELECT COUNT(*) AS n FROM email_tokens WHERE email=? AND purpose=? AND created_at>?",
        (email.lower(), purpose, cutoff),
    ).fetchone()["n"]


def profile_from_payload(data: dict) -> ProviderProfile:
    return ProviderProfile(
        provider=data.get("provider", ""), subject=data.get("subject", ""), email=data.get("email", ""),
        email_verified=bool(data.get("email_verified")), private_relay=bool(data.get("private_relay")),
        first_name=data.get("first_name", ""), last_name=data.get("last_name", ""),
        avatar_url=data.get("avatar_url", ""), locale=data.get("locale", ""),
    )


def profile_payload(profile: ProviderProfile) -> dict:
    return {"provider": profile.provider, "subject": profile.subject, "email": profile.email,
            "email_verified": profile.email_verified, "private_relay": profile.private_relay,
            "first_name": profile.first_name, "last_name": profile.last_name,
            "avatar_url": profile.avatar_url, "locale": profile.locale}


__all__ = [
    "Outcome", "LinkError", "UNUSABLE_PASSWORD", "has_password", "methods", "resolve_sign_in", "link_identity",
    "unlink", "apply_profile", "remember_edit", "attach_guest_bookings", "merge_into", "create_client",
    "create_email_token", "consume_email_token", "recent_tokens", "is_relay_email", "profile_payload",
    "profile_from_payload", "user_by_email", "find_identity",
]
