"""Google / Apple / email sign-in, automatic account linking and mandatory two-factor.

Providers are mocked end to end: a local RSA key signs the ID tokens, a local key set
stands in for the provider's JWKS, and httpx's MockTransport answers the token endpoint.
"""
import importlib
import json
import logging
import os
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import parse_qs, parse_qsl, quote, urlencode, urlparse, urlsplit, urlunsplit
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import oidc  # noqa: E402
from app.security import totp  # noqa: E402
from app.seed import add_user  # noqa: E402

GOOGLE_ID = "google-client-id.apps.example"
APPLE_ID = "com.example.portal.web"
RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
APPLE_P8 = ec.generate_private_key(ec.SECP256R1())
APPLE_P8_PEM = APPLE_P8.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()


class LocalKeys:
    def __init__(self, key):
        self.key = key.public_key()

    def signing_key(self, token):
        return self.key


def id_token(*, iss, aud, sub, nonce, key=RSA_KEY, exp_in=600, alg="RS256", **claims):
    now = int(time.time())
    body = {"iss": iss, "aud": aud, "sub": sub, "nonce": nonce, "iat": now, "exp": now + exp_in, **claims}
    return jwt.encode(body, key, algorithm=alg, headers={"kid": "test"})


class TokenEndpoint:
    """Plays the provider's token endpoint and remembers what it was sent."""

    def __init__(self):
        self.next_token = ""
        self.requests = []

    def handler(self, request: httpx.Request):
        self.requests.append(dict(parse_qs(request.content.decode())))
        return httpx.Response(200, json={"access_token": "provider-access", "token_type": "Bearer", "id_token": self.next_token})


def postgres_schema(stack):
    """With KIT_TEST_POSTGRES_URL set, these tests run against a throwaway PostgreSQL schema too."""
    base = os.environ.get("KIT_TEST_POSTGRES_URL")
    if not base:
        return ""
    import psycopg
    from psycopg import sql
    schema = "kit_" + uuid4().hex
    with psycopg.connect(base, autocommit=True) as raw:
        raw.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))

    def drop():
        with psycopg.connect(base, autocommit=True) as raw:
            raw.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
    stack.callback(drop)
    parts = urlsplit(base)
    query = dict(parse_qsl(parts.query))
    query["options"] = f"-c search_path={schema}"
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query, quote_via=quote), parts.fragment))


@pytest.fixture
def portal(tmp_path, monkeypatch):
    stack = ExitStack()

    def _make(**env):
        monkeypatch.setenv("KIT_SQLITE_PATH", str(tmp_path / "portal.db"))
        monkeypatch.setenv("KIT_DEMO", "false")
        monkeypatch.setenv("KIT_ENV", "development")
        monkeypatch.setenv("KIT_SESSION_SECRET", "test-secret-test-secret-test-secret-1")
        monkeypatch.setenv("KIT_XERO_ENABLED", "false")
        monkeypatch.setenv("KIT_PASSWORD_ITERATIONS", "120000")
        monkeypatch.setenv("KIT_OUTBOUND_INTERVAL_SECONDS", "0")
        monkeypatch.setenv("KIT_PUBLIC_URL", "https://testserver")
        monkeypatch.setenv("KIT_GOOGLE_CLIENT_ID", GOOGLE_ID)
        monkeypatch.setenv("KIT_GOOGLE_CLIENT_SECRET", "google-secret")
        monkeypatch.setenv("KIT_APPLE_CLIENT_ID", APPLE_ID)
        monkeypatch.setenv("KIT_APPLE_TEAM_ID", "TEAM123456")
        monkeypatch.setenv("KIT_APPLE_KEY_ID", "KEY1234567")
        monkeypatch.setenv("KIT_APPLE_PRIVATE_KEY", APPLE_P8_PEM.replace("\n", "\\n"))
        monkeypatch.setenv("KIT_SMTP_HOST", "smtp.example.test")
        monkeypatch.setenv("KIT_SMTP_FROM", "portal@example.test")
        monkeypatch.delenv("KIT_DATABASE_URL", raising=False)
        monkeypatch.delenv("DATABASE_URL", raising=False)
        target = postgres_schema(stack)
        if target:
            monkeypatch.setenv("KIT_DATABASE_URL", target)
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        import app.config as config
        importlib.reload(config)
        from app.main import create_app
        application = create_app()
        client = stack.enter_context(TestClient(application, base_url="https://testserver"))
        client.outbox = []
        application.state.mailer.transport = client.outbox.append
        client.google = TokenEndpoint()
        client.apple = TokenEndpoint()
        for name, endpoint in (("google", client.google), ("apple", client.apple)):
            provider = application.state.auth_providers[name]
            provider.keys = LocalKeys(RSA_KEY)
            provider.http = httpx.Client(transport=httpx.MockTransport(endpoint.handler))
        return client

    yield _make
    stack.close()


