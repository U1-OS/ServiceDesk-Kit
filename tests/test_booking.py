"""Public booking, reminders, credits, intake and optional payment links."""
import importlib
import sys
from contextlib import ExitStack
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_portal import build_world, login  # noqa: E402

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


def next_slot(client, class_id):
    payload = client.get("/api/public/open-times").json()
    match = [row for row in payload["times"] if row["class_id"] == class_id]
    assert match, payload
    return match[0]


def test_public_booking_cancel_window_and_full_time(make_client):
    client = make_client()
    world = build_world(client)
    slot = next_slot(client, world["class_id"])
    assert slot["remaining"] == 5
    booked = client.post("/api/public/bookings", json={
        "class_id": world["class_id"],
        "occurrence_date": slot["occurrence_date"],
        "name": "Casey Example",
        "email": "casey@example.test",
        "phone": "+61 400 000 222",
    })
    assert booked.status_code == 200, booked.text
    body = booked.json()
    assert body["status"] == "booked"
    assert body["cancel_token"]
    assert "No mailer configured. Nothing was sent." in body["delivery"]
    again = client.post("/api/public/bookings", json={
        "class_id": world["class_id"],
        "occurrence_date": slot["occurrence_date"],
        "name": "Casey Example",
        "email": "casey@example.test",
        "phone": "+61 400 000 222",
    })
    assert again.status_code == 409
    login(client, "owner@example.test", "OwnerPortal!26", world["owner_secret"])
    policy = client.put("/api/booking-policy", json={
        "public_enabled": True,
        "cancel_window_hours": 24 * 40,
        "reminder_hours": 24,
        "cancellation_policy": "Cancel well before the visit.",
        "noshow_policy": "A missed time may be recorded as a no-show.",
        "deposit_cents": 0,
    })
    assert policy.status_code == 200, policy.text
    client.cookies.clear()
    closed = client.post("/api/public/bookings/cancel", json={"cancel_token": body["cancel_token"]})
    assert closed.status_code == 409
    assert "cancel window" in closed.json()["detail"].lower()
    login(client, "staff@example.test", "StaffPortal!26")
    forced = client.post(f"/api/bookings/{body['id']}/cancel", json={})
    assert forced.status_code == 200, forced.text
    assert forced.json()["status"] == "cancelled"
    client.cookies.clear()
    login(client, "owner@example.test", "OwnerPortal!26", world["owner_secret"])
    client.put("/api/booking-policy", json={
        "public_enabled": True,
        "cancel_window_hours": 0,
        "reminder_hours": 24,
        "cancellation_policy": "Cancel until the start.",
        "noshow_policy": "A missed time may be recorded as a no-show.",
        "deposit_cents": 0,
    })
    client.cookies.clear()
    slot = next_slot(client, world["class_id"])
    opened = client.post("/api/public/bookings", json={
        "class_id": world["class_id"],
        "occurrence_date": slot["occurrence_date"],
        "name": "Casey Example",
        "email": "casey@example.test",
        "phone": "+61 400 000 222",
    })
    assert opened.status_code == 200, opened.text
    cancelled = client.post("/api/public/bookings/cancel", json={"cancel_token": opened.json()["cancel_token"]})
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    login(client, "owner@example.test", "OwnerPortal!26", world["owner_secret"])
    client.put("/api/booking-policy", json={
        "public_enabled": False,
        "cancel_window_hours": 24,
        "reminder_hours": 24,
        "cancellation_policy": "Public booking is closed.",
        "noshow_policy": "A missed time may be recorded as a no-show.",
        "deposit_cents": 0,
    })
    client.cookies.clear()
    assert client.get("/api/public/open-times").json()["times"] == []
    refused = client.post("/api/public/bookings", json={
        "class_id": world["class_id"],
        "occurrence_date": slot["occurrence_date"],
        "name": "Casey Example",
        "email": "casey@example.test",
    })
    assert refused.status_code == 403


