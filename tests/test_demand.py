"""Customer-demand features: bill visits, repeat billing, standing bookings, close-a-day, signed waivers,
quotes with optional extras, gift vouchers and promo codes, own-Stripe card payments and business reports."""
import csv
import hashlib
import hmac
import io
import json
import sys
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_booking import make_client, next_slot  # noqa: E402,F401
from test_portal import build_world, login  # noqa: E402

from app.demand import billing, reports, signatures, stripe_checkout  # noqa: E402

OWNER = ("owner@example.test", "OwnerPortal!26")
FAMILY = ("family@example.test", "FamilyPortal!26")
OTHER = ("other@example.test", "OtherPortal!26")
WEBHOOK_SECRET = "whsec_test_demand"


def as_owner(client, world):
    client.cookies.clear()
    login(client, *OWNER, world["owner_secret"])


def as_family(client, who=FAMILY):
    client.cookies.clear()
    login(client, *who)


def book(client, world, slot_date):
    response = client.post("/api/bookings", json={"participant_id": world["participant"], "class_id": world["class_id"],
                                                  "occurrence_date": slot_date})
    assert response.status_code == 200, response.text
    return response.json()["id"]


def upcoming_dates(client, world, count):
    first = date.fromisoformat(next_slot(client, world["class_id"])["occurrence_date"])
    return [(first + timedelta(days=7 * n)).isoformat() for n in range(count)]


# ---------- pure helpers ----------