def start(client, provider, intent="signin"):
    response = client.get(f"/auth/{provider}/start", params={"intent": intent}, follow_redirects=False)
    assert response.status_code == 303, response.text
    query = parse_qs(urlparse(response.headers["location"]).query)
    return {key: values[0] for key, values in query.items()}


def google_sign_in(client, *, sub="g-100", email="new.client@example.test", verified=True, **claims):
    params = start(client, "google")
    assert params["code_challenge_method"] == "S256" and params["code_challenge"] and params["nonce"]
    client.google.next_token = id_token(iss="https://accounts.google.com", aud=GOOGLE_ID, sub=sub, nonce=params["nonce"],
                                        email=email, email_verified=verified, **claims)
    return client.get("/auth/google/callback", params={"code": "auth-code-1", "state": params["state"]}, follow_redirects=False)


def apple_sign_in(client, *, sub="a-200", email="abc123@privaterelay.appleid.com", user=None, relay=True):
    params = start(client, "apple")
    assert params["response_mode"] == "form_post"
    client.apple.next_token = id_token(iss="https://appleid.apple.com", aud=APPLE_ID, sub=sub, nonce=params["nonce"],
                                       email=email, email_verified="true", is_private_email="true" if relay else "false")
    form = {"code": "apple-code", "state": params["state"]}
    if user:
        form["user"] = json.dumps(user)
    client.cookies.set("portal_oauth_apple", params["state"], domain="testserver.local", path="/auth/apple/")
    return client.post("/auth/apple/callback", data=form, follow_redirects=False)


def me(client):
    response = client.get("/api/me")
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    return response.json()


def enrol(client):
    setup = client.post("/api/mfa/setup", json={})
    assert setup.status_code == 200, setup.text
    assert setup.json()["qr_svg"].startswith("<svg") and setup.json()["otpauth_uri"].startswith("otpauth://totp/")
    done = client.post("/api/mfa/confirm", json={"code": totp(setup.json()["secret"])})
    assert done.status_code == 200, done.text
    client.headers["X-CSRF-Token"] = done.json()["csrf_token"]
    return setup.json()["secret"], done.json()


def audit_actions(client):
    with client.app.state.db.session() as conn:
        return [row["action"] for row in conn.execute("SELECT action FROM audit_log ORDER BY id").fetchall()]


# --- ID token validation ------------------------------------------------------------------

@pytest.mark.parametrize("change, reason", [
    ({"aud": "someone-else"}, "audience"),
    ({"iss": "https://evil.example"}, "issuer"),
    ({"exp_in": -3600}, "expired"),
    ({"nonce": "replayed"}, "nonce"),
    ({"key": OTHER_KEY}, "signature"),
])
def test_google_id_token_checks_signature_issuer_audience_expiry_and_nonce(change, reason):
    claims = {"iss": "https://accounts.google.com", "aud": GOOGLE_ID, "sub": "1", "nonce": "n-1", **change}
    token = id_token(**claims)
    with pytest.raises(oidc.ProviderError) as caught:
        oidc.verify_id_token(token, keys=LocalKeys(RSA_KEY), audience=GOOGLE_ID, issuers=oidc.GOOGLE_ISSUERS, nonce="n-1")
    assert reason in str(caught.value)


