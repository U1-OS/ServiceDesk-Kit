"""Google and Apple sign-in (OpenID Connect).

Everything a provider sends back is checked here before the rest of the app sees it:
the ID token signature against the provider's published keys (JWKS), the issuer,
the audience, the expiry and the nonce we generated for this attempt. Nothing in this
module logs tokens, codes or keys.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass, field
from urllib.parse import urlencode

import httpx
import jwt
from jwt import PyJWKClient

GOOGLE_AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")

APPLE_AUTHORIZE = "https://appleid.apple.com/auth/authorize"
APPLE_TOKEN = "https://appleid.apple.com/auth/token"
APPLE_JWKS = "https://appleid.apple.com/auth/keys"
APPLE_ISSUER = "https://appleid.apple.com"
APPLE_RELAY_DOMAIN = "privaterelay.appleid.com"

CLOCK_SKEW_SECONDS = 60


class ProviderError(Exception):
    """A sign-in attempt that must be refused. The message is safe to log; it never holds a token."""


@dataclass
class ProviderProfile:
    provider: str
    subject: str
    email: str = ""
    email_verified: bool = False
    private_relay: bool = False
    first_name: str = ""
    last_name: str = ""
    avatar_url: str = ""
    locale: str = ""
    raw_claims: dict = field(default_factory=dict)


def pkce_pair(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() == "true"


class KeySource:
    """Fetches and caches a provider's signing keys. Tests swap in a local key set."""

    def __init__(self, url: str):
        self.url = url
        self._client = PyJWKClient(url, cache_keys=True, lifespan=3600, timeout=10)

    def signing_key(self, token: str):
        try:
            return self._client.get_signing_key_from_jwt(token).key
        except jwt.PyJWKClientError as exc:
            raise ProviderError("signing key not found") from exc


