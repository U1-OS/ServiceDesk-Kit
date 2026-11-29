"""Tax invoices, payments, export, reminders, Xero sync, calendar feeds, rescheduling and review requests."""
import csv
import hashlib
import hmac
import io
import json
import sqlite3
import sys
import time
import zipfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_booking import make_client, next_slot  # noqa: E402,F401
from test_portal import build_world, login  # noqa: E402

from app import messaging, tax  # noqa: E402

OWNER = ("owner@example.test", "OwnerPortal!26")
FAMILY = ("family@example.test", "FamilyPortal!26")
OTHER = ("other@example.test", "OtherPortal!26")
GOOD_ABN = "51 824 753 556"


def as_owner(client, world):
    client.cookies.clear()
    login(client, *OWNER, world["owner_secret"])


def as_family(client, who=FAMILY):
    client.cookies.clear()
    login(client, *who)


def gst_on(client, **extra):
    body = {"tax_registered": True, "tax_rate_bp": 1000, "prices_include_tax": True, "business_number": GOOD_ABN,
            "legal_name": "Example Services Pty Ltd", "payment_terms_days": 14, "bank_details": "BSB 000-000 Account 0000 0000",
            **extra}
    response = client.put("/api/tax-settings", json=body)
    assert response.status_code == 200, response.text


# ---------- arithmetic ----------

def test_gst_totals_inclusive_exclusive_and_gst_free_lines():
    lines = [{"line_cents": 11000, "taxable": 1}, {"line_cents": 5000, "taxable": 0}]
    inc = tax.totals(lines, registered=True, rate_bp=1000, inclusive=True)
    assert inc == {"subtotal_cents": 15000, "tax_cents": 1000, "total_cents": 16000, "taxable_cents": 11000}
    exc = tax.totals(lines, registered=True, rate_bp=1000, inclusive=False)
    assert exc["tax_cents"] == 1100 and exc["total_cents"] == 17100
    off = tax.totals(lines, registered=False, rate_bp=1000, inclusive=True)
    assert off["tax_cents"] == 0 and off["total_cents"] == 16000
    assert tax.line_amount(150, 3333) == 5000  # 1.5 x 33.33, rounded half up
    assert tax.abn_valid(GOOD_ABN) and not tax.abn_valid("51 824 753 557") and not tax.abn_valid("123")
    assert tax.preset_for("au")["number_label"] == "ABN" and tax.preset_for("GB")["title"] == "doctitle.vat"


# ---------- invoices ----------