def test_unsigned_and_hmac_tokens_are_refused():
    now = int(time.time())
    body = {"iss": "https://accounts.google.com", "aud": GOOGLE_ID, "sub": "1", "nonce": "n", "iat": now, "exp": now + 60}
    for token in (jwt.encode(body, None, algorithm="none"), jwt.encode(body, "x" * 32, algorithm="HS256")):
        with pytest.raises(oidc.ProviderError):
            oidc.verify_id_token(token, keys=LocalKeys(RSA_KEY), audience=GOOGLE_ID, issuers=oidc.GOOGLE_ISSUERS, nonce="n")


def test_apple_client_secret_is_an_es256_jwt_signed_by_the_p8_key(portal):
    client = portal()
    secret = client.app.state.auth_providers["apple"].client_secret()
    header = jwt.get_unverified_header(secret)
    assert header["alg"] == "ES256" and header["kid"] == "KEY1234567"
    claims = jwt.decode(secret, APPLE_P8.public_key(), algorithms=["ES256"], audience="https://appleid.apple.com")
    assert claims["iss"] == "TEAM123456" and claims["sub"] == APPLE_ID and claims["exp"] - claims["iat"] <= 15777000


# --- Google: sign-up, prefill, details, 2FA ------------------------------------------------------

def test_google_sign_up_prefills_details_then_forces_two_factor(portal, caplog):
    client = portal()
    caplog.set_level(logging.DEBUG)
    response = google_sign_in(client, given_name="Mei", family_name="Lin", picture="https://lh3.example/photo.png", locale="zh-CN")
    assert response.status_code == 303 and "auth=welcome" in response.headers["location"]
    sent = client.google.requests[-1]
    assert sent["code_verifier"][0] and sent["client_secret"] == ["google-secret"]
    state = me(client)
    assert state["next"] == "details"
    assert state["user"]["first_name"] == "Mei" and state["user"]["last_name"] == "Lin"
    assert state["user"]["avatar_url"] == "https://lh3.example/photo.png" and state["user"]["locale"] == "zh-Hans"
    assert set(state["prefilled"]) >= {"first_name", "last_name", "avatar_url", "locale"}
    assert client.get("/api/participants").status_code == 403
    details = client.post("/api/me/details", json={"first_name": "Mei", "last_name": "Lin-Chen", "phone": "+61 400 111 222"})
    assert details.status_code == 200 and details.json()["next"] == "mfa_setup"
    assert client.get("/api/bookings").status_code == 403
    _, done = enrol(client)
    assert done["next"] == "ready" and len(done["recovery_codes"]) == 10
    assert client.get("/api/bookings").status_code == 200
    # A later Google sign-in follows Google's changes but never the client's own edit.
    client.cookies.clear()
    google_sign_in(client, given_name="Meiling", family_name="Lin", picture="https://lh3.example/new.png")
    state = me(client)
    assert state["next"] == "mfa_challenge"
    assert state["user"]["first_name"] == "Meiling" and state["user"]["last_name"] == "Lin-Chen"
    assert state["user"]["avatar_url"] == "https://lh3.example/new.png"
    # The test client's own request log (it is the browser here) is not the server's log.
    joined = " ".join(record.getMessage() for record in caplog.records if "https://testserver/" not in record.getMessage())
    assert "auth-code-1" not in joined and "google-secret" not in joined and client.google.next_token not in joined


def test_state_must_match_the_browser_that_started(portal):
    client = portal()
    params = start(client, "google")
    client.cookies.clear()
    client.google.next_token = id_token(iss="https://accounts.google.com", aud=GOOGLE_ID, sub="x", nonce=params["nonce"], email="x@example.test", email_verified=True)
    response = client.get("/auth/google/callback", params={"code": "c", "state": params["state"]}, follow_redirects=False)
    assert "reason=state" in response.headers["location"]
    assert client.get("/api/me").status_code == 401
    # A forged state from elsewhere fails the same way.
    response = client.get("/auth/google/callback", params={"code": "c", "state": "made-up"}, follow_redirects=False)
    assert "reason=state" in response.headers["location"]


