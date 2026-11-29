"""Security and workflow checks for the lesson portal kit."""
import importlib
import os
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.security import new_mfa_secret, totp  # noqa: E402
from app.seed import add_user  # noqa: E402

from pg_helper import postgres_schema  # noqa: E402


@pytest.fixture
def make_client(tmp_path_factory, monkeypatch):
    stacks = []

    def _make(**env):
        monkeypatch.setenv("KIT_SQLITE_PATH", str(tmp_path_factory.mktemp("kit") / "portal.db"))
        monkeypatch.setenv("KIT_DEMO", "false")
        monkeypatch.setenv("KIT_ENV", "development")
        monkeypatch.setenv("KIT_SESSION_SECRET", "test-secret-test-secret-test-secret-1")
        monkeypatch.setenv("KIT_XERO_ENABLED", "false")
        monkeypatch.setenv("KIT_PASSWORD_ITERATIONS", "120000")
        monkeypatch.delenv("KIT_DATABASE_URL", raising=False)
        monkeypatch.delenv("DATABASE_URL", raising=False)
        for name in (
            "KIT_SMTP_HOST", "KIT_SMTP_PORT", "KIT_SMTP_USERNAME", "KIT_SMTP_PASSWORD", "KIT_SMTP_FROM", "KIT_SMTP_TLS",
            "KIT_PAYMENTS_ENABLED", "KIT_PAYMENT_MODE", "KIT_PAYMENT_LINK", "KIT_PAYMENT_INSTRUCTIONS", "KIT_STRIPE_PAYMENT_LINK",
        ):
            monkeypatch.delenv(name, raising=False)
        sqlite_only = env.pop("_sqlite", False)
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        stack = ExitStack()
        target = "" if sqlite_only else postgres_schema(stack)
        if target:
            monkeypatch.setenv("KIT_DATABASE_URL", target)
        from app.main import create_app
        import app.config as config
        importlib.reload(config)
        app = create_app()
        client = stack.enter_context(TestClient(app))
        stacks.append(stack)
        return client

    yield _make
    for stack in stacks:
        stack.close()


# Two-factor is mandatory for every role. Accounts these tests create without an authenticator
# enrol one on their first sign-in, exactly as a real person would, and reuse it afterwards.
ENROLLED: dict[tuple[int, str], str] = {}


def login(client, email, password, secret=None):
    body = {"email": email, "password": password}
    key = (id(client.app), email)
    secret = secret or ENROLLED.get(key)
    if secret:
        body["code"] = totp(secret)
    response = client.post("/api/login", json=body)
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    state = response.json()
    if state["next"] == "mfa_setup":
        setup = client.post("/api/mfa/setup", json={})
        assert setup.status_code == 200, setup.text
        confirmed = client.post("/api/mfa/confirm", json={"code": totp(setup.json()["secret"])})
        assert confirmed.status_code == 200, confirmed.text
        ENROLLED[key] = setup.json()["secret"]
        state = confirmed.json()
        client.headers["X-CSRF-Token"] = state["csrf_token"]
    assert state["next"] == "ready", state
    return state


