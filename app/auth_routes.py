"""Sign-in methods, account linking and mandatory two-factor, mounted onto the portal app.

Every account (owner, manager, staff and client) must enrol a second factor before the
portal opens. A sign-in (password, Google, Apple or an email link) only creates a
*pending* session; it becomes a full session after the second factor is checked, or
straight away on a device the person asked us to remember for 30 days.
"""
from __future__ import annotations

import json
import logging
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlparse

from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import identity as ident
from . import twofactor as mfa
from .db import Conflict, audit
from .i18n import canonical, t
from .oidc import AppleProvider, GoogleProvider, ProviderError
from .security import (expires_iso, new_mfa_secret, new_token, now_iso, password_hash, password_verify,
                       resolve_client_ip, session_digest, tokens_match, totp_ok)

log = logging.getLogger("portal.auth")

SESSION_COOKIE = "portal_session"
PENDING_MINUTES = 30
FULL_DAYS = 14
MFA_OPEN = {
    "/api/me", "/api/session", "/api/logout", "/api/me/details", "/api/me/preferences", "/api/auth/claim",
    "/api/mfa/setup", "/api/mfa/confirm", "/api/mfa/verify", "/api/mfa/email-code",
    "/api/mfa/passkey/register-options", "/api/mfa/passkey/register",
    "/api/mfa/passkey/options", "/api/mfa/passkey/verify",
}


def _email(value: str) -> str:
    lowered = (value or "").strip().lower()
    if lowered.count("@") != 1 or lowered.startswith("@") or lowered.endswith("@") or " " in lowered or len(lowered) > 254:
        raise ValueError("Enter a valid email address")
    return lowered


class SignupIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=200)
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(default="", max_length=80)

    _check = field_validator("email")(classmethod(lambda cls, value: _email(value)))


class TokenIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=10, max_length=200)


class ClaimIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: str = Field(min_length=3, max_length=254)

    _check = field_validator("email")(classmethod(lambda cls, value: _email(value)))


class DetailsIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(default="", max_length=80)
    phone: str = Field(default="", max_length=40)


class CodeIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    code: str = Field(min_length=6, max_length=6)


class VerifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    method: str = Field(default="totp", pattern="^(totp|recovery|email)$")
    code: str = Field(min_length=6, max_length=24)
    remember_device: bool = False


class PasskeyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    credential: dict
    name: str = Field(default="", max_length=60)
    remember_device: bool = False


class PasswordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=12, max_length=200)


class AuthSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    client_email_2fa: bool