def test_bad_nonce_from_provider_is_refused(portal):
    client = portal()
    params = start(client, "google")
    client.google.next_token = id_token(iss="https://accounts.google.com", aud=GOOGLE_ID, sub="x", nonce="not-ours", email="x@example.test", email_verified=True)
    response = client.get("/auth/google/callback", params={"code": "c", "state": params["state"]}, follow_redirects=False)
    assert "reason=provider" in response.headers["location"]
    with client.app.state.db.session() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"] == 0


def test_providers_are_off_until_keys_are_set(portal):
    client = portal(KIT_GOOGLE_CLIENT_ID="", KIT_APPLE_PRIVATE_KEY="")
    assert client.get("/auth/google/start", follow_redirects=False).status_code == 404
    assert client.get("/auth/apple/start", follow_redirects=False).status_code == 404
    assert client.get("/api/public-config").json()["sign_in"] == {"google": False, "apple": False, "email_signup": True, "client_signup": True}


# --- Linking rules ------------------------------------------------------------------------------

def test_verified_google_email_links_to_the_owner_created_client_and_their_records(portal):
    client = portal()
    db = client.app.state.db
    family = add_user(db, email="farah@example.test", password="FamilyPortal!26", role="family", first_name="Farah", iterations=120000)
    with db.session() as conn:
        conn.execute("INSERT INTO invoices(family_id,description,amount_cents,status,created_by,created_at) VALUES(?,?,?,?,?,?)",
                     (family, "Term fees", 12000, "issued", family, "2026-11-01T00:00:00+00:00"))
    response = google_sign_in(client, sub="g-farah", email="Farah@Example.test", given_name="Farah", family_name="Example")
    assert "auth=linked_auto" in response.headers["location"]
    state = me(client)
    assert state["user"]["id"] == family and state["next"] == "mfa_setup"
    assert state["user"]["last_name"] == "Example"  # was blank, so it is filled in
    enrol(client)
    assert [row["description"] for row in client.get("/api/invoices").json()["invoices"]] == ["Term fees"]
    methods = client.get("/api/me/security").json()["methods"]
    assert {item["provider"] for item in methods} == {"email", "google"}
    assert "identity_linked" in audit_actions(client)


def test_unverified_email_never_links_until_the_email_link_is_clicked(portal):
    client = portal()
    db = client.app.state.db
    family = add_user(db, email="sam@example.test", password="FamilyPortal!26", role="family", first_name="Sam", iterations=120000)
    response = google_sign_in(client, sub="g-sam", email="sam@example.test", verified=False)
    assert "auth=check_email" in response.headers["location"]
    assert client.get("/api/me").status_code == 401
    with db.session() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM auth_identities").fetchone()["n"] == 0
        assert conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"] == 1
    mail = client.outbox[-1]
    assert mail["to"] == "sam@example.test"
    token = mail["body"].split("verify=")[1].split()[0]
    with db.session() as conn:
        stored = conn.execute("SELECT body FROM outbound_messages ORDER BY id DESC LIMIT 1").fetchone()["body"]
    assert token not in stored
    verified = client.post("/api/auth/verify-email", json={"token": token})
    assert verified.status_code == 200 and verified.json()["outcome"] == "linked"
    assert verified.json()["user"]["id"] == family
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 400
    client.cookies.clear()
    google_sign_in(client, sub="g-sam", email="sam@example.test", verified=False)
    assert me(client)["user"]["id"] == family


def test_staff_accounts_are_not_auto_linked_even_with_a_verified_email(portal):
    client = portal()
    staff = add_user(client.app.state.db, email="sasha@example.test", password="StaffPortal!26", role="staff", first_name="Sasha", iterations=120000)
    response = google_sign_in(client, sub="g-sasha", email="sasha@example.test")
    assert "auth=check_email" in response.headers["location"]
    with client.app.state.db.session() as conn:
        assert not conn.execute("SELECT 1 FROM auth_identities WHERE user_id=?", (staff,)).fetchone()