def verify_id_token(token: str, *, keys: KeySource, audience: str, issuers: tuple[str, ...], nonce: str,
                    algorithms: tuple[str, ...] = ("RS256",)) -> dict:
    if not token:
        raise ProviderError("missing id_token")
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise ProviderError("malformed id_token") from exc
    if header.get("alg") not in algorithms:
        raise ProviderError("unexpected signing algorithm")
    key = keys.signing_key(token)
    try:
        claims = jwt.decode(
            token, key=key, algorithms=list(algorithms), audience=audience, issuer=list(issuers),
            leeway=CLOCK_SKEW_SECONDS, options={"require": ["iss", "aud", "exp", "iat", "sub"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise ProviderError("id_token expired") from exc
    except jwt.InvalidAudienceError as exc:
        raise ProviderError("id_token audience mismatch") from exc
    except jwt.InvalidIssuerError as exc:
        raise ProviderError("id_token issuer mismatch") from exc
    except jwt.PyJWTError as exc:
        raise ProviderError("id_token signature or claims invalid") from exc
    presented = str(claims.get("nonce") or "")
    if not nonce or not presented or not hmac.compare_digest(presented.encode(), nonce.encode()):
        raise ProviderError("nonce mismatch")
    return claims


class GoogleProvider:
    name = "google"

    def __init__(self, settings, http: httpx.Client | None = None, keys: KeySource | None = None):
        self.settings = settings
        self.http = http
        self.keys = keys or KeySource(GOOGLE_JWKS)

    @property
    def enabled(self) -> bool:
        return self.settings.google_enabled

    def authorize_url(self, *, redirect_uri: str, state: str, nonce: str, verifier: str, login_hint: str = "") -> str:
        params = {
            "client_id": self.settings.google_client_id,
            "response_type": "code",
            "scope": "openid email profile",
            "redirect_uri": redirect_uri,
            "state": state,
            "nonce": nonce,
            "code_challenge": pkce_pair(verifier),
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
        if login_hint:
            params["login_hint"] = login_hint
        return GOOGLE_AUTHORIZE + "?" + urlencode(params)

    def exchange(self, *, code: str, redirect_uri: str, verifier: str) -> dict:
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": self.settings.google_client_id,
            "client_secret": self.settings.google_client_secret,
            "code_verifier": verifier,
        }
        return _post_token(self.http, GOOGLE_TOKEN, data)

    def profile(self, tokens: dict, *, nonce: str) -> ProviderProfile:
        claims = verify_id_token(tokens.get("id_token", ""), keys=self.keys, audience=self.settings.google_client_id,
                                 issuers=GOOGLE_ISSUERS, nonce=nonce)
        picture = str(claims.get("picture") or "")
        return ProviderProfile(
            provider="google",
            subject=str(claims["sub"]),
            email=str(claims.get("email") or "").strip().lower(),
            email_verified=_truthy(claims.get("email_verified", False)),
            first_name=str(claims.get("given_name") or "")[:80],
            last_name=str(claims.get("family_name") or "")[:80],
            avatar_url=picture if picture.startswith("https://") else "",
            locale=str(claims.get("locale") or "")[:20],
            raw_claims={k: claims.get(k) for k in ("sub", "email", "email_verified", "hd")},
        )


class AppleProvider:
    name = "apple"

    def __init__(self, settings, http: httpx.Client | None = None, keys: KeySource | None = None):
        self.settings = settings
        self.http = http
        self.keys = keys or KeySource(APPLE_JWKS)

    @property
    def enabled(self) -> bool:
        return self.settings.apple_enabled

    def authorize_url(self, *, redirect_uri: str, state: str, nonce: str, verifier: str = "", login_hint: str = "") -> str:
        # Asking for name or email makes Apple require response_mode=form_post: the answer arrives as a POST.
        params = {
            "client_id": self.settings.apple_client_id,
            "response_type": "code",
            "response_mode": "form_post",
            "scope": "name email",
            "redirect_uri": redirect_uri,
            "state": state,
            "nonce": nonce,
        }
        return APPLE_AUTHORIZE + "?" + urlencode(params)

    def client_secret(self, now: int | None = None) -> str:
        """Apple's client secret is a short-lived ES256 JWT signed with the .p8 key from the developer account."""
        issued = int(now or time.time())
        claims = {
            "iss": self.settings.apple_team_id,
            "iat": issued,
            "exp": issued + 300,
            "aud": APPLE_ISSUER,
            "sub": self.settings.apple_client_id,
        }
        try:
            return jwt.encode(claims, self.settings.apple_private_key, algorithm="ES256",
                              headers={"kid": self.settings.apple_key_id})
        except (ValueError, TypeError, jwt.PyJWTError) as exc:
            raise ProviderError("Apple private key could not sign the client secret") from exc

    def exchange(self, *, code: str, redirect_uri: str, verifier: str = "") -> dict:
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": self.settings.apple_client_id,
            "client_secret": self.client_secret(),
        }
        return _post_token(self.http, APPLE_TOKEN, data)

    def profile(self, tokens: dict, *, nonce: str, user_json: str = "") -> ProviderProfile:
        claims = verify_id_token(tokens.get("id_token", ""), keys=self.keys, audience=self.settings.apple_client_id,
                                 issuers=(APPLE_ISSUER,), nonce=nonce)
        email = str(claims.get("email") or "").strip().lower()
        relay = _truthy(claims.get("is_private_email", False)) or email.endswith("@" + APPLE_RELAY_DOMAIN)
        first = last = ""
        # Apple sends the name once, on the very first authorisation, as a form field next to the code.
        if user_json:
            try:
                name = (json.loads(user_json) or {}).get("name") or {}
                first = str(name.get("firstName") or "")[:80]
                last = str(name.get("lastName") or "")[:80]
            except (ValueError, AttributeError):
                first = last = ""
        return ProviderProfile(
            provider="apple",
            subject=str(claims["sub"]),
            email=email,
            # Apple only hands out addresses it has verified, including relay addresses.
            email_verified=_truthy(claims.get("email_verified", False)),
            private_relay=relay,
            first_name=first,
            last_name=last,
            raw_claims={k: claims.get(k) for k in ("sub", "email", "email_verified", "is_private_email")},
        )


def _post_token(http: httpx.Client | None, url: str, data: dict) -> dict:
    client = http or httpx.Client(timeout=15)
    try:
        response = client.post(url, data=data, headers={"Accept": "application/json"})
    except httpx.HTTPError as exc:
        raise ProviderError("token endpoint unreachable") from exc
    finally:
        if http is None:
            client.close()
    if response.status_code != 200:
        # The body can echo the code back, so only the status goes into the error.
        raise ProviderError(f"token endpoint refused the code (HTTP {response.status_code})")
    try:
        payload = response.json()
    except ValueError as exc:
        raise ProviderError("token endpoint returned something other than JSON") from exc
    if not isinstance(payload, dict) or not payload.get("id_token"):
        raise ProviderError("token endpoint returned no id_token")
    return payload


def is_relay_email(email: str) -> bool:
    return (email or "").lower().endswith("@" + APPLE_RELAY_DOMAIN)