def test_tax_invoice_numbers_lines_and_printable_view(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    bad = client.put("/api/tax-settings", json={"tax_registered": True, "business_number": "12 345 678 901"})
    assert bad.status_code == 400
    gst_on(client)
    created = client.post("/api/invoices", json={"family_id": world["family"], "lines": [
        {"description": "Private session", "quantity": 2, "unit_cents": 5500, "taxable": True},
        {"description": "Workbook (GST-free)", "quantity": 1, "unit_cents": 2000, "taxable": False},
    ], "notes": "Thanks for coming in."})
    assert created.status_code == 200, created.text
    first = created.json()
    assert first["total_cents"] == 13000 and first["tax_cents"] == 1000 and first["subtotal_cents"] == 12000
    second = client.post("/api/invoices", json={"family_id": world["family"], "description": "Legacy shape", "amount_cents": 2200}).json()
    detail = client.get(f"/api/invoices/{first['id']}").json()
    assert detail["number"] == "" and detail["payment_status"] == "draft"
    # The client cannot see a draft.
    as_family(client)
    assert all(row["id"] != first["id"] for row in client.get("/api/invoices").json()["invoices"])
    assert client.get(f"/api/invoices/{first['id']}").status_code == 404
    as_owner(client, world)
    # Numbers are given at approval, in approval order, with no gaps.
    assert client.post(f"/api/invoices/{second['id']}/approve", json={}).json()["number"] == "INV-00001"
    approved = client.post(f"/api/invoices/{first['id']}/approve", json={}).json()
    assert approved["number"] == "INV-00002"
    page = client.get(f"/invoices/{first['id']}/print")
    assert page.status_code == 200
    html = page.text
    for needle in ("Tax invoice", "INV-00002", "ABN 51 824 753 556", "Total price includes GST", "Private session *",
                   "Example Services Pty Ltd", "$130.00", "$10.00", "Farah"):
        assert needle in html, needle
    as_family(client)
    assert client.get(f"/invoices/{first['id']}/print").status_code == 200
    as_family(client, OTHER)
    assert client.get(f"/invoices/{first['id']}/print").status_code == 404
    # Not registered: plain "Invoice" and an AU note saying no GST is charged.
    as_owner(client, world)
    client.put("/api/tax-settings", json={"tax_registered": False})
    third = client.post("/api/invoices", json={"family_id": world["family"], "description": "Plain", "amount_cents": 1000}).json()
    client.post(f"/api/invoices/{third['id']}/approve", json={})
    plain = client.get(f"/invoices/{third['id']}/print").text
    assert "<h1>Invoice</h1>" in plain and "not registered for GST" in plain and "Tax invoice" not in plain


def test_payments_partial_paid_overdue_refund_receipts_and_void(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    gst_on(client)
    invoice = client.post("/api/invoices", json={"family_id": world["family"], "description": "Term fee", "amount_cents": 20000}).json()
    assert client.post(f"/api/invoices/{invoice['id']}/payments", json={"amount_cents": 100, "method": "cash"}).status_code == 409
    client.post(f"/api/invoices/{invoice['id']}/approve", json={})
    part = client.post(f"/api/invoices/{invoice['id']}/payments", json={"amount_cents": 5000, "method": "cash"}).json()
    assert part["payment_status"] == "partial" and part["balance_cents"] == 15000 and part["receipt_number"] == "RCT-00001"
    assert client.post(f"/api/invoices/{invoice['id']}/payments", json={"amount_cents": 15001, "method": "bank"}).status_code == 409
    card = client.post(f"/api/invoices/{invoice['id']}/payments", json={"amount_cents": 1000, "method": "bank", "reference": "4111 1111 1111 1111"})
    assert card.status_code == 400
    full = client.post(f"/api/invoices/{invoice['id']}/payments", json={"amount_cents": 15000, "method": "bank", "reference": "Transfer 881"}).json()
    assert full["payment_status"] == "paid" and full["balance_cents"] == 0
    receipt = client.get(f"/receipts/{full['id']}/print")
    assert receipt.status_code == 200 and "RCT-00002" in receipt.text and "Bank transfer" in receipt.text
    assert client.post(f"/api/invoices/{invoice['id']}/void", json={}).status_code == 409
    refund = client.post(f"/api/invoices/{invoice['id']}/payments", json={"amount_cents": 2000, "method": "bank", "kind": "refund"}).json()
    assert refund["payment_status"] == "partial" and refund["balance_cents"] == 2000
    assert client.post(f"/api/payments/{refund['id']}/void", json={}).status_code == 200
    assert client.get(f"/api/invoices/{invoice['id']}").json()["payment_status"] == "paid"
    # Overdue once the due date passes with money still owed.
    later = client.post("/api/invoices", json={"family_id": world["family"], "description": "Late one", "amount_cents": 3000}).json()
    client.post(f"/api/invoices/{later['id']}/approve", json={})
    with client.app.state.db.session() as conn:
        conn.execute("UPDATE invoices SET due_date='2020-01-01' WHERE id=?", (later["id"],))
    listed = {row["id"]: row for row in client.get("/api/invoices").json()["invoices"]}
    assert listed[later["id"]]["payment_status"] == "overdue"
    summary = client.get("/api/invoices").json()["summary"]
    assert summary["overdue_cents"] == 3000 and summary["outstanding_cents"] == 3000
    clients = {row["id"]: row for row in client.get("/api/clients").json()["clients"]}
    assert clients[world["family"]]["overdue_cents"] == 3000
    home = client.get("/api/dashboard").json()["metrics"]
    assert any(m.get("kind") == "money" and m["value"] == 3000 and m.get("alert") for m in home)
    # Void an unpaid invoice: it keeps its number and leaves the totals.
    assert client.post(f"/api/invoices/{later['id']}/void", json={}).status_code == 200
    assert client.get("/api/invoices").json()["summary"]["overdue_cents"] == 0
    as_family(client)
    mine = client.get("/api/invoices").json()["invoices"]
    assert {row["payment_status"] for row in mine} == {"paid", "void"}
    assert "client_first_name" not in mine[0]


def test_no_show_fee_and_deposit_count_towards_it(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    gst_on(client, noshow_fee_cents=3000, late_cancel_fee_cents=1500)
    as_family(client)
    slot = next_slot(client, world["class_id"])
    booked = client.post("/api/bookings", json={"participant_id": world["participant"], "class_id": world["class_id"],
                                                "occurrence_date": slot["occurrence_date"]})
    assert booked.status_code == 200, booked.text
    booking_id = booked.json()["id"]
    as_owner(client, world)
    assert client.post(f"/api/bookings/{booking_id}/fee", json={"fee": "no_show"}).status_code == 409
    deposit = client.post(f"/api/bookings/{booking_id}/deposit", json={"amount_cents": 1000, "method": "cash"})
    assert deposit.status_code == 200 and deposit.json()["receipt_number"].startswith("RCT-")
    assert client.post(f"/api/bookings/{booking_id}/no-show", json={}).status_code == 200
    fee = client.post(f"/api/bookings/{booking_id}/fee", json={"fee": "no_show"})
    assert fee.status_code == 200, fee.text
    assert fee.json()["total_cents"] == 3000
    assert client.post(f"/api/bookings/{booking_id}/fee", json={"fee": "no_show"}).status_code == 409
    client.post(f"/api/invoices/{fee.json()['id']}/approve", json={})
    detail = client.get(f"/api/invoices/{fee.json()['id']}").json()
    assert detail["kind"] == "fee" and detail["paid_cents"] == 1000 and detail["balance_cents"] == 2000
    assert detail["payment_status"] == "partial" and "No-show fee" in detail["lines"][0]["description"]


# ---------- export ----------

def test_owner_export_csv_zip_and_sqlite_copy(make_client):
    client = make_client(_sqlite=True)  # checks the SQLite file copy
    world = build_world(client)
    login(client, "manager@example.test", "ManagerPortal!26", world["manager_secret"])
    assert client.get("/api/export/csv").status_code == 403
    as_owner(client, world)
    client.post("/api/invoices", json={"family_id": world["family"], "description": "Exported", "amount_cents": 1234})
    response = client.get("/api/export/csv")
    assert response.status_code == 200 and response.headers["content-type"] == "application/zip"
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    names = set(archive.namelist())
    assert {"users.csv", "invoices.csv", "invoice_lines.csv", "payments.csv", "bookings.csv", "README.txt", "manifest.json"} <= names
    assert "sessions.csv" not in names
    users = list(csv.reader(io.StringIO(archive.read("users.csv").decode("utf-8-sig"))))
    assert "password_hash" not in users[0] and "mfa_secret" not in users[0] and "email" in users[0]
    invoices = archive.read("invoices.csv").decode("utf-8-sig")
    assert "Exported" in invoices
    participants = archive.read("participants.csv").decode("utf-8-sig")
    assert "Inhaler at the desk" in participants
    copy = client.get("/api/export/database")
    assert copy.status_code == 200 and copy.content[:15] == b"SQLite format 3"
    path = Path(client.app.state.settings.sqlite_path).with_name("check.db")
    path.write_bytes(copy.content)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM invoices").fetchone()[0] == 1


# ---------- reminders ----------

def test_sms_adapters_twilio_whatsapp_and_signed_webhook():
    seen = []
    twilio = messaging.TwilioTransport("AC123", "secret-token", "+61400000999", whatsapp=True, country="AU",
                                       opener=lambda request: seen.append(request) or b"{}")
    twilio("0400 000 111", "See you Tuesday")
    request = seen[0]
    assert request.full_url.endswith("/Accounts/AC123/Messages.json")
    form = parse_qs(request.data.decode())
    assert form["To"] == ["whatsapp:+61400000111"] and form["From"] == ["whatsapp:+61400000999"]
    assert request.get_header("Authorization").startswith("Basic ")
    hooks = []
    hook = messaging.WebhookTransport("https://hooks.example.test/sms", "s3cret", opener=lambda request: hooks.append(request) or b"")
    hook("+61 400 000 222", "Reminder")
    body = hooks[0].data
    expected = hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
    assert hooks[0].get_header("X-kit-signature") == f"sha256={expected}"
    assert json.loads(body)["to"] == "+61400000222"


def test_reminders_send_on_their_own_and_status_is_visible(make_client):
    client = make_client(KIT_SMTP_HOST="smtp.example.test", KIT_SMTP_FROM="desk@example.test", KIT_OUTBOUND_INTERVAL_SECONDS="1",
                         KIT_SMS_PROVIDER="webhook", KIT_SMS_WEBHOOK_URL="https://hooks.example.test/sms")
    world = build_world(client)
    sent = []
    client.app.state.mailer.transport = lambda payload: sent.append(payload)
    texts = []
    client.app.state.sms_transport = lambda phone, body: texts.append((phone, body))
    as_owner(client, world)
    status = client.get("/api/messaging").json()
    assert status["email"]["configured"] is True and status["auto_send_seconds"] == 1
    with client.app.state.db.session() as conn:
        conn.execute(
            """INSERT INTO outbound_messages(channel,kind,to_address,subject,body,status,scheduled_for,created_at)
               VALUES('email','booking_reminder','casey@example.test','Reminder','See you soon','queued','2020-01-01T00:00:00+00:00','2020-01-01T00:00:00+00:00')"""
        )
        conn.execute(
            """INSERT INTO outbound_messages(channel,kind,to_address,subject,body,status,scheduled_for,created_at)
               VALUES('sms','booking_reminder','+61400000222','','See you soon','queued','2020-01-01T00:00:00+00:00','2020-01-01T00:00:00+00:00')"""
        )
    deadline = time.time() + 5
    while time.time() < deadline and not (sent and texts):
        time.sleep(0.2)
    assert sent and sent[0]["to"] == "casey@example.test"
    assert texts and texts[0][0] == "+61400000222"
    test = client.post("/api/messaging/test", json={"channel": "email"})
    assert test.status_code == 200 and sent[-1]["to"] == "owner@example.test"
    assert client.get("/api/messaging").json()["sent"] >= 3


def test_unconfigured_messaging_is_a_safe_no_op(make_client):
    client = make_client(KIT_OUTBOUND_INTERVAL_SECONDS="0")
    world = build_world(client)
    as_owner(client, world)
    status = client.get("/api/messaging").json()
    assert status["email"]["configured"] is False and status["sms"]["configured"] is False
    result = client.post("/api/messaging/test", json={"channel": "email"}).json()
    assert result["sent"] == 0 and result["held"] == 1


def test_overdue_invoice_is_chased_once_a_week(make_client):
    client = make_client(KIT_SMTP_HOST="smtp.example.test", KIT_SMTP_FROM="desk@example.test", KIT_OUTBOUND_INTERVAL_SECONDS="0")
    world = build_world(client)
    sent = []
    client.app.state.mailer.transport = lambda payload: sent.append(payload)
    as_owner(client, world)
    gst_on(client, overdue_reminders=True)
    invoice = client.post("/api/invoices", json={"family_id": world["family"], "description": "Chase me", "amount_cents": 5000}).json()
    client.post(f"/api/invoices/{invoice['id']}/approve", json={})
    issued = client.post(f"/api/invoices/{invoice['id']}/send", json={})
    assert issued.status_code == 200 and issued.json()["emailed_to"] == "family@example.test"
    assert "INV-00001" in sent[-1]["subject"]
    with client.app.state.db.session() as conn:
        conn.execute("UPDATE invoices SET due_date='2020-01-01' WHERE id=?", (invoice["id"],))
    before = len(sent)
    # The background loop calls this tick; call it directly instead of waiting.
    result = client.app.state.background_tick()
    assert result["chased"] == 1 and len(sent) == before + 1 and "overdue" in sent[-1]["subject"].lower()
    assert client.app.state.background_tick()["chased"] == 0


# ---------- Xero ----------

class FakeXero:
    def __init__(self):
        self.calls = []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, headers, body))
        if url.endswith("/connect/token"):
            form = parse_qs(body.decode())
            return 200, {"access_token": f"access-{form['grant_type'][0]}", "refresh_token": "refresh-1", "expires_in": 1800}
        if url.endswith("/connections"):
            return 200, [{"tenantId": "tenant-1", "tenantName": "Example Org", "tenantType": "ORGANISATION"}]
        if "/Contacts" in url and method == "GET":
            return 200, {"Contacts": []}
        if "/Contacts" in url:
            return 200, {"Contacts": [{"ContactID": "contact-1"}]}
        if "/Invoices" in url:
            return 200, {"Invoices": [{"InvoiceID": "xero-inv-1"}]}
        return 404, {}


def test_xero_oauth_connect_push_and_refresh_with_mocked_api(make_client):
    client = make_client(KIT_XERO_ENABLED="true", KIT_XERO_CLIENT_ID="client-id", KIT_XERO_CLIENT_SECRET="client-secret",
                         KIT_PUBLIC_URL="https://portal.example.test", KIT_XERO_TAX_TYPE_TAXABLE="OUTPUT")
    world = build_world(client)
    fake = FakeXero()
    client.app.state.xero.http = fake
    as_owner(client, world)
    assert client.get("/api/xero/status").json()["connected"] is False
    url = client.post("/api/xero/connect", json={}).json()["url"]
    query = parse_qs(urlparse(url).query)
    assert query["redirect_uri"] == ["https://portal.example.test/xero/callback"]
    assert "accounting.invoices" in query["scope"][0] and "offline_access" in query["scope"][0]
    assert client.get("/xero/callback?code=abc&state=wrong", follow_redirects=False).headers["location"] == "/?xero=failed"
    url = client.post("/api/xero/connect", json={}).json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    done = client.get(f"/xero/callback?code=abc&state={state}", follow_redirects=False)
    assert done.headers["location"] == "/?xero=connected"
    status = client.get("/api/xero/status").json()
    assert status["connected"] is True and status["tenant_name"] == "Example Org"
    with client.app.state.db.session() as conn:
        stored = conn.execute("SELECT value FROM portal_settings WHERE key='xero_tokens'").fetchone()["value"]
    assert stored.startswith("enc:v1:") and "refresh-1" not in stored
    gst_on(client)
    invoice = client.post("/api/invoices", json={"family_id": world["family"], "lines": [
        {"description": "Session", "quantity": 1, "unit_cents": 11000, "taxable": True}]}).json()
    client.post(f"/api/invoices/{invoice['id']}/approve", json={})
    sent = client.post(f"/api/invoices/{invoice['id']}/send", json={})
    assert sent.status_code == 200, sent.text
    assert sent.json()["provider_id"] == "xero-inv-1"
    pushed = json.loads([c for c in fake.calls if c[1].endswith("/Invoices")][0][3])["Invoices"][0]
    assert pushed["InvoiceNumber"] == "INV-00001" and pushed["LineAmountTypes"] == "Inclusive" and pushed["Status"] == "DRAFT"
    assert pushed["LineItems"][0]["TaxType"] == "OUTPUT" and pushed["LineItems"][0]["UnitAmount"] == 110.0
    assert [c for c in fake.calls if c[1].endswith("/Invoices")][0][2]["xero-tenant-id"] == "tenant-1"
    # An expired access token is refreshed without the owner signing in again.
    tokens = client.app.state.xero._load()
    tokens["expires_at"] = 0
    client.app.state.xero._save(tokens)
    second = client.post("/api/invoices", json={"family_id": world["family"], "description": "Second", "amount_cents": 2200}).json()
    client.post(f"/api/invoices/{second['id']}/approve", json={})
    assert client.post(f"/api/invoices/{second['id']}/send", json={}).status_code == 200
    assert any(c[1].endswith("/connect/token") and b"refresh_token" in c[3] for c in fake.calls)
    assert client.post("/api/xero/disconnect", json={}).json()["connected"] is False


# ---------- calendar, rescheduling, reviews ----------

def test_calendar_feed_reschedule_and_review_request(make_client):
    client = make_client(KIT_OUTBOUND_INTERVAL_SECONDS="0")
    world = build_world(client)
    as_owner(client, world)
    gst_on(client, review_link="https://g.page/r/example-review", review_delay_hours=0)
    as_family(client)
    slots = [row for row in client.get("/api/open-times").json()["times"] if row["class_id"] == world["class_id"]]
    booked = client.post("/api/bookings", json={"participant_id": world["participant"], "class_id": world["class_id"],
                                                "occurrence_date": slots[0]["occurrence_date"]}).json()
    moved = client.post(f"/api/bookings/{booked['id']}/reschedule", json={"class_id": world["class_id"],
                                                                         "occurrence_date": slots[1]["occurrence_date"]})
    assert moved.status_code == 200, moved.text
    assert moved.json()["occurrence_date"] == slots[1]["occurrence_date"] and moved.json()["rescheduled_from"] == booked["id"]
    statuses = {row["id"]: row["status"] for row in client.get("/api/bookings").json()["bookings"]}
    assert statuses[booked["id"]] == "cancelled" and statuses[moved.json()["id"]] == "booked"
    ics = client.get(f"/api/bookings/{moved.json()['id']}/ics")
    assert ics.status_code == 200 and "BEGIN:VEVENT" in ics.text and "Weekday foundations" in ics.text
    feed = client.post("/api/calendar-feed", json={}).json()["url"]
    client.cookies.clear()
    path = urlparse(feed).path
    body = client.get(path)
    assert body.status_code == 200 and body.text.count("BEGIN:VEVENT") == 2 and "STATUS:CANCELLED" in body.text
    assert client.get("/calendar/not-a-real-token.ics").status_code == 404
    # Public guests move their own booking with the code from the confirmation.
    guest = client.post("/api/public/bookings", json={"class_id": world["class_id"], "occurrence_date": slots[0]["occurrence_date"],
                                                      "name": "Casey Example", "email": "casey@example.test", "phone": "+61 400 000 222"}).json()
    public = client.post("/api/public/bookings/reschedule", json={"cancel_token": guest["cancel_token"], "class_id": world["class_id"],
                                                                 "occurrence_date": slots[2]["occurrence_date"]})
    assert public.status_code == 200, public.text
    assert public.json()["cancel_token"] and public.json()["cancel_token"] != guest["cancel_token"]
    assert client.post("/api/public/bookings/reschedule", json={"cancel_token": guest["cancel_token"], "class_id": world["class_id"],
                                                               "occurrence_date": slots[3]["occurrence_date"]}).status_code == 409
    # Attended visit: one review request by email and one by text.
    as_owner(client, world)
    attended = client.post(f"/api/bookings/{public.json()['id']}/attend", json={})
    assert attended.json()["review_requested"] is True
    again = client.post(f"/api/bookings/{public.json()['id']}/attend", json={})
    assert again.json()["review_requested"] is False
    queued = [row for row in client.get("/api/outbound").json()["messages"] if row["kind"] == "review_request"]
    assert {row["channel"] for row in queued} == {"email", "sms"}


def test_old_database_upgrades_in_place(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE invoices (id INTEGER PRIMARY KEY AUTOINCREMENT, family_id INTEGER NOT NULL, description TEXT NOT NULL,
                      amount_cents INTEGER NOT NULL, status TEXT NOT NULL, created_by INTEGER NOT NULL, approved_by INTEGER,
                      approved_at TEXT, sent_at TEXT, provider TEXT, provider_id TEXT, created_at TEXT NOT NULL)""")
        db.execute("INSERT INTO invoices(family_id,description,amount_cents,status,created_by,created_at) VALUES(1,'Old',1000,'draft',1,'x')")
    from app.config import Settings  # noqa: F401
    from app.db import Database

    class S:
        database_url = ""
        sqlite_path = path

    Database(S()).init()
    with sqlite3.connect(path) as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(invoices)")}
        assert {"number", "due_date", "tax_cents", "voided_at"} <= columns
        assert db.execute("SELECT description, number FROM invoices").fetchone() == ("Old", "")


# ---------- dashboard trend and the redesigned shell ----------

def test_owner_dashboard_has_weekly_received_trend(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    invoice = client.post("/api/invoices", json={"family_id": world["family"], "description": "Term fee", "amount_cents": 20000}).json()
    client.post(f"/api/invoices/{invoice['id']}/approve", json={})
    client.post(f"/api/invoices/{invoice['id']}/payments", json={"amount_cents": 7000, "method": "cash"})
    refund = client.post(f"/api/invoices/{invoice['id']}/payments", json={"amount_cents": 1000, "method": "cash", "kind": "refund"})
    assert refund.status_code == 200, refund.text
    data = client.get("/api/dashboard").json()
    weeks = data["revenue_weeks"]
    assert len(weeks) == 12 and weeks[-1]["cents"] == 6000 and sum(week["cents"] for week in weeks) == 6000
    assert [week["start"] for week in weeks] == sorted(week["start"] for week in weeks)
    received = next(item for item in data["metrics"] if "trend" in item)
    assert received["trend"][-1] == 6000 and len(received["trend"]) == 8
    as_family(client)
    assert "revenue_weeks" not in client.get("/api/dashboard").json()


def test_redesign_assets_are_local_and_print_stays_white():
    index = (ROOT / "static" / "index.html").read_text()
    theme = (ROOT / "static" / "theme.css").read_text()
    ui = (ROOT / "static" / "ui.js").read_text()
    assert "//fonts." not in index + theme and "https://" not in index + theme
    for name in ("inter-var.woff2", "space-grotesk-var.woff2", "OFL-Inter.txt", "OFL-SpaceGrotesk.txt"):
        assert (ROOT / "static" / "fonts" / name).is_file()
    assert "font-display: swap" in theme and "prefers-reduced-motion" in theme and 'data-theme="light"' in theme
    assert "createPalette" in ui and "sparkline" in ui
    from app import documents
    assert "@media print { body { background: #fff; }" in documents.STYLE


def test_v3_landing_booking_steps_and_bento_are_wired():
    app_js = (ROOT / "static" / "app.js").read_text()
    kit = (ROOT / "static" / "kit.css").read_text()
    ui = (ROOT / "static" / "ui.js").read_text()
    index = (ROOT / "static" / "index.html").read_text()
    # Landing: demo picker in a dialog, show-password toggle, decorative preview hidden from screen readers.
    for needle in ('id="demo-dialog"', "data-demo-role", "toggle-password", 'class="preview-wrap" aria-hidden="true"'):
        assert needle in app_js
    # Booking: three steps, a day strip, time chips and a status line for the result.
    for needle in ("stepper", "day-strip", "time-chip", "booker-summary", "booking-result", "requestSubmit"):
        assert needle in app_js
    # Dashboard: bento grid, timeline and collapsible sidebar; top bar has a bell and account menu.
    for needle in ("bento", "timeline", "data-collapse", "nav-collapsed"):
        assert needle in app_js
    assert 'id="notify"' in index and 'id="account-menu"' in index
    assert "confetti" in ui and "avatarStack" in ui
    # Motion is decorative only and the celebration is skipped for reduced motion.
    assert "prefers-reduced-motion: reduce" in kit and ".confetti { display: none; }" in kit
    assert "https://" not in kit