def test_guest_bookings_join_the_account_after_email_verification(portal):
    client = portal()
    db = client.app.state.db
    with db.session() as conn:
        class_id = conn.execute("INSERT INTO classes(title,level,weekday,start_time,duration_minutes,capacity,price_cents,active) VALUES('Intro','',1,'10:00',30,4,0,1)").lastrowid
        conn.execute("""INSERT INTO bookings(class_id,occurrence_date,guest_name,guest_email,status,cancel_token_hash,created_at)
                        VALUES(?,?,?,?,?,?,?)""", (class_id, "2026-12-07", "Ana Guest", "ana@example.test", "booked", "x", "2026-11-20T00:00:00+00:00"))
    sent = client.post("/api/signup", json={"email": "ana@example.test", "password": "A-long-password-9", "first_name": "Ana"})
    assert sent.status_code == 200 and sent.json() == {"ok": True}
    token = client.outbox[-1]["body"].split("verify=")[1].split()[0]
    with db.session() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"] == 0
    result = client.post("/api/auth/verify-email", json={"token": token}).json()
    assert result["outcome"] == "created" and result["next"] == "mfa_setup"
    with db.session() as conn:
        assert conn.execute("SELECT family_id FROM bookings").fetchone()["family_id"] == result["user"]["id"]
    assert "guest_bookings_attached" in audit_actions(client)
    # Password sign-in now works, behind two-factor.
    client.cookies.clear()
    login = client.post("/api/login", json={"email": "ana@example.test", "password": "A-long-password-9"})
    assert login.status_code == 200 and login.json()["next"] == "mfa_setup"


def test_signup_answers_the_same_for_existing_addresses_and_is_rate_limited(portal):
    client = portal()
    add_user(client.app.state.db, email="taken@example.test", password="FamilyPortal!26", role="family", first_name="T", iterations=120000)
    body = {"email": "taken@example.test", "password": "A-long-password-9", "first_name": "T"}
    assert client.post("/api/signup", json=body).json() == {"ok": True}
    assert client.post("/api/signup", json=body).json() == {"ok": True}
    assert client.post("/api/signup", json=body).json() == {"ok": True}
    assert client.post("/api/signup", json=body).status_code == 429


def test_apple_name_arrives_once_relay_email_is_flagged_and_claim_merges(portal):
    client = portal()
    db = client.app.state.db
    usual = add_user(db, email="ivy@example.test", password="FamilyPortal!26", role="family", first_name="Ivy", iterations=120000)
    response = apple_sign_in(client, user={"name": {"firstName": "Ivy", "lastName": "Example"}, "email": "abc123@privaterelay.appleid.com"})
    assert response.status_code == 303 and "auth=welcome" in response.headers["location"], response.headers["location"]
    sent = client.apple.requests[-1]
    assert jwt.get_unverified_header(sent["client_secret"][0])["alg"] == "ES256"
    state = me(client)
    assert state["relay"] is True and state["user"]["first_name"] == "Ivy" and state["user"]["last_name"] == "Example"
    relay_user = state["user"]["id"]
    assert relay_user != usual
    # Second Apple sign-in carries no name; nothing is blanked.
    client.cookies.clear()
    apple_sign_in(client)
    state = me(client)
    assert state["user"]["id"] == relay_user and state["user"]["first_name"] == "Ivy"
    claim = client.post("/api/auth/claim", json={"email": "ivy@example.test"})
    assert claim.status_code == 200
    token = client.outbox[-1]["body"].split("verify=")[1].split()[0]
    merged = client.post("/api/auth/verify-email", json={"token": token})
    assert merged.status_code == 200 and merged.json()["user"]["id"] == usual
    client.cookies.clear()
    apple_sign_in(client)
    assert me(client)["user"]["id"] == usual
    assert "account_merged" in audit_actions(client)