def test_reminders_stay_queued_until_a_mailer_or_sms_hook_is_attached(make_client):
    client = make_client(KIT_SMTP_PASSWORD="super-secret-mail-password")
    world = build_world(client)
    assert "super-secret-mail-password" not in client.get("/api/health").text
    assert client.get("/api/health").json()["mailer_configured"] is False
    slot = next_slot(client, world["class_id"])
    booked = client.post("/api/public/bookings", json={
        "class_id": world["class_id"],
        "occurrence_date": slot["occurrence_date"],
        "name": "Casey Example",
        "email": "casey@example.test",
        "phone": "+61 400 111 222",
    })
    assert booked.status_code == 200, booked.text
    sent = []
    client.app.state.settings.smtp_host = "smtp.example.test"
    client.app.state.settings.smtp_from = "desk@example.test"
    client.app.state.mailer.transport = lambda message: sent.append(message)
    login(client, "manager@example.test", "ManagerPortal!26", world["manager_secret"])
    first = client.post("/api/outbound/process", json={})
    assert first.status_code == 200, first.text
    assert first.json()["sent"] >= 1
    assert "SMS stayed queued" in first.json()["delivery"]
    assert any(message["subject"].startswith("Confirmed:") for message in sent)
    queued = client.get("/api/outbound").json()["messages"]
    reminders = [row for row in queued if row["kind"] == "booking_reminder" and row["channel"] == "email"]
    assert reminders and reminders[0]["status"] == "queued"
    sms = [row for row in queued if row["channel"] == "sms"]
    assert sms and all(row["status"] == "queued" for row in sms)
    with client.app.state.db.session() as conn:
        conn.execute(
            "UPDATE outbound_messages SET scheduled_for=? WHERE kind='booking_reminder'",
            ("2000-01-01T00:00:00+00:00",),
        )
    sms_sent = []
    client.app.state.sms_transport = lambda phone, body: sms_sent.append((phone, body))
    second = client.post("/api/outbound/process", json={})
    assert second.status_code == 200, second.text
    assert second.json()["sent"] >= 1
    assert sms_sent and sms_sent[0][0] == "+61 400 111 222"
    client.cookies.clear()
    login(client, "family@example.test", "FamilyPortal!26")
    assert client.get("/api/outbound").status_code == 403


def test_credits_decrement_on_attendance_and_warn_when_low(make_client):
    client = make_client()
    world = build_world(client)
    login(client, "manager@example.test", "ManagerPortal!26", world["manager_secret"])
    created = client.post("/api/credit-packs", json={
        "family_id": world["family"],
        "name": "4 session pack",
        "kind": "pack",
        "sessions": 4,
        "low_balance_at": 2,
    })
    assert created.status_code == 200, created.text
    assert created.json()["sessions_remaining"] == 4
    assert created.json()["low"] is False
    membership = client.post("/api/credit-packs", json={
        "family_id": world["family"],
        "name": "Monthly membership",
        "kind": "membership",
        "sessions": 8,
        "low_balance_at": 1,
    })
    assert membership.status_code == 200, membership.text
    client.cookies.clear()
    login(client, "other@example.test", "OtherPortal!26")
    assert created.json()["pack_id"] not in [row["pack_id"] for row in client.get("/api/credit-packs").json()["packs"]]
    client.cookies.clear()
    login(client, "staff@example.test", "StaffPortal!26")
    marked = client.post("/api/attendance", json={"enrolment_id": world["enrolment"], "occurrence_date": "2026-11-17", "status": "present"})
    assert marked.status_code == 200, marked.text
    assert marked.json()["credits"]["sessions_remaining"] == 3
    assert marked.json()["credits"]["pack_id"] == created.json()["pack_id"]
    again = client.post("/api/attendance", json={"enrolment_id": world["enrolment"], "occurrence_date": "2026-11-17", "status": "present"})
    assert again.json()["credits"]["sessions_remaining"] == 3
    restored = client.post("/api/attendance", json={"enrolment_id": world["enrolment"], "occurrence_date": "2026-11-17", "status": "excused"})
    assert restored.json()["credits"]["sessions_remaining"] == 4
    client.post("/api/attendance", json={"enrolment_id": world["enrolment"], "occurrence_date": "2026-11-17", "status": "present"})
    client.post("/api/attendance", json={"enrolment_id": world["enrolment"], "occurrence_date": "2026-11-24", "status": "late"})
    low = client.post("/api/attendance", json={"enrolment_id": world["enrolment"], "occurrence_date": "2026-12-01", "status": "present"})
    assert low.json()["credits"]["sessions_remaining"] == 1
    assert low.json()["credits"]["low"] is True
    client.cookies.clear()
    login(client, "family@example.test", "FamilyPortal!26")
    own = client.get("/api/credit-packs").json()["packs"]
    assert own[1]["sessions_remaining"] == 1
    assert own[1]["low"] is True
    slot = next_slot(client, world["class_id"])
    visit = client.post("/api/bookings", json={
        "participant_id": world["participant"],
        "class_id": world["class_id"],
        "occurrence_date": slot["occurrence_date"],
    })
    assert visit.status_code == 200, visit.text
    client.cookies.clear()
    login(client, "staff@example.test", "StaffPortal!26")
    attended = client.post(f"/api/bookings/{visit.json()['id']}/attend", json={})
    assert attended.status_code == 200, attended.text
    assert attended.json()["status"] == "attended"
    assert attended.json()["credits"]["sessions_remaining"] == 0
    assert attended.json()["credits"]["status"] == "exhausted"
    missed = client.post(f"/api/bookings/{visit.json()['id']}/no-show", json={})
    assert missed.status_code == 200, missed.text
    assert missed.json()["credits"]["sessions_remaining"] == 1
    client.cookies.clear()
    login(client, "family@example.test", "FamilyPortal!26")
    hidden = client.get("/api/bookings").json()["bookings"]
    assert visit.json()["id"] in [row["id"] for row in hidden]
    assert "cancel_token" not in hidden[0]