def build_world(client):
    db = client.app.state.db
    iterations = client.app.state.settings.password_iterations
    owner_secret = new_mfa_secret()
    manager_secret = new_mfa_secret()
    owner = add_user(db, email="owner@example.test", password="OwnerPortal!26", role="owner", first_name="Olive",
                     mfa_secret=owner_secret, mfa_enabled=1, iterations=iterations)
    manager = add_user(db, email="manager@example.test", password="ManagerPortal!26", role="manager", first_name="Morgan",
                       mfa_secret=manager_secret, mfa_enabled=1, iterations=iterations)
    staff = add_user(db, email="staff@example.test", password="StaffPortal!26", role="staff", first_name="Sasha", iterations=iterations)
    family = add_user(db, email="family@example.test", password="FamilyPortal!26", role="family", first_name="Farah", iterations=iterations)
    other = add_user(db, email="other@example.test", password="OtherPortal!26", role="family", first_name="Omar", iterations=iterations)
    with db.session() as conn:
        participant = conn.execute(
            "INSERT INTO participants(family_id,first_name,last_name,level,care_alert,active,created_at) VALUES(?,?,?,?,?,1,?)",
            (family, "Leo", "Example", "Foundations", "Inhaler at the desk", "2026-11-12T00:00:00+00:00"),
        ).lastrowid
        hidden = conn.execute(
            "INSERT INTO participants(family_id,first_name,last_name,level,care_alert,active,created_at) VALUES(?,?,?,?,?,1,?)",
            (other, "Noor", "Example", "Beginner", "Private", "2026-11-12T00:00:00+00:00"),
        ).lastrowid
        class_id = conn.execute(
            "INSERT INTO classes(title,level,weekday,start_time,duration_minutes,capacity,price_cents,instructor_id,active) VALUES(?,?,?,?,?,?,?,?,1)",
            ("Weekday foundations", "Foundations", 1, "16:00", 30, 6, 2500, staff),
        ).lastrowid
        enrolment = conn.execute(
            "INSERT INTO enrolments(participant_id,class_id,status,created_at) VALUES(?,?,?,?)",
            (participant, class_id, "confirmed", "2026-11-12T00:00:00+00:00"),
        ).lastrowid
    return {"owner": owner, "manager": manager, "staff": staff, "family": family, "other": other,
            "participant": participant, "hidden": hidden, "class_id": class_id, "enrolment": enrolment,
            "owner_secret": owner_secret, "manager_secret": manager_secret}


def test_health_and_public_config_hide_secrets(make_client):
    client = make_client(_sqlite=True)  # asserts the SQLite health shape
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["database"] == "sqlite"
    assert health.json()["xero_enabled"] is False
    assert "secret" not in health.text.lower()
    config = client.get("/api/public-config").json()
    assert config["business_name"]
    assert config["labels"]["participant"]
    assert config["xero_enabled"] is False
    assert client.get("/api/demo").status_code == 404


def test_csrf_sessions_and_record_boundaries(make_client):
    client = make_client()
    world = build_world(client)
    login(client, "family@example.test", "FamilyPortal!26")
    saved = client.headers.pop("X-CSRF-Token")
    denied = client.post("/api/messages", json={"body": "Hello from the family"})
    assert denied.status_code == 403
    client.headers["X-CSRF-Token"] = saved
    sent = client.post("/api/messages", json={"body": "Hello from the family"})
    assert sent.status_code == 200, sent.text
    people = client.get("/api/participants").json()["participants"]
    assert [row["id"] for row in people] == [world["participant"]]
    assert "care_alert" not in people[0]
    assert "Inhaler" not in client.get(f"/api/participants/{world['participant']}/notes").text
    assert client.get(f"/api/participants/{world['participant']}/notes").status_code == 403
    client.cookies.clear()
    login(client, "other@example.test", "OtherPortal!26")
    assert world["participant"] not in [row["id"] for row in client.get("/api/participants").json()["participants"]]
    client.cookies.clear()
    login(client, "staff@example.test", "StaffPortal!26")
    note = client.post(f"/api/participants/{world['participant']}/notes", json={"note": "Keep the inhaler nearby", "flagged": True})
    assert note.status_code == 200, note.text
    assert client.get(f"/api/participants/{world['hidden']}/notes").status_code == 404
    assert "Private" not in client.get("/api/participants").text


def test_owner_mfa_is_mandatory_and_cannot_be_disabled(make_client):
    client = make_client()
    db = client.app.state.db
    iterations = client.app.state.settings.password_iterations
    add_user(db, email="new-owner@example.test", password="OwnerPortal!26", role="owner", first_name="Nia", iterations=iterations)
    signed = client.post("/api/login", json={"email": "new-owner@example.test", "password": "OwnerPortal!26"})
    assert signed.status_code == 200 and signed.json()["next"] == "mfa_setup"
    client.headers["X-CSRF-Token"] = signed.json()["csrf_token"]
    assert client.get("/api/participants").status_code == 403
    setup = client.post("/api/mfa/setup", json={})
    assert setup.status_code == 200, setup.text
    assert client.post("/api/mfa/confirm", json={"code": "000000"}).status_code == 400
    confirmed = client.post("/api/mfa/confirm", json={"code": totp(setup.json()["secret"])})
    assert confirmed.status_code == 200
    client.headers["X-CSRF-Token"] = confirmed.json()["csrf_token"]
    assert client.get("/api/participants").status_code == 200
    assert client.post("/api/mfa/disable", json={}).status_code == 409