def test_methods_can_be_added_and_removed_but_never_the_last_one(portal):
    client = portal()
    google_sign_in(client, sub="g-only", email="solo@example.test", given_name="Solo")
    me(client)
    client.post("/api/me/details", json={"first_name": "Solo"})
    enrol(client)
    methods = client.get("/api/me/security").json()["methods"]
    assert [item["provider"] for item in methods] == ["google"]
    assert client.delete(f"/api/me/methods/{methods[0]['id']}").status_code == 409
    assert client.post("/api/me/password", json={"password": "Another-long-pass-1"}).status_code == 200
    # Link Apple from the profile, then unlink Google.
    params = start(client, "apple", intent="link")
    client.apple.next_token = id_token(iss="https://appleid.apple.com", aud=APPLE_ID, sub="a-solo", nonce=params["nonce"], email="solo@example.test", email_verified=True)
    client.cookies.set("portal_oauth_apple", params["state"], domain="testserver.local", path="/auth/apple/")
    linked = client.post("/auth/apple/callback", data={"code": "c", "state": params["state"]}, follow_redirects=False)
    assert "auth=linked" in linked.headers["location"]
    providers = {item["provider"]: item["id"] for item in client.get("/api/me/security").json()["methods"]}
    assert set(providers) == {"email", "google", "apple"}
    assert client.delete(f"/api/me/methods/{providers['google']}").status_code == 200
    actions = audit_actions(client)
    assert actions.count("identity_linked") >= 3 and "identity_unlinked" in actions


def test_a_provider_account_cannot_be_linked_to_two_people(portal):
    client = portal()
    google_sign_in(client, sub="g-shared", email="first@example.test")
    client.cookies.clear()
    add_user(client.app.state.db, email="second@example.test", password="SecondPortal!26", role="family", first_name="S", iterations=120000)
    signed = client.post("/api/login", json={"email": "second@example.test", "password": "SecondPortal!26"})
    client.headers["X-CSRF-Token"] = signed.json()["csrf_token"]
    enrol(client)
    params = start(client, "google", intent="link")
    client.google.next_token = id_token(iss="https://accounts.google.com", aud=GOOGLE_ID, sub="g-shared", nonce=params["nonce"], email="first@example.test", email_verified=True)
    response = client.get("/auth/google/callback", params={"code": "c", "state": params["state"]}, follow_redirects=False)
    assert "reason=elsewhere" in response.headers["location"]
    assert "identity_link_refused" in audit_actions(client)


# --- Two-factor ---------------------------------------------------------------------------------

def make_member(client, email="member@example.test", role="family"):
    add_user(client.app.state.db, email=email, password="MemberPortal!26", role=role, first_name="Mo", iterations=120000)
    signed = client.post("/api/login", json={"email": email, "password": "MemberPortal!26"})
    client.headers["X-CSRF-Token"] = signed.json()["csrf_token"]
    return enrol(client)


def test_every_role_must_enrol_and_a_pending_session_cannot_replace_the_factor(portal):
    client = portal()
    for role in ("family", "staff", "manager", "owner"):
        client.cookies.clear()
        add_user(client.app.state.db, email=f"{role}@example.test", password="MemberPortal!26", role=role, first_name="R", iterations=120000)
        signed = client.post("/api/login", json={"email": f"{role}@example.test", "password": "MemberPortal!26"})
        assert signed.json()["next"] == "mfa_setup", role
        client.headers["X-CSRF-Token"] = signed.json()["csrf_token"]
        assert client.get("/api/dashboard").status_code == 403
        enrol(client)
        assert client.get("/api/dashboard").status_code == 200
    # Password alone (no code) now gives only a pending session, and it cannot set up a new authenticator.
    client.cookies.clear()
    signed = client.post("/api/login", json={"email": "family@example.test", "password": "MemberPortal!26"})
    assert signed.json()["next"] == "mfa_challenge"
    client.headers["X-CSRF-Token"] = signed.json()["csrf_token"]
    assert client.post("/api/mfa/setup", json={}).status_code == 403
    assert client.post("/api/me/details", json={"first_name": "Hijack"}).status_code == 403
    assert client.post("/api/mfa/disable", json={}).status_code == 403