def test_intake_blocks_the_first_portal_booking_until_the_waiver_is_accepted(make_client):
    client = make_client()
    created = client.post("/api/setup", json={
        "business_type": "clinic",
        "business_name": "Example Clinic",
        "owner_name": "Ada Example",
        "owner_email": "ada@example.test",
        "owner_password": "A-long-password-1",
    })
    assert created.status_code == 200, created.text
    from app.seed import add_user
    from app.security import new_mfa_secret
    secret = new_mfa_secret()
    db = client.app.state.db
    with db.session() as conn:
        conn.execute("UPDATE users SET mfa_secret=?, mfa_enabled=1 WHERE email=?", (secret, "ada@example.test"))
    family = add_user(db, email="patient@example.test", password="FamilyPortal!26", role="family", first_name="Pat", iterations=client.app.state.settings.password_iterations)
    with db.session() as conn:
        participant = conn.execute(
            "INSERT INTO participants(family_id,first_name,last_name,level,care_alert,active,created_at) VALUES(?,?,?,?,?,1,?)",
            (family, "Pat", "Example", "Consult", "", "2026-11-12T00:00:00+00:00"),
        ).lastrowid
        class_id = conn.execute(
            "INSERT INTO classes(title,level,weekday,start_time,duration_minutes,capacity,price_cents,instructor_id,active) VALUES(?,?,?,?,?,?,?,?,1)",
            ("Consult", "Consult", 2, "10:00", 40, 1, 9000, None),
        ).lastrowid
    login(client, "patient@example.test", "FamilyPortal!26")
    form = client.get("/api/intake")
    assert form.status_code == 200, form.text
    assert form.json()["required"] is True
    assert form.json()["submitted"] is False
    keys = {field["key"] for field in form.json()["template"]["fields"]}
    assert "visit_reason" in keys and "emergency_contact" in keys
    slot = next_slot(client, class_id)
    blocked = client.post("/api/bookings", json={"participant_id": participant, "class_id": class_id, "occurrence_date": slot["occurrence_date"]})
    assert blocked.status_code == 409
    assert "intake" in blocked.json()["detail"].lower()
    missing = client.post("/api/intake", json={"waiver_accepted": True, "answers": {"visit_reason": "First visit"}})
    assert missing.status_code == 400
    saved = client.post("/api/intake", json={
        "waiver_accepted": True,
        "participant_id": participant,
        "answers": {"visit_reason": "First visit", "medicines": "", "emergency_contact": "Sam Example"},
    })
    assert saved.status_code == 200, saved.text
    opened = client.post("/api/bookings", json={"participant_id": participant, "class_id": class_id, "occurrence_date": slot["occurrence_date"]})
    assert opened.status_code == 200, opened.text
    with db.session() as conn:
        stored = conn.execute("SELECT answers FROM intake_submissions").fetchone()["answers"]
    assert stored.startswith("enc:v1:")
    assert "First visit" not in stored
    client.cookies.clear()
    from app.security import totp
    login(client, "ada@example.test", "A-long-password-1", secret)
    edited = client.put("/api/intake/template", json={
        "business_type": "clinic",
        "title": "Patient details",
        "waiver_text": "I agree the notes I typed are for the practitioner to read.",
        "required_before_booking": True,
        "fields": [
            {"key": "visit_reason", "label": "Reason for the visit", "field_type": "textarea", "required": True},
            {"key": "emergency_contact", "label": "Emergency contact", "field_type": "text", "required": True},
            {"key": "preferred_day", "label": "Preferred day", "field_type": "select", "required": True, "options": ["Monday", "Wednesday"]},
        ],
    })
    assert edited.status_code == 200, edited.text
    seen = client.get("/api/intake/submissions").json()["submissions"]
    assert seen[0]["answers"]["visit_reason"] == "First visit"