def test_enrolment_attendance_clock_and_notices(make_client):
    client = make_client()
    world = build_world(client)
    login(client, "family@example.test", "FamilyPortal!26")
    requested = client.post("/api/enrolments", json={"participant_id": world["participant"], "class_id": world["class_id"]})
    assert requested.status_code == 200, requested.text
    assert requested.json()["status"] == "requested"
    client.cookies.clear()
    login(client, "staff@example.test", "StaffPortal!26")
    assert client.post(f"/api/enrolments/{requested.json()['id']}/confirm", json={}).status_code == 200
    marked = client.post("/api/attendance", json={"enrolment_id": world["enrolment"], "occurrence_date": "2026-11-16", "status": "present"})
    assert marked.status_code == 200, marked.text
    assert marked.json()["counts"]["present"] == 1
    log = client.get("/api/lesson-log").json()["entries"]
    assert log[0]["present"] == 1 and log[0]["occurrence_date"] == "2026-11-16"
    assert client.post("/api/clock", json={"action": "in"}).status_code == 200
    assert client.post("/api/clock", json={"action": "in"}).status_code == 409
    assert client.post("/api/clock", json={"action": "out"}).json()["status"] == "closed"
    client.cookies.clear()
    login(client, "owner@example.test", "OwnerPortal!26", world["owner_secret"])
    held = client.post("/api/notices", json={"audience": "families", "title": "Holiday closure", "body": "No classes that day.", "channel": "email"})
    assert held.json()["status"] == "held"
    immediate = client.post("/api/notices", json={"audience": "families", "title": "Bring a towel", "body": "A towel is enough.", "channel": "in_app"})
    assert immediate.json()["status"] == "published"
    client.cookies.clear()
    login(client, "family@example.test", "FamilyPortal!26")
    titles = [row["title"] for row in client.get("/api/notices").json()["notices"]]
    assert "Bring a towel" in titles and "Holiday closure" not in titles
    client.cookies.clear()
    login(client, "manager@example.test", "ManagerPortal!26", world["manager_secret"])
    approved = client.post(f"/api/notices/{held.json()['id']}/approve", json={})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "queued"
    assert "Nothing was sent" in approved.json()["delivery"]


def test_invoice_requires_approval_and_xero_stays_optional(make_client):
    client = make_client()
    world = build_world(client)
    calls = []
    client.app.state.xero.enabled = False
    login(client, "manager@example.test", "ManagerPortal!26", world["manager_secret"])
    draft = client.post("/api/invoices", json={"family_id": world["family"], "description": "November classes", "amount_cents": 2500})
    assert draft.status_code == 200, draft.text
    assert client.post(f"/api/invoices/{draft.json()['id']}/send", json={}).status_code == 409
    assert client.post(f"/api/invoices/{draft.json()['id']}/approve", json={}).status_code == 200
    issued = client.post(f"/api/invoices/{draft.json()['id']}/send", json={})
    assert issued.status_code == 200, issued.text
    assert issued.json()["provider"] is None
    assert issued.json()["provider_status"] == "not_configured"
    assert calls == []
    client.app.state.xero.enabled = True
    client.app.state.xero._transport = lambda invoice, contact: calls.append(invoice["id"]) or {"provider_id": "DRAFT-1"}
    second = client.post("/api/invoices", json={"family_id": world["family"], "description": "December classes", "amount_cents": 2500}).json()["id"]
    assert client.post(f"/api/invoices/{second}/send", json={}).status_code == 409
    assert calls == []
    assert client.post(f"/api/invoices/{second}/approve", json={}).status_code == 200
    sent = client.post(f"/api/invoices/{second}/send", json={})
    assert sent.status_code == 200, sent.text
    assert sent.json()["provider"] == "xero" and sent.json()["provider_id"] == "DRAFT-1"
    assert calls == [second]
    client.cookies.clear()
    login(client, "family@example.test", "FamilyPortal!26")
    own = client.get("/api/invoices").json()["invoices"]
    assert {row["description"] for row in own} == {"November classes", "December classes"}
    assert "provider_id" not in own[0]