def test_recovery_codes_are_hashed_single_use_and_codes_are_rate_limited(portal):
    client = portal()
    secret, done = make_member(client)
    code = done["recovery_codes"][0]
    with client.app.state.db.session() as conn:
        stored = [row["code_hash"] for row in conn.execute("SELECT code_hash FROM mfa_recovery_codes").fetchall()]
    assert len(stored) == 10 and code.replace("-", "") not in " ".join(stored)
    client.cookies.clear()
    signed = client.post("/api/login", json={"email": "member@example.test", "password": "MemberPortal!26"})
    client.headers["X-CSRF-Token"] = signed.json()["csrf_token"]
    ok = client.post("/api/mfa/verify", json={"method": "recovery", "code": code.upper()})
    assert ok.status_code == 200 and ok.json()["next"] == "ready"
    client.cookies.clear()
    signed = client.post("/api/login", json={"email": "member@example.test", "password": "MemberPortal!26"})
    client.headers["X-CSRF-Token"] = signed.json()["csrf_token"]
    assert client.post("/api/mfa/verify", json={"method": "recovery", "code": code}).status_code == 401
    for _ in range(4):  # five failures in total, counting the spent recovery code
        assert client.post("/api/mfa/verify", json={"method": "totp", "code": "000000"}).status_code == 401
    assert client.post("/api/mfa/verify", json={"method": "totp", "code": "000000"}).status_code == 429
    assert client.post("/api/mfa/verify", json={"method": "totp", "code": totp(secret)}).status_code == 429


def test_remember_device_skips_the_challenge_for_30_days_and_owner_reset_clears_it(portal):
    client = portal()
    secret, _ = make_member(client)
    client.cookies.clear()
    signed = client.post("/api/login", json={"email": "member@example.test", "password": "MemberPortal!26"})
    client.headers["X-CSRF-Token"] = signed.json()["csrf_token"]
    first_session = client.cookies.get("portal_session")
    verified = client.post("/api/mfa/verify", json={"method": "totp", "code": totp(secret), "remember_device": True})
    assert verified.status_code == 200
    assert client.cookies.get("portal_session") != first_session  # rotated after the second factor
    device = client.cookies.get("portal_device")
    assert device and device.count(".") == 2
    client.cookies.delete("portal_session")
    again = client.post("/api/login", json={"email": "member@example.test", "password": "MemberPortal!26"})
    assert again.json()["next"] == "ready"
    # A tampered device cookie does nothing.
    client.cookies.clear()
    client.cookies.set("portal_device", device[:-2] + "xx", domain="testserver.local")
    assert client.post("/api/login", json={"email": "member@example.test", "password": "MemberPortal!26"}).json()["next"] == "mfa_challenge"
    # Owner resets the member's two-factor; a manager cannot.
    db = client.app.state.db
    member_id = me(client)["user"]["id"]
    client.cookies.clear()
    make_member(client, email="boss@example.test", role="owner")
    people = client.get("/api/users").json()["users"]
    assert any(person["id"] == member_id and person["mfa_enrolled"] for person in people)
    assert client.post(f"/api/users/{member_id}/mfa-reset", json={}).status_code == 200
    with db.session() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM trusted_devices WHERE user_id=?", (member_id,)).fetchone()["n"] == 0
        assert conn.execute("SELECT mfa_enabled FROM users WHERE id=?", (member_id,)).fetchone()["mfa_enabled"] == 0
    assert "mfa_reset" in audit_actions(client)
    client.cookies.clear()
    make_member(client, email="mgr@example.test", role="manager")
    assert client.post(f"/api/users/{member_id}/mfa-reset", json={}).status_code == 403