def test_payment_links_stay_off_and_never_store_card_numbers(make_client):
    client = make_client()
    world = build_world(client)
    assert client.get("/api/health").json()["payments_enabled"] is False
    assert client.get("/api/public-config").json()["payments_enabled"] is False
    login(client, "manager@example.test", "ManagerPortal!26", world["manager_secret"])
    draft = client.post("/api/invoices", json={"family_id": world["family"], "description": "November visits", "amount_cents": 2500}).json()["id"]
    refused = client.post(f"/api/invoices/{draft}/payment-link", json={"note": "Pay the invoice from your bank."})
    assert refused.status_code == 409
    card = client.post(f"/api/invoices/{draft}/payment-link", json={"note": "4111111111111111", "url": "https://pay.example.test/invoice"})
    assert card.status_code == 400
    with client.app.state.db.session() as conn:
        assert conn.execute("SELECT invoice_id FROM invoice_payments").fetchone() is None
    client.cookies.clear()

    paying = make_client(
        KIT_PAYMENTS_ENABLED="true",
        KIT_PAYMENT_MODE="stripe",
        KIT_STRIPE_PAYMENT_LINK="https://buy.stripe.com/test_example_link",
    )
    world = build_world(paying)
    assert "buy.stripe.com" not in paying.get("/api/public-config").text
    login(paying, "owner@example.test", "OwnerPortal!26", world["owner_secret"])
    paying.put("/api/booking-policy", json={
        "public_enabled": True,
        "cancel_window_hours": 12,
        "reminder_hours": 12,
        "cancellation_policy": "Cancel at least 12 hours ahead.",
        "noshow_policy": "A missed time may be recorded as a no-show.",
        "deposit_cents": 1500,
    })
    draft = paying.post("/api/invoices", json={"family_id": world["family"], "description": "Pack of visits", "amount_cents": 8000}).json()["id"]
    linked = paying.post(f"/api/invoices/{draft}/payment-link", json={"note": "Reference the invoice number."})
    assert linked.status_code == 200, linked.text
    assert linked.json()["payment_url"] == "https://buy.stripe.com/test_example_link"
    # Clients only see an invoice once it has been approved.
    assert paying.post(f"/api/invoices/{draft}/approve", json={}).status_code == 200
    pack = paying.post("/api/credit-packs", json={
        "family_id": world["family"],
        "name": "10 session pack",
        "kind": "pack",
        "sessions": 10,
        "low_balance_at": 2,
        "amount_cents": 12000,
    })
    assert pack.status_code == 200, pack.text
    assert pack.json()["invoice_id"]
    paying.cookies.clear()
    slot = next_slot(paying, world["class_id"])
    booked = paying.post("/api/public/bookings", json={
        "class_id": world["class_id"],
        "occurrence_date": slot["occurrence_date"],
        "name": "Casey Example",
        "email": "casey.pay@example.test",
    })
    assert booked.status_code == 200, booked.text
    assert booked.json()["deposit_cents"] == 1500
    assert booked.json()["payment_url"] == "https://buy.stripe.com/test_example_link"
    login(paying, "family@example.test", "FamilyPortal!26")
    invoices = paying.get("/api/invoices").json()["invoices"]
    assert any(row["payment_url"] == "https://buy.stripe.com/test_example_link" for row in invoices)
    bank = make_client(KIT_PAYMENTS_ENABLED="true", KIT_PAYMENT_MODE="link", KIT_PAYMENT_LINK="https://pay.example.test/desk", KIT_PAYMENT_INSTRUCTIONS="Use the invoice number as the reference.")
    world = build_world(bank)
    login(bank, "manager@example.test", "ManagerPortal!26", world["manager_secret"])
    draft = bank.post("/api/invoices", json={"family_id": world["family"], "description": "Bank transfer", "amount_cents": 2200}).json()["id"]
    linked = bank.post(f"/api/invoices/{draft}/payment-link", json={})
    assert linked.status_code == 200, linked.text
    assert linked.json()["payment_url"] == "https://pay.example.test/desk"
    assert "reference" in linked.json()["payment_note"].lower()


def test_static_portal_includes_the_new_flows():
    js = (ROOT / "static" / "app.js").read_text()
    css = (ROOT / "static" / "kit.css").read_text()
    assert "/api/public/open-times" in js
    assert "/api/credit-packs" in js
    assert "/api/intake" in js
    assert "payment_url" in js
    assert "/api/booking-policy" in js
    assert "max-width:850px" in css
    assert ".slot" in css