def test_month_maths_signature_hash_and_csv_guard():
    assert billing.add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert billing.add_months(date(2026, 11, 30), 3) == date(2027, 2, 28)
    assert signatures.digest("abc") == hashlib.sha256(b"abc").hexdigest()
    assert reports._cell("=SUM(A1)") == "'=SUM(A1)" and reports._cell("+1") == "'+1" and reports._cell("Plain") == "Plain"
    body = b'{"type":"x"}'
    stamp = int(time.time())
    good = hmac.new(b"s", f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    assert stripe_checkout.verify(body, f"t={stamp},v1={good}", "s")["type"] == "x"
    for header in (f"t={stamp},v1=bad", f"t={stamp - 900},v1={good}", ""):
        try:
            stripe_checkout.verify(body, header, "s")
        except Exception as exc:  # noqa: BLE001
            assert getattr(exc, "status_code", 400) == 400
        else:
            raise AssertionError(header)


# ---------- bill visits ----------

def test_invoice_this_visit_and_batch_billing_never_double_bill(make_client):
    client = make_client()
    world = build_world(client)
    as_family(client)
    dates = upcoming_dates(client, world, 3)
    first, second, third = (book(client, world, day) for day in dates)
    as_owner(client, world)
    for booking_id in (first, second):
        assert client.post(f"/api/bookings/{booking_id}/attend", json={}).status_code == 200
    one = client.post(f"/api/bookings/{first}/invoice", json={})
    assert one.status_code == 200, one.text
    assert one.json()["total_cents"] == 2500
    assert client.post(f"/api/bookings/{first}/invoice", json={}).status_code == 409
    waiting = client.get("/api/billing/unbilled", params={"through": dates[-1]}).json()
    assert [len(group["visits"]) for group in waiting["clients"]] == [1]
    scheduled = client.get("/api/billing/unbilled", params={"through": dates[-1], "include": "scheduled"}).json()
    assert sum(len(group["visits"]) for group in scheduled["clients"]) == 2
    made = client.post("/api/billing/run", json={"through": dates[-1], "include": "scheduled", "approve": True})
    assert made.status_code == 200, made.text
    invoices = made.json()["invoices"]
    assert len(invoices) == 1 and invoices[0]["status"] == "issued"
    detail = client.get(f"/api/invoices/{invoices[0]['id']}").json()
    assert detail["amount_cents"] == 5000 and detail["number"] and len(detail["lines"]) == 2
    again = client.post("/api/billing/run", json={"through": dates[-1], "include": "scheduled"})
    assert again.json()["invoices"] == []
    assert client.get("/api/billing/unbilled", params={"through": dates[-1], "include": "scheduled"}).json()["clients"] == []
    assert third
    as_family(client)
    assert client.post(f"/api/bookings/{first}/invoice", json={}).status_code == 403


# ---------- repeat billing ----------

def test_billing_plans_bill_once_per_cycle_with_session_packs(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    today = date.today()
    plan = client.post("/api/plans", json={"family_id": world["family"], "name": "Monthly lessons", "amount_cents": 18000,
                                           "cadence": "month", "every_n": 1, "first_bill_on": today.isoformat(),
                                           "sessions_per_cycle": 4, "auto_send": True})
    assert plan.status_code == 200, plan.text
    run = client.post("/api/plans/run", json={})
    assert run.status_code == 200, run.text
    billed = run.json()["billed"]
    assert len(billed) == 1
    assert client.post("/api/plans/run", json={}).json()["billed"] == []
    plans = client.get("/api/plans").json()["plans"]
    assert plans[0]["next_bill_on"] == billing.add_months(today, 1).isoformat()
    invoice = client.get(f"/api/invoices/{billed[0]['invoice_id']}").json()
    assert invoice["amount_cents"] == 18000 and invoice["status"] != "draft"
    with client.app.state.db.session() as conn:
        packs = conn.execute("SELECT * FROM credit_packs WHERE family_id=?", (world["family"],)).fetchall()
    assert packs and packs[0]["sessions_total"] == 4
    assert client.post(f"/api/plans/{plan.json()['id']}/status", json={"status": "paused"}).status_code == 200
    as_family(client)
    mine = client.get("/api/plans").json()["plans"]
    assert len(mine) == 1 and mine[0]["status"] == "paused"
    assert client.post("/api/plans", json={"family_id": world["family"], "name": "Nope", "amount_cents": 100, "cadence": "week",
                                           "first_bill_on": today.isoformat()}).status_code == 403


# ---------- standing bookings and close a day ----------

def test_standing_booking_tops_up_and_ends_this_and_following(make_client):
    client = make_client()
    world = build_world(client)
    as_family(client)
    made = client.post("/api/series", json={"participant_id": world["participant"], "class_id": world["class_id"], "every_weeks": 1})
    assert made.status_code == 200, made.text
    booked = [row for row in made.json()["booked"] if row["booking_id"]]
    assert 7 <= len(booked) <= 9
    assert client.post("/api/series", json={"participant_id": world["participant"], "class_id": world["class_id"]}).status_code == 409
    listed = client.get("/api/series").json()["series"]
    assert len(listed) == 1 and listed[0]["status"] == "active"
    cut = booked[3]["occurrence_date"]
    ended = client.post(f"/api/series/{made.json()['id']}/end", json={"from_date": cut})
    assert ended.status_code == 200, ended.text
    assert ended.json()["released"] == len(booked) - 3
    rows = client.get("/api/bookings").json()["bookings"]
    assert len([row for row in rows if row["status"] == "booked"]) == 3
    as_family(client, OTHER)
    assert client.post(f"/api/series/{made.json()['id']}/end", json={}).status_code == 404


def test_close_day_moves_or_cancels_everyone_and_emails_them(make_client):
    client = make_client()
    world = build_world(client)
    as_family(client)
    day = upcoming_dates(client, world, 1)[0]
    booking_id = book(client, world, day)
    as_owner(client, world)
    moved = client.post("/api/close-day", json={"date": day, "action": "move", "note": "Storm forecast"})
    assert moved.status_code == 200, moved.text
    assert len(moved.json()["moved"]) == 1
    rows = {row["id"]: row for row in client.get("/api/bookings").json()["bookings"]}
    assert rows[booking_id]["status"] == "cancelled"
    later = (date.fromisoformat(day) + timedelta(days=7)).isoformat()
    assert any(row["occurrence_date"] == later and row["status"] == "booked" for row in rows.values())
    with client.app.state.db.session() as conn:
        mail = conn.execute("SELECT * FROM outbound_messages WHERE kind='day_closed'").fetchall()
    assert mail and "Storm forecast" in mail[0]["body"] and later in mail[0]["body"]
    cancelled = client.post("/api/close-day", json={"date": later, "action": "cancel"})
    assert len(cancelled.json()["cancelled"]) == 1
    as_family(client)
    assert client.post("/api/close-day", json={"date": later, "action": "cancel"}).status_code == 403


# ---------- signatures ----------

def test_waiver_signature_records_hash_and_resigns_when_text_changes(make_client):
    client = make_client()
    world = build_world(client)
    from app import intake
    with client.app.state.db.session() as conn:
        kind = intake.business_type(conn)
        existing = conn.execute("SELECT id FROM intake_templates WHERE active=1 AND business_type=?", (kind,)).fetchone()
        conn.execute("UPDATE intake_templates SET waiver_text=?, required_before_booking=0 WHERE active=1", ("I understand the risks.",))
        if not existing:
            conn.execute("INSERT INTO intake_templates(business_type,title,waiver_text,required_before_booking,active,created_at) VALUES(?,?,?,0,1,?)",
                         (kind, "Client form", "I understand the risks.", "2026-11-12T00:00:00+00:00"))
    as_family(client)
    shown = client.get("/api/waiver").json()
    assert shown["waiver"]["text"] == "I understand the risks." and shown["signature"] is None
    assert client.post("/api/waiver/sign", json={"name": "Farah Example", "method": "typed", "agree": False}).status_code == 400
    bad = client.post("/api/waiver/sign", json={"name": "Farah Example", "method": "drawn", "image": "javascript:alert(1)", "agree": True})
    assert bad.status_code == 400
    signed = client.post("/api/waiver/sign", json={"name": "Farah Example", "method": "typed", "agree": True},
                         headers={"user-agent": "pytest-agent"})
    assert signed.status_code == 200, signed.text
    text = f"{shown['waiver']['title']}\n\nI understand the risks."
    assert signed.json()["document_hash"] == hashlib.sha256(text.encode()).hexdigest()
    assert client.get("/api/waiver").json()["signature"]["signer_name"] == "Farah Example"
    assert client.post("/api/waiver/sign", json={"name": "Farah Example", "method": "typed", "agree": True}).status_code == 409
    certificate = client.get(f"/signatures/{signed.json()['id']}/print")
    assert certificate.status_code == 200 and signed.json()["document_hash"] in certificate.text and "pytest-agent" in certificate.text
    with client.app.state.db.session() as conn:
        conn.execute("UPDATE intake_templates SET waiver_text=? WHERE active=1", ("New terms apply.",))
    assert client.get("/api/waiver").json()["signature"] is None
    pad = "data:image/png;base64," + "iVBORw0KGgo" * 10
    assert client.post("/api/waiver/sign", json={"name": "Farah Example", "method": "drawn", "image": pad, "agree": True}).status_code == 200
    as_family(client, OTHER)
    assert client.get(f"/signatures/{signed.json()['id']}/print").status_code == 404
    as_owner(client, world)
    assert len(client.get("/api/signatures").json()["signatures"]) == 1


# ---------- quotes ----------

def test_quote_with_optional_extras_is_signed_and_becomes_an_invoice(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    created = client.post("/api/quotes", json={"family_id": world["family"], "title": "Garden tidy-up", "valid_days": 14, "lines": [
        {"description": "Mow and edge", "quantity": 1, "unit_cents": 12000},
        {"description": "Hedge trim", "quantity": 1, "unit_cents": 8000, "optional": True},
        {"description": "Green waste removal", "quantity": 2, "unit_cents": 3000, "optional": True, "selected": True},
    ]})
    assert created.status_code == 200, created.text
    quote = created.json()
    assert quote["number"].startswith("Q-") and quote["amount_cents"] == 18000
    only_extras = client.post("/api/quotes", json={"family_id": world["family"], "title": "Extras only",
                                                   "lines": [{"description": "Hedge trim", "unit_cents": 8000, "optional": True}]})
    assert only_extras.status_code == 400
    as_family(client)
    assert client.get(f"/api/quotes/{quote['id']}").status_code == 404  # still a draft
    as_owner(client, world)
    sent = client.post(f"/api/quotes/{quote['id']}/send", json={})
    assert sent.status_code == 200 and sent.json()["emailed_to"] == "family@example.test"
    assert client.post(f"/api/quotes/{quote['id']}/convert", json={}).status_code == 409
    as_family(client, OTHER)
    assert client.get(f"/api/quotes/{quote['id']}").status_code == 404
    as_family(client)
    seen = client.get(f"/api/quotes/{quote['id']}").json()
    hedge = next(line for line in seen["lines"] if line["description"] == "Hedge trim")
    accepted = client.post(f"/api/quotes/{quote['id']}/accept", json={"name": "Farah Example", "method": "typed", "agree": True,
                                                                       "selected_line_ids": [hedge["id"]]})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["amount_cents"] == 20000  # mow + hedge, waste removal unticked
    assert client.post(f"/api/quotes/{quote['id']}/decline", json={}).status_code == 409
    as_owner(client, world)
    converted = client.post(f"/api/quotes/{quote['id']}/convert", json={})
    assert converted.status_code == 200, converted.text
    invoice = client.get(f"/api/invoices/{converted.json()['invoice_id']}").json()
    assert invoice["amount_cents"] == 20000 and invoice["status"] == "draft"
    assert [line["description"] for line in invoice["lines"]] == ["Mow and edge", "Hedge trim"]
    assert client.post(f"/api/quotes/{quote['id']}/convert", json={}).status_code == 409
    printed = client.get(f"/quotes/{quote['id']}/print")
    assert printed.status_code == 200 and quote["number"] in printed.text and "Farah Example" in printed.text

    invoice_id = invoice["id"]
    assert client.post(f"/api/invoices/{invoice_id}/approve", json={}).status_code == 200
    payment = client.post(f"/api/invoices/{invoice_id}/payments", json={"amount_cents": 20000, "method": "bank"})
    assert payment.status_code == 200, payment.text
    day = date.today().isoformat()
    statement = f"Date,Amount,Description,Reference\n{day},200.00,Fixture A,A\n{day},200.00,Fixture B,B\n"
    imported = client.post("/api/bank/import", content=statement, headers={"Content-Type": "text/csv"})
    assert imported.json()["added"] == 2
    first, second = client.get("/api/bank/lines").json()["lines"]
    match = {"kind": "payment", "id": payment.json()["id"]}
    assert client.post(f"/api/bank/lines/{first['id']}/match", json=match).status_code == 200
    assert client.post(f"/api/bank/lines/{second['id']}/match", json=match).status_code == 409
    assert client.post(f"/api/bank/lines/{first['id']}/undo", json={}).status_code == 200
    assert client.post(f"/api/bank/lines/{second['id']}/match", json=match).status_code == 200
    settled = client.get(f"/api/invoices/{invoice_id}").json()
    assert settled["paid_cents"] == 20000 and settled["balance_cents"] == 0
    assert len(settled["payments"]) == 1


# ---------- vouchers ----------

def test_gift_voucher_pays_invoices_and_promo_codes_discount_drafts_and_bookings(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    gift = client.post("/api/vouchers", json={"kind": "gift", "value_cents": 5000, "recipient_name": "Farah",
                                              "recipient_email": "family@example.test", "message": "Happy birthday"})
    assert gift.status_code == 200, gift.text
    code = gift.json()["code"]
    with client.app.state.db.session() as conn:
        mail = conn.execute("SELECT * FROM outbound_messages WHERE kind='gift_voucher'").fetchone()
    assert mail and code in mail["body"]
    invoice = client.post("/api/invoices", json={"family_id": world["family"], "lines": [
        {"description": "Session", "quantity": 1, "unit_cents": 8000, "taxable": True}]}).json()
    promo = client.post("/api/vouchers", json={"kind": "promo", "code": "WELCOME10", "percent_off": 10, "max_uses": 1})
    assert promo.status_code == 200, promo.text
    assert client.post("/api/vouchers", json={"kind": "promo", "code": "welcome10", "percent_off": 5}).status_code == 409
    applied = client.post("/api/vouchers/apply", json={"code": "welcome10", "invoice_id": invoice["id"]})
    assert applied.status_code == 200, applied.text
    assert applied.json()["discount_cents"] == 800 and applied.json()["total_cents"] == 7200
    assert client.post("/api/vouchers/apply", json={"code": "WELCOME10", "invoice_id": invoice["id"]}).status_code == 409
    client.post(f"/api/invoices/{invoice['id']}/approve", json={})
    assert client.post("/api/vouchers/apply", json={"code": "WELCOME10", "invoice_id": invoice["id"]}).status_code == 409
    as_family(client)
    wallet = client.get("/api/wallet").json()
    assert [row["code"] for row in wallet["vouchers"]] == [code] and wallet["invoices"][0]["balance_cents"] == 7200
    checked = client.post("/api/vouchers/check", json={"code": code.lower()}).json()
    assert checked["balance_cents"] == 5000
    used = client.post("/api/vouchers/redeem", json={"code": code, "invoice_id": invoice["id"]})
    assert used.status_code == 200, used.text
    assert used.json()["applied_cents"] == 5000 and used.json()["voucher_balance_cents"] == 0
    assert client.post("/api/vouchers/redeem", json={"code": code, "invoice_id": invoice["id"]}).status_code == 409
    after = client.get(f"/api/invoices/{invoice['id']}").json()
    assert after["balance_cents"] == 2200 and after["payment_status"] == "partial"
    as_family(client, OTHER)
    assert client.post("/api/vouchers/redeem", json={"code": code, "invoice_id": invoice["id"]}).status_code in {403, 404, 409}
    # A promo attached to a booking comes off when the visit is billed.
    as_owner(client, world)
    client.post("/api/vouchers", json={"kind": "promo", "code": "FIVEOFF", "amount_off_cents": 500})
    as_family(client)
    day = upcoming_dates(client, world, 1)[0]
    booking_id = book(client, world, day)
    attached = client.post("/api/vouchers/apply", json={"code": "FIVEOFF", "booking_id": booking_id})
    assert attached.status_code == 200, attached.text
    assert client.post("/api/vouchers/apply", json={"code": "WELCOME10", "booking_id": booking_id}).status_code == 409  # used up
    as_owner(client, world)
    visit = client.post(f"/api/bookings/{booking_id}/invoice", json={})
    assert visit.status_code == 200, visit.text
    assert client.get(f"/api/invoices/{visit.json()['id']}").json()["amount_cents"] == 2000
    listing = client.get("/api/vouchers").json()
    assert listing["liability_cents"] == 0 and len(listing["vouchers"]) == 3


# ---------- own Stripe ----------

def signed(payload: dict, secret: str = WEBHOOK_SECRET) -> tuple[bytes, str]:
    body = json.dumps(payload).encode()
    stamp = int(time.time())
    digest = hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return body, f"t={stamp},v1={digest}"


def test_stripe_checkout_records_payment_once_and_sells_gift_vouchers(make_client):
    client = make_client(KIT_STRIPE_SECRET_KEY="sk_test_demand", KIT_STRIPE_WEBHOOK_SECRET=WEBHOOK_SECRET,
                         KIT_PUBLIC_URL="https://portal.example.test")
    world = build_world(client)
    calls = []

    def fake_post(config, path, data):
        calls.append((path, data))
        return {"id": f"cs_test_{len(calls)}", "url": f"https://checkout.stripe.test/{len(calls)}"}

    client.app.state.stripe_post = fake_post
    as_owner(client, world)
    assert client.get("/api/online-payments").json()["enabled"] is True
    invoice = client.post("/api/invoices", json={"family_id": world["family"], "lines": [
        {"description": "Session", "quantity": 1, "unit_cents": 6000, "taxable": True}]}).json()
    assert client.post(f"/api/invoices/{invoice['id']}/checkout", json={}).status_code == 409  # draft
    client.post(f"/api/invoices/{invoice['id']}/approve", json={})
    detail = client.get(f"/api/invoices/{invoice['id']}").json()
    assert "/pay/" in (detail.get("payment_url") or "")
    as_family(client)
    session = client.post(f"/api/invoices/{invoice['id']}/checkout", json={})
    assert session.status_code == 200, session.text
    assert calls[-1][1]["line_items"][0]["price_data"]["unit_amount"] == 6000
    token = stripe_checkout.pay_token(client.app.state.settings.session_secret, invoice["id"])
    assert client.get(f"/pay/{invoice['id']}", params={"k": "nope"}, follow_redirects=False).status_code == 404
    redirect = client.get(f"/pay/{invoice['id']}", params={"k": token}, follow_redirects=False)
    assert redirect.status_code == 303 and redirect.headers["location"].startswith("https://checkout.stripe.test/")
    event = {"type": "checkout.session.completed", "data": {"object": {"id": session.json()["id"], "payment_status": "paid",
                                                                       "amount_total": 6000, "payment_intent": "pi_test_1"}}}
    body, header = signed(event)
    assert client.post("/api/stripe/webhook", content=body, headers={"stripe-signature": "t=1,v1=bad"}).status_code == 400
    assert client.post("/api/stripe/webhook", content=body, headers={"stripe-signature": header}).status_code == 200
    again = client.post("/api/stripe/webhook", content=body, headers={"stripe-signature": header})
    assert again.json().get("duplicate") is True
    paid = client.get(f"/api/invoices/{invoice['id']}").json()
    assert paid["payment_status"] == "paid" and paid["paid_cents"] == 6000
    # Gift vouchers bought on the public page.
    client.cookies.clear()
    assert client.get("/gift").status_code == 200
    bought = client.post("/api/public/vouchers/checkout", json={"amount_cents": 5000, "buyer_name": "Gina Giver",
                                                               "buyer_email": "gina@example.test", "recipient_name": "Rae",
                                                               "recipient_email": "rae@example.test"})
    assert bought.status_code == 200, bought.text
    body, header = signed({"type": "checkout.session.completed", "data": {"object": {"id": bought.json()["id"], "payment_status": "paid",
                                                                                     "amount_total": 5000}}})
    assert client.post("/api/stripe/webhook", content=body, headers={"stripe-signature": header}).status_code == 200
    with client.app.state.db.session() as conn:
        voucher = conn.execute("SELECT * FROM vouchers WHERE kind='gift'").fetchone()
        mails = conn.execute("SELECT to_address FROM outbound_messages WHERE kind='gift_voucher'").fetchall()
    assert voucher["balance_cents"] == 5000 and voucher["recipient_email"] == "rae@example.test"
    assert {row["to_address"] for row in mails} == {"rae@example.test", "gina@example.test"}


def test_stripe_deposit_checkout_for_signed_in_and_guest_bookings_marks_paid_and_counts_on_invoice(make_client):
    client = make_client(KIT_STRIPE_SECRET_KEY="sk_test_deposit", KIT_STRIPE_WEBHOOK_SECRET=WEBHOOK_SECRET,
                         KIT_PUBLIC_URL="https://portal.example.test")
    world = build_world(client)
    calls = []

    def fake_post(config, path, data):
        calls.append((path, data))
        return {"id": f"cs_dep_{len(calls)}", "url": f"https://checkout.stripe.test/dep/{len(calls)}"}

    client.app.state.stripe_post = fake_post
    as_owner(client, world)
    pol = client.put("/api/booking-policy", json={"public_enabled": True, "cancel_window_hours": 24, "reminder_hours": 24,
                                                  "cancellation_policy": "24h notice.", "noshow_policy": "Fee applies.",
                                                  "deposit_cents": 1500})
    assert pol.status_code == 200, pol.text
    public_open = client.get("/api/public/open-times").json()
    assert public_open["policy"]["stripe_enabled"] is True and public_open["policy"]["deposit_cents"] == 1500

    # 1. Signed-in family booking with Stripe deposit
    as_family(client)
    dates = upcoming_dates(client, world, 3)
    booked = client.post("/api/bookings", json={"participant_id": world["participant"], "class_id": world["class_id"],
                                                "occurrence_date": dates[0]})
    assert booked.status_code == 200, booked.text
    b = booked.json()
    assert b["deposit_cents"] == 1500 and b["deposit_paid_cents"] == 0 and b["deposit_due_cents"] == 1500
    assert f"/pay/deposit/{b['id']}?k=" in b["payment_url"]
    with client.app.state.db.session() as conn:
        conf_mail = conn.execute(
            "SELECT body FROM outbound_messages WHERE booking_id=? AND kind='booking_confirmation' AND channel='email'",
            (b["id"],),
        ).fetchone()
    assert conf_mail and f"/pay/deposit/{b['id']}?k=" in conf_mail["body"]

    # Another family cannot start checkout for someone else's booking
    as_family(client, OTHER)
    assert client.post(f"/api/bookings/{b['id']}/deposit/checkout", json={}).status_code == 404

    # Signed email redirect works with valid token and rejects bad token
    token = stripe_checkout.deposit_token(client.app.state.settings.session_secret, b["id"])
    assert client.get(f"/pay/deposit/{b['id']}", params={"k": "bad"}, follow_redirects=False).status_code == 404
    redir = client.get(f"/pay/deposit/{b['id']}", params={"k": token}, follow_redirects=False)
    assert redir.status_code == 303 and redir.headers["location"].startswith("https://checkout.stripe.test/dep/")

    # Family starts checkout, webhook records deposit once and credits visit invoice
    as_family(client)
    session = client.post(f"/api/bookings/{b['id']}/deposit/checkout", json={})
    assert session.status_code == 200, session.text
    assert calls[-1][1]["line_items"][0]["price_data"]["unit_amount"] == 1500
    assert calls[-1][1]["metadata"]["purpose"] == "deposit"
    assert calls[-1][1]["metadata"]["booking_id"] == str(b["id"])
    event = {"type": "checkout.session.completed", "data": {"object": {
        "id": session.json()["id"], "payment_status": "paid", "amount_total": 1500, "payment_intent": "pi_dep_1",
    }}}
    body, header = signed(event)
    assert client.post("/api/stripe/webhook", content=body, headers={"stripe-signature": header}).status_code == 200
    dup = client.post("/api/stripe/webhook", content=body, headers={"stripe-signature": header})
    assert dup.status_code == 200 and dup.json().get("duplicate") is True

    listing = client.get("/api/bookings").json()
    assert listing["stripe_enabled"] is True
    row = next(item for item in listing["bookings"] if item["id"] == b["id"])
    assert row["deposit_paid_cents"] == 1500 and row["deposit_due_cents"] == 0 and row["payment_url"] == ""
    assert client.post(f"/api/bookings/{b['id']}/deposit/checkout", json={}).status_code == 409  # already paid
    with client.app.state.db.session() as conn:
        receipt_mail = conn.execute(
            "SELECT to_address, body FROM outbound_messages WHERE booking_id=? AND kind='receipt'", (b["id"],)
        ).fetchone()
    assert receipt_mail and receipt_mail["to_address"] == "family@example.test" and "/receipts/" in receipt_mail["body"]

    # Billing the visit applies the Stripe deposit automatically
    as_owner(client, world)
    visit_inv = client.post(f"/api/bookings/{b['id']}/invoice", json={})
    assert visit_inv.status_code == 200, visit_inv.text
    client.post(f"/api/invoices/{visit_inv.json()['id']}/approve", json={})
    inv_detail = client.get(f"/api/invoices/{visit_inv.json()['id']}").json()
    assert inv_detail["amount_cents"] == 2500 and inv_detail["paid_cents"] == 1500 and inv_detail["balance_cents"] == 1000

    # 2. Guest booking (no login) + manage view + reschedule before webhook arrives
    client.cookies.clear()
    guest_booked = client.post("/api/public/bookings", json={
        "class_id": world["class_id"], "occurrence_date": dates[1],
        "name": "Sam Guest", "email": "sam.guest@example.test", "phone": "",
    })
    assert guest_booked.status_code == 200, guest_booked.text
    gb = guest_booked.json()
    cancel_token = gb["cancel_token"]
    assert gb["deposit_due_cents"] == 1500 and f"/pay/deposit/{gb['id']}?k=" in gb["payment_url"]
    managed = client.post("/api/public/manage", json={"token": cancel_token})
    assert managed.status_code == 200 and managed.json()["booking"]["deposit_due_cents"] == 1500
    assert managed.json()["booking"]["stripe_enabled"] is True
    assert client.post("/api/public/bookings/deposit-checkout", json={"token": "invalid-token-12345"}).status_code == 404
    guest_session = client.post("/api/public/bookings/deposit-checkout", json={"token": cancel_token})
    assert guest_session.status_code == 200, guest_session.text
    assert cancel_token not in calls[-1][1]["success_url"]
    assert cancel_token not in calls[-1][1]["cancel_url"]

    # Guest moves the booking before the Stripe webhook arrives: deposit follows to the new booking
    moved = client.post("/api/public/bookings/reschedule", json={
        "class_id": world["class_id"], "occurrence_date": dates[2], "cancel_token": cancel_token,
    })
    assert moved.status_code == 200, moved.text
    new_id = moved.json()["id"]
    new_token = moved.json()["cancel_token"]
    body, header = signed({"type": "checkout.session.completed", "data": {"object": {
        "id": guest_session.json()["id"], "payment_status": "paid", "amount_total": 1500, "payment_intent": "pi_dep_2",
    }}})
    assert client.post("/api/stripe/webhook", content=body, headers={"stripe-signature": header}).status_code == 200
    managed_after = client.post("/api/public/manage", json={"token": new_token}).json()["booking"]
    assert managed_after["id"] == new_id and managed_after["deposit_paid_cents"] == 1500 and managed_after["deposit_due_cents"] == 0
    assert managed_after["payment_url"] == ""
    with client.app.state.db.session() as conn:
        guest_mail = conn.execute(
            "SELECT to_address, body FROM outbound_messages WHERE booking_id=? AND kind='receipt'", (new_id,)
        ).fetchone()
    assert guest_mail and guest_mail["to_address"] == "sam.guest@example.test" and "/receipts/" not in guest_mail["body"]

    # 3. Cancelled booking refuses deposit checkout
    guest_cancel = client.post("/api/public/bookings", json={
        "class_id": world["class_id"], "occurrence_date": dates[1],
        "name": "Pat Cancel", "email": "pat.cancel@example.test", "phone": "",
    }).json()
    assert client.post("/api/public/bookings/cancel", json={"cancel_token": guest_cancel["cancel_token"]}).status_code == 200
    assert client.post("/api/public/bookings/deposit-checkout", json={"token": guest_cancel["cancel_token"]}).status_code == 409

    # Owner online-payments status shows deposit sessions with booking_id
    as_owner(client, world)
    recent = client.get("/api/online-payments").json()["recent"]
    assert any(row["purpose"] == "deposit" and row["booking_id"] == b["id"] and row["status"] == "paid" for row in recent)


def test_stripe_checkouts_schema_upgrades_existing_table_for_deposits(make_client):
    from app.demand import schema as demand_schema
    client = make_client()
    db = client.app.state.db
    if db.backend != "sqlite":
        return
    with db.session() as conn:
        conn.execute("DROP TABLE stripe_checkouts")
        conn.execute(
            """CREATE TABLE stripe_checkouts (
                 id INTEGER PRIMARY KEY AUTOINCREMENT,
                 session_id TEXT NOT NULL UNIQUE,
                 purpose TEXT NOT NULL CHECK (purpose IN ('invoice','voucher')),
                 invoice_id INTEGER REFERENCES invoices(id),
                 amount_cents INTEGER NOT NULL,
                 currency TEXT NOT NULL,
                 status TEXT NOT NULL CHECK (status IN ('open','paid','expired')),
                 details TEXT NOT NULL DEFAULT '',
                 result_id INTEGER,
                 created_at TEXT NOT NULL,
                 completed_at TEXT
               )"""
        )
        conn.execute(
            """INSERT INTO stripe_checkouts(session_id,purpose,invoice_id,amount_cents,currency,status,details,created_at)
               VALUES('cs_legacy','voucher',NULL,5000,'AUD','paid','{}','2026-11-01T00:00:00Z')"""
        )
    demand_schema.ensure(db)
    with db.session() as conn:
        assert "booking_id" in conn.columns("stripe_checkouts")
        legacy = conn.execute("SELECT session_id, status FROM stripe_checkouts WHERE session_id='cs_legacy'").fetchone()
        assert legacy and legacy["status"] == "paid"
        conn.execute(
            """INSERT INTO stripe_checkouts(session_id,purpose,invoice_id,booking_id,amount_cents,currency,status,details,created_at)
               VALUES('cs_new_dep','deposit',NULL,NULL,1500,'AUD','open','{}','2026-11-29T00:00:00Z')"""
        )


def test_stripe_is_off_without_keys(make_client):
    client = make_client()
    world = build_world(client)
    assert client.post("/api/public/vouchers/checkout", json={"amount_cents": 5000, "buyer_name": "Gina", "buyer_email": "g@example.test"}).status_code == 409
    as_owner(client, world)
    assert client.get("/api/online-payments").json()["enabled"] is False
    as_family(client)
    day = upcoming_dates(client, world, 1)[0]
    booking_id = book(client, world, day)
    assert client.post(f"/api/bookings/{booking_id}/deposit/checkout", json={}).status_code == 409


# ---------- reports ----------

def test_reports_cover_money_visits_retention_and_export_csv(make_client):
    client = make_client()
    world = build_world(client)
    as_family(client)
    dates = upcoming_dates(client, world, 2)
    first, second = (book(client, world, day) for day in dates)
    as_owner(client, world)
    client.post(f"/api/bookings/{first}/attend", json={})
    client.post(f"/api/bookings/{second}/no-show", json={})
    made = client.post(f"/api/bookings/{first}/invoice", json={}).json()
    client.post(f"/api/invoices/{made['id']}/approve", json={})
    client.post(f"/api/invoices/{made['id']}/payments", json={"amount_cents": 1000, "method": "cash"})
    start = date.today().replace(day=1).isoformat()
    end = dates[-1]
    report = client.get("/api/reports", params={"start": start, "end": end})
    assert report.status_code == 200, report.text
    body = report.json()
    assert body["summary"]["visits"] == 1
    assert body["summary"]["net_received_cents"] == 1000 and body["summary"]["no_show_rate"] == 50
    assert body["owing"] and body["owing"][0]["owing_cents"] == 1500 and body["summary"]["outstanding_cents"] == 1500
    exported = client.get("/api/reports/csv", params={"section": "owing", "start": start, "end": end})
    assert exported.status_code == 200 and "text/csv" in exported.headers["content-type"]
    rows = list(csv.reader(io.StringIO(exported.text)))
    assert len(rows) == 2
    assert client.get("/api/reports/csv", params={"section": "nope"}).status_code == 400
    as_family(client)
    assert client.get("/api/reports").status_code == 403