def install(app, *, settings, database, seal, unseal, session_user, management, public_user):
    providers = {"google": GoogleProvider(settings), "apple": AppleProvider(settings)}
    app.state.auth_providers = providers
    app.state.dev_outbox = []

    # --- helpers ----------------------------------------------------------------

    def base_url(request: Request) -> str:
        return settings.public_url or str(request.base_url).rstrip("/")

    def redirect_uri(request: Request, provider: str) -> str:
        return f"{base_url(request)}/auth/{provider}/callback"

    def setting(conn, key: str, default: str = "") -> str:
        row = conn.execute("SELECT value FROM portal_settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def email_2fa_allowed(conn, user: dict) -> bool:
        return user["role"] == "family" and setting(conn, "client_email_2fa", "0") == "1" and (
            app.state.mailer.configured() or settings.demo)

    def cookie(response, name: str, value: str, *, max_age: int, path: str = "/", samesite: str = "lax", secure: bool | None = None):
        response.set_cookie(name, value, httponly=True, samesite=samesite, path=path, max_age=max_age,
                            secure=settings.cookie_secure if secure is None else secure)

    def state_payload(conn, user: dict, session: dict) -> dict:
        is_enrolled = mfa.enrolled(conn, user)
        verified = bool(session.get("mfa_verified"))
        if not user.get("details_confirmed", 1):
            step = "details"
        elif not is_enrolled:
            step = "mfa_setup"
        elif not verified:
            step = "mfa_challenge"
        else:
            step = "ready"
        passkeys = conn.execute("SELECT COUNT(*) AS n FROM webauthn_credentials WHERE user_id=?", (user["id"],)).fetchone()["n"]
        claims = {}
        try:
            claims = json.loads(user.get("profile_claims") or "{}") or {}
        except ValueError:
            claims = {}
        relay = ident.is_relay_email(user.get("email", ""))
        return {
            "user": {**public_user(user), "avatar_url": user.get("avatar_url") or "", "phone": user.get("phone") or "",
                     "email_verified": bool(user.get("email_verified")), "private_relay": relay},
            "csrf_token": session["csrf_token"],
            "next": step,
            "mfa_setup_required": step != "ready",
            "mfa": {"verified": verified, "enrolled": is_enrolled, "totp": bool(user.get("mfa_enabled")),
                    "passkeys": passkeys, "recovery_left": mfa.recovery_left(conn, user["id"]),
                    "email": email_2fa_allowed(conn, user)},
            "prefilled": sorted(k for k, v in claims.items() if v and k in ("first_name", "last_name", "avatar_url", "locale")),
            "relay": relay,
        }

    def load_user(conn, user_id: int) -> dict | None:
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        return dict(row) if row else None

    def begin_session(conn, request: Request, user: dict, method: str, *, verified: bool = False):
        """Create a pending session, or a full one when the factor was already checked or the device is remembered."""
        if not verified and mfa.enrolled(conn, user):
            verified = mfa.device_trusted(conn, request.cookies.get(mfa.DEVICE_COOKIE), user["id"], settings.session_secret)
            if verified:
                method += "+device"
        session_id, csrf = new_token(32), new_token(24)
        expires = expires_iso(FULL_DAYS) if verified else (datetime.now(timezone.utc) + timedelta(minutes=PENDING_MINUTES)).isoformat()
        ua = (request.headers.get("user-agent") or "")[:200]
        ip = resolve_client_ip(
            request.client.host if request.client else "",
            request.headers.get("x-forwarded-for"),
            getattr(settings, "trusted_proxies", ""),
        )
        conn.execute(
            "INSERT INTO sessions(id,user_id,csrf_token,created_at,expires_at,mfa_verified,auth_method,user_agent,ip_address) VALUES(?,?,?,?,?,?,?,?,?)",
            (session_digest(session_id), user["id"], csrf, now_iso(), expires, 1 if verified else 0, method, ua, ip),
        )
        audit(conn, user["id"], "login", "user", user["id"], method)
        session = {"csrf_token": csrf, "mfa_verified": 1 if verified else 0, "auth_method": method}
        return session_id, session

    def set_session_cookie(response, session_id: str):
        cookie(response, SESSION_COOKIE, session_id, max_age=FULL_DAYS * 24 * 3600)

    def elevate(conn, user: dict, current: dict, remember: bool, request: Request, how: str):
        """Second factor passed: rotate the session id (no fixation) and make it a full session.

        Returns the new session view plus the cookies the caller must set on its response.
        """
        session_id, csrf = new_token(32), new_token(24)
        conn.execute("UPDATE sessions SET id=?, csrf_token=?, mfa_verified=1, expires_at=?, mfa_challenge='' WHERE id=?",
                     (session_digest(session_id), csrf, expires_iso(FULL_DAYS), current["session_id"]))
        cookies = [(SESSION_COOKIE, session_id, FULL_DAYS * 24 * 3600)]
        if remember:
            label = (request.headers.get("user-agent") or "")[:120]
            value = mfa.issue_device(conn, user["id"], settings.session_secret, label)
            cookies.append((mfa.DEVICE_COOKIE, value, mfa.DEVICE_DAYS * 24 * 3600))
        audit(conn, user["id"], "mfa_verified", "user", user["id"], how)
        return {**current, "csrf_token": csrf, "mfa_verified": 1}, cookies

    def respond(body: dict, cookies: list) -> JSONResponse:
        response = JSONResponse(body)
        for name, value, age in cookies:
            cookie(response, name, value, max_age=age)
        return response

    def send_email(conn, *, to: str, subject: str, body: str, kind: str, dev_link: str = "") -> dict:
        """Send now (sign-in mail cannot wait for the queue). The queue row keeps a redacted copy only."""
        result = {"sent": False}
        if app.state.mailer.configured():
            status, detail = "sent", ""
            try:
                app.state.mailer.deliver({"to_address": to, "subject": subject, "body": body})
                result["sent"] = True
            except Exception as exc:  # noqa: BLE001 - mail outages must not leak the link or crash sign-in
                status, detail = "failed", type(exc).__name__
                log.warning("Sign-in email to a client failed: %s", detail)
            conn.execute(
                """INSERT INTO outbound_messages(channel,kind,to_address,subject,body,status,booking_id,scheduled_for,created_at,sent_at,detail)
                   VALUES('email',?,?,?,?,?,NULL,?,?,?,?)""",
                (kind, to, subject, t("signin.mailRedacted"), status, now_iso(), now_iso(),
                 now_iso() if status == "sent" else None, detail),
            )
        elif settings.demo:
            # Demo only: there is no mail server, so the link is shown on screen and kept in memory.
            app.state.dev_outbox[:] = (app.state.dev_outbox + [{"to": to, "subject": subject, "body": body}])[-20:]
            result["dev_link"] = dev_link
        return result

    def pending_user(request: Request) -> dict:
        """The signed-in person, whether or not they have passed two-factor yet."""
        return session_user(request)

    # --- Google and Apple ---------------------------------------------------------

    def provider_or_404(name: str):
        provider = providers.get(name)
        if not provider or not provider.enabled:
            raise HTTPException(404, t("error.notFound"))
        return provider

    def finish(target: str, **params) -> RedirectResponse:
        query = urlencode({key: value for key, value in params.items() if value})
        return RedirectResponse(f"/?{query}{target}" if query else f"/{target}", status_code=303)

    @app.get("/auth/{name}/start")
    def oauth_start(name: str, request: Request, intent: str = "signin"):
        provider = provider_or_404(name)
        if intent not in {"signin", "link"}:
            intent = "signin"
        link_user = None
        if intent == "link":
            try:
                current = session_user(request)
            except HTTPException:
                return finish("", auth="error", reason="session")
            if not current["mfa_verified"]:
                return finish("", auth="error", reason="session")
            link_user = current["id"]
        state, nonce, verifier = new_token(32), new_token(24), new_token(48)
        with database.session() as conn:
            conn.execute("DELETE FROM oauth_states WHERE expires_at<?", (now_iso(),))
            conn.execute(
                "INSERT INTO oauth_states(state_hash,provider,nonce,code_verifier,intent,user_id,created_at,expires_at) VALUES(?,?,?,?,?,?,?,?)",
                (session_digest(state), name, nonce, seal(verifier), intent, link_user, now_iso(),
                 (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()),
            )
        url = provider.authorize_url(redirect_uri=redirect_uri(request, name), state=state, nonce=nonce, verifier=verifier)
        response = RedirectResponse(url, status_code=303)
        # Apple answers with a cross-site POST, which only carries SameSite=None cookies.
        cross_site = name == "apple"
        cookie(response, f"portal_oauth_{name}", state, max_age=600, path=f"/auth/{name}/",
               samesite="none" if cross_site else "lax", secure=True if cross_site else None)
        return response

    def oauth_finish(name: str, request: Request, *, code: str, state: str, error: str, user_json: str = ""):
        provider = provider_or_404(name)
        bound = request.cookies.get(f"portal_oauth_{name}", "")
        with database.session() as conn:
            row = conn.execute("SELECT * FROM oauth_states WHERE state_hash=?", (session_digest(state or "-"),)).fetchone()
            if row:
                conn.execute("DELETE FROM oauth_states WHERE state_hash=?", (row["state_hash"],))
        def done(**params):
            response = finish(params.pop("target", ""), **params)
            response.delete_cookie(f"portal_oauth_{name}", path=f"/auth/{name}/")
            return response
        if error:
            return done(auth="error", reason="cancelled")
        if not row or row["provider"] != name or row["expires_at"] < now_iso() or not tokens_match(state, bound):
            log.warning("%s sign-in refused: state did not match this browser", name)
            return done(auth="error", reason="state")
        if not code:
            return done(auth="error", reason="cancelled")
        try:
            tokens = provider.exchange(code=code, redirect_uri=redirect_uri(request, name), verifier=unseal(row["code_verifier"]))
            profile = provider.profile(tokens, nonce=row["nonce"], **({"user_json": user_json} if name == "apple" else {}))
        except ProviderError as exc:
            log.warning("%s sign-in refused: %s", name, exc)
            return done(auth="error", reason="provider")
        with database.session() as conn:
            if row["intent"] == "link":
                try:
                    ident.link_identity(conn, row["user_id"], profile, actor_id=row["user_id"], how="added from profile")
                except ident.LinkError:
                    audit(conn, row["user_id"], "identity_link_refused", "user", row["user_id"], f"{name} belongs to another account")
                    return done(auth="error", reason="elsewhere", target="#security")
                ident.apply_profile(conn, row["user_id"], profile)
                if profile.email_verified and not profile.private_relay:
                    ident.attach_guest_bookings(conn, row["user_id"], profile.email)
                return done(auth="linked", provider=name, target="#security")
            outcome = ident.resolve_sign_in(conn, profile, allow_signup=settings.client_signup)
            if outcome.kind in {"signup_closed", "no_email", "inactive"}:
                return done(auth="error", reason=outcome.kind)
            if outcome.kind == "verify_email":
                if ident.recent_tokens(conn, outcome.target_email, "link") < 3:
                    raw = ident.create_email_token(conn, purpose="link", email=outcome.target_email, user_id=outcome.user_id,
                                                   payload=ident.profile_payload(profile), minutes=60)
                    link = f"{base_url(request)}/?verify={raw}"
                    sent = send_email(conn, to=outcome.target_email, kind="auth_link",
                                      subject=t("signin.mailLinkSubject", business=settings.business_name),
                                      body=t("signin.mailLinkBody", provider=name.title(), link=link), dev_link=link)
                    audit(conn, outcome.user_id, "identity_link_pending", "user", outcome.user_id, f"{name}: email not verified, link sent")
                    return done(auth="check_email", dev=sent.get("dev_link", ""))
                return done(auth="check_email")
            user = load_user(conn, outcome.user_id)
            session_id, _ = begin_session(conn, request, user, name)
        response = done(auth="welcome" if outcome.kind == "created" else ("linked_auto" if outcome.kind == "linked" else "ok"), provider=name)
        set_session_cookie(response, session_id)
        return response

    @app.get("/auth/google/callback")
    def google_callback(request: Request, code: str = "", state: str = "", error: str = ""):
        return oauth_finish("google", request, code=code, state=state, error=error)

    @app.post("/auth/apple/callback")
    async def apple_callback(request: Request):
        import asyncio
        from urllib.parse import parse_qs
        raw = (await request.body())[:20_000].decode("utf-8", "replace")
        form = {key: values[0] for key, values in parse_qs(raw).items()}
        return await asyncio.to_thread(oauth_finish, "apple", request, code=form.get("code", ""), state=form.get("state", ""),
                                       error=form.get("error", ""), user_json=form.get("user", ""))

    # --- Email + password ----------------------------------------------------------

    @app.post("/api/signup")
    def signup(payload: SignupIn, request: Request):
        if not settings.email_signup_enabled:
            raise HTTPException(404, t("error.notFound"))
        result = {"ok": True}
        with database.session() as conn:
            if ident.recent_tokens(conn, payload.email, "signup") >= 3:
                raise HTTPException(429, t("signin.tooMany"))
            data = {"first_name": payload.first_name, "last_name": payload.last_name,
                    "password_hash": password_hash(payload.password, settings.password_iterations)}
            raw = ident.create_email_token(conn, purpose="signup", email=payload.email, payload=data, minutes=60 * 24)
            link = f"{base_url(request)}/?verify={raw}"
            sent = send_email(conn, to=payload.email, kind="auth_signup",
                              subject=t("signin.mailVerifySubject", business=settings.business_name),
                              body=t("signin.mailVerifyBody", name=payload.first_name, link=link), dev_link=link)
            if sent.get("dev_link"):
                result["dev_link"] = sent["dev_link"]
        # Same answer whether or not the address already has an account.
        return result

    @app.post("/api/auth/verify-email")
    def verify_email(payload: TokenIn, request: Request):
        with database.session() as conn:
            row = ident.consume_email_token(conn, payload.token, ("signup", "link", "claim"))
            if not row:
                raise HTTPException(400, t("signin.linkExpired"))
            data = row["payload"]
            email = row["email"]
            outcome = "ok"
            if row["purpose"] == "signup":
                existing = ident.user_by_email(conn, email)
                if existing and existing["role"] != "family":
                    raise HTTPException(409, t("signin.useSignIn"))
                if existing:
                    user_id = existing["id"]
                    if not existing["active"]:
                        raise HTTPException(403, t("error.authFailed"))
                    conn.execute("UPDATE users SET password_hash=?, email_verified=1 WHERE id=?", (data["password_hash"], user_id))
                    audit(conn, user_id, "identity_linked", "user", user_id, "email password (verified link)")
                    outcome = "linked"
                else:
                    try:
                        user_id = ident.create_client(conn, email=email, first_name=data.get("first_name", ""),
                                                      last_name=data.get("last_name", ""), password_hash=data["password_hash"],
                                                      email_verified=True, details_confirmed=True)
                    except Conflict as exc:
                        raise HTTPException(409, t("signin.useSignIn")) from exc
                    audit(conn, user_id, "client_signup", "user", user_id, "email")
                    outcome = "created"
                ident.attach_guest_bookings(conn, user_id, email)
            elif row["purpose"] == "link":
                user_id = row["user_id"]
                profile = ident.profile_from_payload(data)
                try:
                    ident.link_identity(conn, user_id, profile, actor_id=user_id, how="email link confirmed")
                except ident.LinkError as exc:
                    raise HTTPException(409, t("signin.elsewhere")) from exc
                conn.execute("UPDATE users SET email_verified=1 WHERE id=?", (user_id,))
                ident.attach_guest_bookings(conn, user_id, email)
                ident.apply_profile(conn, user_id, profile)
                outcome = "linked"
            else:  # claim: a relay-address account proves it owns the client's usual address
                user_id = row["user_id"]
                source = data.get("source_user_id")
                try:
                    ident.merge_into(conn, int(source), int(user_id), actor_id=int(user_id))
                except (ident.LinkError, TypeError, ValueError) as exc:
                    raise HTTPException(409, t("signin.elsewhere")) from exc
                conn.execute("UPDATE users SET email_verified=1 WHERE id=?", (user_id,))
                ident.attach_guest_bookings(conn, user_id, email)
                outcome = "linked"
            user = load_user(conn, user_id)
            if not user or not user["active"]:
                raise HTTPException(403, t("error.authFailed"))
            session_id, session = begin_session(conn, request, user, "email-link")
            body = {**state_payload(conn, user, session), "outcome": outcome}
        response = JSONResponse(body)
        set_session_cookie(response, session_id)
        return response

    @app.post("/api/auth/claim")
    def claim(payload: ClaimIn, request: Request, user: dict = Depends(pending_user)):
        """A client who signed up through an Apple relay address can join their existing account by proving their usual email."""
        if user["role"] != "family":
            raise HTTPException(403, t("error.authFailed"))
        result = {"ok": True}
        with database.session() as conn:
            if ident.recent_tokens(conn, payload.email, "claim") >= 3:
                raise HTTPException(429, t("signin.tooMany"))
            target = ident.user_by_email(conn, payload.email)
            if target and target["id"] != user["id"] and target["role"] == "family" and target["active"]:
                raw = ident.create_email_token(conn, purpose="claim", email=payload.email, user_id=target["id"],
                                               payload={"source_user_id": user["id"]}, minutes=60)
                link = f"{base_url(request)}/?verify={raw}"
                sent = send_email(conn, to=payload.email, kind="auth_claim",
                                  subject=t("signin.mailLinkSubject", business=settings.business_name),
                                  body=t("signin.mailClaimBody", link=link), dev_link=link)
                if sent.get("dev_link"):
                    result["dev_link"] = sent["dev_link"]
            audit(conn, user["id"], "identity_claim_requested", "user", user["id"])
        return result

    # --- The details step -------------------------------------------------------------

    @app.post("/api/me/details")
    def save_details(payload: DetailsIn, user: dict = Depends(pending_user)):
        with database.session() as conn:
            full = load_user(conn, user["id"])
            if not user["mfa_verified"] and mfa.enrolled(conn, full):
                raise HTTPException(403, t("error.mfaRequired"))
            conn.execute("UPDATE users SET first_name=?, last_name=?, phone=?, details_confirmed=1 WHERE id=?",
                         (payload.first_name, payload.last_name, payload.phone, user["id"]))
            ident.remember_edit(conn, user["id"])
            audit(conn, user["id"], "details_confirmed", "user", user["id"])
            return state_payload(conn, load_user(conn, user["id"]), user)

    # --- Two-factor: authenticator app ---------------------------------------------------

    def may_enrol(conn, user: dict, full: dict) -> None:
        # A pending session may enrol only an account with no factor yet; it can never replace one.
        if not user["mfa_verified"] and mfa.enrolled(conn, full):
            raise HTTPException(403, t("error.mfaRequired"))

    @app.post("/api/mfa/setup")
    def mfa_setup(user: dict = Depends(pending_user)):
        secret = new_mfa_secret()
        with database.session() as conn:
            full = load_user(conn, user["id"])
            may_enrol(conn, user, full)
            conn.execute("UPDATE users SET mfa_pending_secret=? WHERE id=?", (seal(secret), user["id"]))
            audit(conn, user["id"], "mfa_setup", "user", user["id"])
        uri = mfa.otpauth_uri(secret, user["email"], settings.business_name)
        return {"secret": secret, "issuer": settings.business_name, "account": user["email"], "otpauth_uri": uri,
                "qr_svg": mfa.qr_svg(uri)}

    @app.post("/api/mfa/confirm")
    def mfa_confirm(payload: CodeIn, request: Request, user: dict = Depends(pending_user)):
        with database.session() as conn:
            full = load_user(conn, user["id"])
            may_enrol(conn, user, full)
            if mfa.too_many_failures(conn, user["id"]):
                raise HTTPException(429, t("signin.tooMany"))
            secret = unseal(full.get("mfa_pending_secret")) if full.get("mfa_pending_secret") else ""
            accepted = bool(secret) and totp_ok(secret, payload.code)
            mfa.note_code(conn, user["id"], accepted)
        if not accepted:
            # Raised after the block so the failed attempt is committed and counts towards the limit.
            raise HTTPException(400, t("error.codeRejected"))
        with database.session() as conn:
            conn.execute("UPDATE users SET mfa_secret=?, mfa_pending_secret=NULL, mfa_enabled=1 WHERE id=?",
                         (seal(secret), user["id"]))
            audit(conn, user["id"], "mfa_confirm", "user", user["id"], "authenticator app")
            codes = mfa.new_recovery_codes(conn, user["id"], settings.session_secret)
            session, cookies = elevate(conn, full, dict(user), False, request, "enrolment") if not user["mfa_verified"] else (dict(user), [])
            body = {**state_payload(conn, load_user(conn, user["id"]), session), "mfa_enabled": True, "recovery_codes": codes}
        return respond(body, cookies)

    @app.post("/api/mfa/verify")
    def mfa_verify(payload: VerifyIn, request: Request, user: dict = Depends(pending_user)):
        with database.session() as conn:
            full = load_user(conn, user["id"])
            if mfa.too_many_failures(conn, user["id"]):
                raise HTTPException(429, t("signin.tooMany"))
            ok = False
            if payload.method == "totp" and full.get("mfa_enabled") and full.get("mfa_secret"):
                ok = totp_ok(unseal(full["mfa_secret"]), payload.code)
            elif payload.method == "recovery":
                ok = mfa.use_recovery_code(conn, user["id"], payload.code, settings.session_secret)
            elif payload.method == "email" and email_2fa_allowed(conn, full):
                ok = bool(ident.consume_email_token(conn, f"{user['id']}:{payload.code}", ("mfa_email",)))
            mfa.note_code(conn, user["id"], ok)
            if not ok:
                audit(conn, user["id"], "mfa_failed", "user", user["id"], payload.method)
        if not ok:
            # Raised after the block so the failure and its audit entry are committed.
            raise HTTPException(401, t("error.codeRejected"))
        with database.session() as conn:
            full = load_user(conn, user["id"])
            session, cookies = elevate(conn, full, dict(user), payload.remember_device, request, payload.method)
            body = state_payload(conn, full, session)
            if payload.method == "recovery":
                body["recovery_used"] = True
        return respond(body, cookies)

    @app.post("/api/mfa/email-code")
    def mfa_email_code(user: dict = Depends(pending_user)):
        with database.session() as conn:
            full = load_user(conn, user["id"])
            if not email_2fa_allowed(conn, full) or not mfa.enrolled(conn, full):
                raise HTTPException(403, t("signin.emailCodeOff"))
            if ident.recent_tokens(conn, full["email"], "mfa_email") >= 3:
                raise HTTPException(429, t("signin.tooMany"))
            code = f"{secrets.randbelow(1_000_000):06d}"
            # Only the newest code works. Old rows stay (spent) so the send limit still counts them.
            rows = conn.execute("SELECT id, token_hash FROM email_tokens WHERE purpose='mfa_email' AND user_id=?", (user["id"],)).fetchall()
            for old in (row for row in rows if not row["token_hash"].startswith("spent:")):
                conn.execute("UPDATE email_tokens SET used_at=COALESCE(used_at, ?), token_hash=? WHERE id=?",
                             (now_iso(), f"spent:{old['id']}", old["id"]))
            ident.create_email_token(conn, purpose="mfa_email", email=full["email"], user_id=user["id"],
                                     minutes=mfa.EMAIL_CODE_MINUTES, raw=f"{user['id']}:{code}")
            sent = send_email(conn, to=full["email"], kind="auth_code",
                              subject=t("signin.mailCodeSubject", business=settings.business_name),
                              body=t("signin.mailCodeBody", code=code), dev_link=code)
            audit(conn, user["id"], "mfa_email_code", "user", user["id"])
        result = {"ok": True}
        if sent.get("dev_link"):
            result["dev_code"] = sent["dev_link"]
        return result

    @app.post("/api/mfa/disable")
    def mfa_disable(user: dict = Depends(session_user)):
        raise HTTPException(409, t("signin.mfaMandatory"))

    @app.post("/api/mfa/recovery-codes")
    def regenerate_codes(user: dict = Depends(session_user)):
        with database.session() as conn:
            if not mfa.enrolled(conn, load_user(conn, user["id"])):
                raise HTTPException(409, t("error.mfaRequired"))
            codes = mfa.new_recovery_codes(conn, user["id"], settings.session_secret)
            audit(conn, user["id"], "mfa_recovery_regenerated", "user", user["id"])
        return {"recovery_codes": codes}

    # --- Two-factor: passkeys (WebAuthn) ---------------------------------------------------

    def relying_party(request: Request) -> tuple[str, str]:
        origin = base_url(request)
        parsed = urlparse(origin)
        return settings.webauthn_rp_id or (parsed.hostname or "localhost"), f"{parsed.scheme}://{parsed.netloc}"

    def save_challenge(conn, user: dict, kind: str, challenge: bytes) -> None:
        conn.execute("UPDATE sessions SET mfa_challenge=? WHERE id=?", (f"{kind}:{mfa.b64url(challenge)}", user["session_id"]))

    def take_challenge(user: dict, kind: str) -> bytes:
        # Its own transaction, so the challenge is spent even when the answer is refused.
        with database.session() as conn:
            row = conn.execute("SELECT mfa_challenge FROM sessions WHERE id=?", (user["session_id"],)).fetchone()
            conn.execute("UPDATE sessions SET mfa_challenge='' WHERE id=?", (user["session_id"],))
        value = (row or {}).get("mfa_challenge") or ""
        if not value.startswith(kind + ":"):
            raise HTTPException(400, t("signin.passkeyFailed"))
        return mfa.unb64url(value.split(":", 1)[1])

    @app.post("/api/mfa/passkey/register-options")
    def passkey_register_options(request: Request, user: dict = Depends(pending_user)):
        from webauthn import generate_registration_options, options_to_json
        from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                              ResidentKeyRequirement, UserVerificationRequirement)
        rp_id, _ = relying_party(request)
        with database.session() as conn:
            full = load_user(conn, user["id"])
            may_enrol(conn, user, full)
            existing = conn.execute("SELECT credential_id FROM webauthn_credentials WHERE user_id=?", (user["id"],)).fetchall()
            options = generate_registration_options(
                rp_id=rp_id, rp_name=settings.business_name, user_id=str(user["id"]).encode(),
                user_name=user["email"], user_display_name=f"{full['first_name']} {full['last_name']}".strip() or user["email"],
                exclude_credentials=[PublicKeyCredentialDescriptor(id=mfa.unb64url(row["credential_id"])) for row in existing],
                authenticator_selection=AuthenticatorSelectionCriteria(
                    resident_key=ResidentKeyRequirement.PREFERRED, user_verification=UserVerificationRequirement.PREFERRED),
            )
            save_challenge(conn, user, "reg", options.challenge)
        return JSONResponse(json.loads(options_to_json(options)))

    @app.post("/api/mfa/passkey/register")
    def passkey_register(payload: PasskeyIn, request: Request, user: dict = Depends(pending_user)):
        from webauthn import verify_registration_response
        rp_id, origin = relying_party(request)
        with database.session() as conn:
            may_enrol(conn, user, load_user(conn, user["id"]))
        challenge = take_challenge(user, "reg")
        with database.session() as conn:
            full = load_user(conn, user["id"])
            may_enrol(conn, user, full)
            try:
                verified = verify_registration_response(credential=payload.credential, expected_challenge=challenge,
                                                        expected_rp_id=rp_id, expected_origin=origin)
            except Exception as exc:  # noqa: BLE001 - any parse or signature failure is a refusal
                log.warning("Passkey registration refused: %s", type(exc).__name__)
                raise HTTPException(400, t("signin.passkeyFailed")) from exc
            transports = ",".join((payload.credential.get("response") or {}).get("transports") or [])
            conn.execute(
                "INSERT INTO webauthn_credentials(user_id,credential_id,public_key,sign_count,transports,name,created_at) VALUES(?,?,?,?,?,?,?)",
                (user["id"], mfa.b64url(verified.credential_id), mfa.b64url(verified.credential_public_key),
                 verified.sign_count, transports[:120], payload.name or "Passkey", now_iso()),
            )
            audit(conn, user["id"], "mfa_confirm", "user", user["id"], "passkey")
            first = mfa.recovery_left(conn, user["id"]) == 0
            codes = mfa.new_recovery_codes(conn, user["id"], settings.session_secret) if first else []
            session, cookies = elevate(conn, full, dict(user), False, request, "passkey enrolment") if not user["mfa_verified"] else (dict(user), [])
            body = {**state_payload(conn, load_user(conn, user["id"]), session), "recovery_codes": codes}
        return respond(body, cookies)

    @app.post("/api/mfa/passkey/options")
    def passkey_options(request: Request, user: dict = Depends(pending_user)):
        from webauthn import generate_authentication_options, options_to_json
        from webauthn.helpers.structs import PublicKeyCredentialDescriptor, UserVerificationRequirement
        rp_id, _ = relying_party(request)
        with database.session() as conn:
            rows = conn.execute("SELECT credential_id FROM webauthn_credentials WHERE user_id=?", (user["id"],)).fetchall()
            if not rows:
                raise HTTPException(404, t("signin.passkeyFailed"))
            options = generate_authentication_options(
                rp_id=rp_id, allow_credentials=[PublicKeyCredentialDescriptor(id=mfa.unb64url(r["credential_id"])) for r in rows],
                user_verification=UserVerificationRequirement.PREFERRED)
            save_challenge(conn, user, "auth", options.challenge)
        return JSONResponse(json.loads(options_to_json(options)))

    @app.post("/api/mfa/passkey/verify")
    def passkey_verify(payload: PasskeyIn, request: Request, user: dict = Depends(pending_user)):
        from webauthn import verify_authentication_response
        rp_id, origin = relying_party(request)
        with database.session() as conn:
            if mfa.too_many_failures(conn, user["id"]):
                raise HTTPException(429, t("signin.tooMany"))
        challenge = take_challenge(user, "auth")
        with database.session() as conn:
            row = conn.execute("SELECT * FROM webauthn_credentials WHERE user_id=? AND credential_id=?",
                               (user["id"], str(payload.credential.get("id") or ""))).fetchone()
            try:
                if not row:
                    raise ValueError("unknown credential")
                checked = verify_authentication_response(
                    credential=payload.credential, expected_challenge=challenge, expected_rp_id=rp_id, expected_origin=origin,
                    credential_public_key=mfa.unb64url(row["public_key"]), credential_current_sign_count=row["sign_count"])
            except Exception as exc:  # noqa: BLE001
                mfa.note_code(conn, user["id"], False)
                audit(conn, user["id"], "mfa_failed", "user", user["id"], "passkey")
                log.warning("Passkey sign-in refused: %s", type(exc).__name__)
                checked = None
        if checked is None:
            # Raised after the block so the failure and its audit entry are committed.
            raise HTTPException(401, t("signin.passkeyFailed"))
        with database.session() as conn:
            mfa.note_code(conn, user["id"], True)
            conn.execute("UPDATE webauthn_credentials SET sign_count=?, last_used_at=? WHERE id=?",
                         (checked.new_sign_count, now_iso(), row["id"]))
            full = load_user(conn, user["id"])
            session, cookies = elevate(conn, full, dict(user), payload.remember_device, request, "passkey")
            body = state_payload(conn, full, session)
        return respond(body, cookies)

    @app.delete("/api/mfa/passkeys/{passkey_id}")
    def remove_passkey(passkey_id: int, user: dict = Depends(session_user)):
        with database.session() as conn:
            full = load_user(conn, user["id"])
            count = conn.execute("SELECT COUNT(*) AS n FROM webauthn_credentials WHERE user_id=?", (user["id"],)).fetchone()["n"]
            if not full.get("mfa_enabled") and count <= 1:
                raise HTTPException(409, t("signin.lastFactor"))
            conn.execute("DELETE FROM webauthn_credentials WHERE id=? AND user_id=?", (passkey_id, user["id"]))
            audit(conn, user["id"], "passkey_removed", "user", user["id"])
        return {"ok": True}

    # --- Profile: linked sign-in methods ----------------------------------------------------

    @app.get("/api/me/security")
    def my_security(user: dict = Depends(session_user)):
        with database.session() as conn:
            full = load_user(conn, user["id"])
            passkeys = conn.execute("SELECT id, name, created_at, last_used_at FROM webauthn_credentials WHERE user_id=? ORDER BY id",
                                    (user["id"],)).fetchall()
            devices = conn.execute("SELECT COUNT(*) AS n FROM trusted_devices WHERE user_id=? AND expires_at>?",
                                   (user["id"], now_iso())).fetchone()["n"]
            return {
                "methods": ident.methods(conn, user["id"]),
                "available": {"google": settings.google_enabled, "apple": settings.apple_enabled},
                "totp": bool(full.get("mfa_enabled")),
                "passkeys": passkeys,
                "recovery_left": mfa.recovery_left(conn, user["id"]),
                "trusted_devices": devices,
                "email": full["email"],
                "private_relay": ident.is_relay_email(full["email"]),
            }

    @app.delete("/api/me/methods/{method_id}")
    def remove_method(method_id: str, user: dict = Depends(session_user)):
        if method_id != "password" and not method_id.isdigit():
            raise HTTPException(404, t("error.notFound"))
        with database.session() as conn:
            try:
                provider = ident.unlink(conn, user["id"], method_id, actor_id=user["id"])
            except ident.LinkError as exc:
                if exc.code == "last":
                    raise HTTPException(409, t("signin.lastMethod")) from exc
                raise HTTPException(404, t("error.notFound")) from exc
        return {"ok": True, "removed": provider}

    @app.post("/api/me/password")
    def set_password(payload: PasswordIn, user: dict = Depends(session_user)):
        with database.session() as conn:
            had = ident.has_password(load_user(conn, user["id"]))
            conn.execute("UPDATE users SET password_hash=? WHERE id=?", (password_hash(payload.password, settings.password_iterations), user["id"]))
            audit(conn, user["id"], "password_changed" if had else "identity_linked", "user", user["id"], "email password")
        return {"ok": True}

    @app.post("/api/me/devices/forget")
    def forget_devices(user: dict = Depends(session_user)):
        with database.session() as conn:
            conn.execute("DELETE FROM trusted_devices WHERE user_id=?", (user["id"],))
            audit(conn, user["id"], "trusted_devices_cleared", "user", user["id"])
        response = JSONResponse({"ok": True})
        response.delete_cookie(mfa.DEVICE_COOKIE, path="/")
        return response

    # --- Owner tools -------------------------------------------------------------------------

    @app.get("/api/users")
    def list_users(user: dict = Depends(management)):
        with database.session() as conn:
            rows = conn.execute(
                """SELECT u.id, u.email, u.role, u.first_name, u.last_name, u.mfa_enabled, u.active,
                          (SELECT COUNT(*) FROM webauthn_credentials w WHERE w.user_id=u.id) AS passkeys,
                          (SELECT COUNT(*) FROM auth_identities i WHERE i.user_id=u.id) AS linked
                   FROM users u WHERE u.active=1 ORDER BY CASE u.role WHEN 'owner' THEN 0 WHEN 'manager' THEN 1 WHEN 'staff' THEN 2 ELSE 3 END, u.first_name""",
            ).fetchall()
        return {"users": [{**row, "mfa_enrolled": bool(row["mfa_enabled"] or row["passkeys"])} for row in rows]}

    @app.post("/api/users/{user_id}/mfa-reset")
    def reset_mfa(user_id: int, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        if user_id == user["id"]:
            raise HTTPException(409, t("signin.resetSelf"))
        with database.session() as conn:
            if not conn.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone():
                raise HTTPException(404, t("error.notFound"))
            mfa.reset_user(conn, user_id, actor_id=user["id"])
        return {"ok": True}

    @app.get("/api/auth-settings")
    def get_auth_settings(user: dict = Depends(management)):
        with database.session() as conn:
            return {"client_email_2fa": setting(conn, "client_email_2fa", "0") == "1",
                    "google": settings.google_enabled, "apple": settings.apple_enabled,
                    "email_signup": settings.email_signup_enabled, "mailer_configured": app.state.mailer.configured(),
                    "redirect_uris": {"google": f"{settings.public_url or '<KIT_PUBLIC_URL>'}/auth/google/callback",
                                      "apple": f"{settings.public_url or '<KIT_PUBLIC_URL>'}/auth/apple/callback"}}

    @app.put("/api/auth-settings")
    def put_auth_settings(payload: AuthSettingsIn, user: dict = Depends(management)):
        with database.session() as conn:
            conn.execute("""INSERT INTO portal_settings(key, value) VALUES('client_email_2fa', ?)
                            ON CONFLICT(key) DO UPDATE SET value=excluded.value""", ("1" if payload.client_email_2fa else "0",))
            audit(conn, user["id"], "auth_settings", "portal", None, f"client_email_2fa={payload.client_email_2fa}")
        return {"ok": True}

    return {"begin_session": begin_session, "state_payload": state_payload, "set_session_cookie": set_session_cookie,
            "load_user": load_user}