def test_email_codes_are_a_client_fallback_only_when_the_owner_turns_them_on(portal):
    client = portal()
    make_member(client, email="boss@example.test", role="owner")
    owner_headers = dict(client.headers)
    owner_cookies = dict(client.cookies)
    client.cookies.clear()
    make_member(client, email="client@example.test")
    client.cookies.clear()
    signed = client.post("/api/login", json={"email": "client@example.test", "password": "MemberPortal!26"})
    client.headers["X-CSRF-Token"] = signed.json()["csrf_token"]
    assert signed.json()["mfa"]["email"] is False
    assert client.post("/api/mfa/email-code", json={}).status_code == 403
    pending = dict(client.cookies)
    client.cookies.clear()
    for name, value in owner_cookies.items():
        client.cookies.set(name, value, domain="testserver.local")
    client.headers.update(owner_headers)
    assert client.put("/api/auth-settings", json={"client_email_2fa": True}).status_code == 200
    client.cookies.clear()
    for name, value in pending.items():
        client.cookies.set(name, value, domain="testserver.local")
    client.headers["X-CSRF-Token"] = signed.json()["csrf_token"]
    assert client.post("/api/mfa/email-code", json={}).status_code == 200
    code = client.outbox[-1]["body"].split()[4]
    assert code.isdigit() and len(code) == 6
    with client.app.state.db.session() as conn:
        assert code not in conn.execute("SELECT body FROM outbound_messages ORDER BY id DESC LIMIT 1").fetchone()["body"]
    done = client.post("/api/mfa/verify", json={"method": "email", "code": code})
    assert done.status_code == 200 and done.json()["next"] == "ready"
    # Staff never get the email fallback.
    client.cookies.clear()
    make_member(client, email="staffer@example.test", role="staff")
    client.cookies.clear()
    signed = client.post("/api/login", json={"email": "staffer@example.test", "password": "MemberPortal!26"})
    client.headers["X-CSRF-Token"] = signed.json()["csrf_token"]
    assert client.post("/api/mfa/email-code", json={}).status_code == 403


def test_passkey_options_and_a_forged_registration(portal):
    client = portal()
    add_user(client.app.state.db, email="pk@example.test", password="MemberPortal!26", role="family", first_name="P", iterations=120000)
    signed = client.post("/api/login", json={"email": "pk@example.test", "password": "MemberPortal!26"})
    client.headers["X-CSRF-Token"] = signed.json()["csrf_token"]
    options = client.post("/api/mfa/passkey/register-options", json={})
    assert options.status_code == 200, options.text
    body = options.json()
    assert body["rp"]["id"] == "testserver" and body["challenge"] and body["user"]["name"] == "pk@example.test"
    forged = {"id": "AAAA", "rawId": "AAAA", "type": "public-key", "response": {"clientDataJSON": "e30", "attestationObject": "oA"}}
    assert client.post("/api/mfa/passkey/register", json={"credential": forged}).status_code == 400
    # The challenge is single-use.
    assert client.post("/api/mfa/passkey/register", json={"credential": forged}).status_code == 400
    assert me(client)["next"] == "mfa_setup"


def test_demo_accounts_all_have_totp_and_the_bypass_is_demo_only(portal):
    client = portal(KIT_DEMO="true")
    demo = client.get("/api/demo").json()
    assert all(account["mfa"] for account in demo["accounts"])
    for account in demo["accounts"]:
        client.cookies.clear()
        signed = client.post("/api/login", json={"email": account["email"], "password": demo["password"], "code": totp(demo["mfa_secret"])})
        assert signed.status_code == 200 and signed.json()["next"] == "ready", account
    client.cookies.clear()
    entered = client.post("/api/demo/enter", json={"role": "family"})
    assert entered.json()["next"] == "ready"
    assert "demo_enter" in audit_actions(client)


def test_export_leaves_out_sign_in_secrets(portal):
    client = portal()
    make_member(client, email="boss@example.test", role="owner")
    import io
    import zipfile
    archive = zipfile.ZipFile(io.BytesIO(client.get("/api/export/csv").content))
    names = set(archive.namelist())
    assert "auth_identities.csv" in names
    assert not names & {"email_tokens.csv", "mfa_recovery_codes.csv", "trusted_devices.csv", "oauth_states.csv"}
    assert "mfa_pending_secret" not in archive.read("users.csv").decode()