def test_unknown_login_is_generic_and_rate_limited(make_client):
    client = make_client()
    for _ in range(8):
        assert client.post("/api/login", json={"email": "missing@example.test", "password": "nope"}).status_code == 401
    assert client.post("/api/login", json={"email": "missing@example.test", "password": "nope"}).status_code == 429


def test_demo_mode_seeds_fiction_and_production_refuses_it(make_client, monkeypatch):
    client = make_client(KIT_DEMO="true")
    demo = client.get("/api/demo")
    assert demo.status_code == 200
    assert demo.json()["fictional"] is True
    entered = client.post("/api/demo/enter", json={"role": "family"})
    assert entered.status_code == 200, entered.text
    client.headers["X-CSRF-Token"] = entered.json()["csrf_token"]
    assert client.get("/api/me").json()["user"]["role"] == "family"
    assert client.get("/api/dashboard").status_code == 200
    monkeypatch.setenv("KIT_ENV", "production")
    monkeypatch.setenv("KIT_DEMO", "true")
    monkeypatch.setenv("KIT_SESSION_SECRET", "production-secret-production-secret")
    monkeypatch.setenv("KIT_DATA_KEY", "production-data-key-production-data-key")
    from app.main import create_app
    with pytest.raises(RuntimeError, match="Demo mode"):
        create_app()


def test_notes_are_encrypted_sessions_are_hashed_and_times_are_real(make_client):
    client = make_client()
    world = build_world(client)
    login(client, "staff@example.test", "StaffPortal!26")
    saved = client.post(f"/api/participants/{world['participant']}/notes", json={"note": "Keep the labelled packet with the team", "flagged": False})
    assert saved.status_code == 200, saved.text
    with client.app.state.db.session() as conn:
        stored = conn.execute("SELECT note FROM care_notes ORDER BY id DESC LIMIT 1").fetchone()["note"]
    assert stored.startswith("enc:v1:")
    assert "packet" not in stored.casefold()
    assert "packet" in client.get(f"/api/participants/{world['participant']}/notes").text.casefold()
    from app.security import session_digest
    raw = client.cookies.get("portal_session")
    with client.app.state.db.session() as conn:
        assert conn.execute("SELECT id FROM sessions WHERE id=?", (raw,)).fetchone() is None
        assert conn.execute("SELECT id FROM sessions WHERE id=?", (session_digest(raw),)).fetchone()
    client.cookies.clear()
    login(client, "owner@example.test", "OwnerPortal!26", world["owner_secret"])
    rejected = client.post("/api/classes", json={"title": "Evening slot", "weekday": 2, "start_time": "99:99", "duration_minutes": 30, "capacity": 4, "price_cents": 1000})
    assert rejected.status_code == 422


def test_waitlist_enquiries_and_first_run_wording(make_client):
    client = make_client()
    assert client.get("/api/public-config").json()["needs_setup"] is True
    created = client.post("/api/setup", json={"business_type": "clinic", "business_name": "Example Clinic", "owner_name": "Ada Example", "owner_email": "ada@example.test", "owner_password": "A-long-password-1"})
    assert created.status_code == 200, created.text
    assert client.get("/api/public-config").json()["labels"]["participant"] == "Patient"
    assert client.post("/api/demo/enter", json={"role": "family"}).status_code == 404
    fresh = make_client()
    world = build_world(fresh)
    with fresh.app.state.db.session() as conn:
        conn.execute("UPDATE classes SET capacity=1 WHERE id=?", (world["class_id"],))
    login(fresh, "family@example.test", "FamilyPortal!26")
    waiting = fresh.post("/api/enrolments", json={"participant_id": world["participant"], "class_id": world["class_id"]})
    assert waiting.status_code == 200, waiting.text
    assert waiting.json()["status"] == "waitlist"
    fresh.cookies.clear()
    assert fresh.post("/api/enquiries", json={"name": "Casey Example", "email": "casey@example.test", "message": "Is Thursday afternoon free?"}).status_code == 200
    login(fresh, "staff@example.test", "StaffPortal!26")
    assert fresh.get("/api/enquiries").json()["enquiries"][0]["name"] == "Casey Example"
    assert fresh.post(f"/api/waitlist/{waiting.json()['id']}/book", json={}).status_code == 409


def test_brand_check_passes():
    script = ROOT / "scripts" / "check_unbranded.py"
    result = subprocess.run([sys.executable, str(script)], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
