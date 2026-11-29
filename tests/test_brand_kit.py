"""Brand kit, profile photos and the books gap features (reminders, statements, expenses, GST/BAS, bank import).
Every API test runs on SQLite, and on PostgreSQL too when KIT_TEST_POSTGRES_URL is set."""
import importlib
import io
import os
import sys
from contextlib import ExitStack
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from uuid import uuid4

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_portal import build_world, login  # noqa: E402

from app.brandkit import colour, images  # noqa: E402
from app.books import bank, expenses, reminders  # noqa: E402

OWNER = ("owner@example.test", "OwnerPortal!26")
FAMILY = ("family@example.test", "FamilyPortal!26")
OTHER = ("other@example.test", "OtherPortal!26")
GOOD_ABN = "51824753556"
BACKENDS = ["sqlite"] + (["postgres"] if os.environ.get("KIT_TEST_POSTGRES_URL") else [])


def _postgres_target(stack) -> str:
    import psycopg
    from psycopg import sql
    base = os.environ["KIT_TEST_POSTGRES_URL"]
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


@pytest.fixture(params=BACKENDS)
def kit(request, tmp_path, monkeypatch):
    stack = ExitStack()

    def _make(**env):
        from fastapi.testclient import TestClient
        monkeypatch.setenv("KIT_SQLITE_PATH", str(tmp_path / "portal.db"))
        monkeypatch.setenv("KIT_DEMO", "false")
        monkeypatch.setenv("KIT_ENV", "development")
        monkeypatch.setenv("KIT_SESSION_SECRET", "test-secret-test-secret-test-secret-1")
        monkeypatch.setenv("KIT_XERO_ENABLED", "false")
        monkeypatch.setenv("KIT_PASSWORD_ITERATIONS", "120000")
        monkeypatch.setenv("KIT_OUTBOUND_INTERVAL_SECONDS", "0")
        monkeypatch.setenv("KIT_PUBLIC_URL", "https://testserver")
        monkeypatch.setenv("KIT_SMTP_HOST", "smtp.example.test")
        monkeypatch.setenv("KIT_SMTP_FROM", "desk@example.test")
        monkeypatch.delenv("KIT_DATABASE_URL", raising=False)
        monkeypatch.delenv("DATABASE_URL", raising=False)
        if request.param == "postgres":
            monkeypatch.setenv("KIT_DATABASE_URL", _postgres_target(stack))
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        import app.config as config
        importlib.reload(config)
        from app.main import create_app
        application = create_app()
        client = stack.enter_context(TestClient(application, base_url="https://testserver"))
        client.outbox = []
        application.state.mailer.transport = client.outbox.append
        assert client.get("/api/health").json()["database"] == ("postgresql" if request.param == "postgres" else "sqlite")
        return client

    yield _make
    stack.close()


def as_owner(client, world):
    client.cookies.clear()
    login(client, *OWNER, world["owner_secret"])


def as_manager(client, world):
    client.cookies.clear()
    login(client, "manager@example.test", "ManagerPortal!26", world["manager_secret"])


def as_user(client, who):
    client.cookies.clear()
    login(client, *who)


def jpeg_with_gps(size=(900, 600), colour_rgb=(200, 40, 90)) -> bytes:
    img = Image.new("RGB", size, colour_rgb)
    exif = Image.Exif()
    exif[0x010F] = "SecretCam"          # Make
    exif[0x8825] = {1: "S", 2: (37.0, 48.0, 0.0), 3: "E", 4: (144.0, 58.0, 0.0)}  # GPS block
    out = io.BytesIO()
    img.save(out, "JPEG", exif=exif)
    return out.getvalue()


def png(size=(400, 200), rgba=(20, 120, 220, 255)) -> bytes:
    out = io.BytesIO()
    Image.new("RGBA", size, rgba).save(out, "PNG")
    return out.getvalue()


def gst_on(client, **extra):
    body = {"tax_registered": True, "tax_rate_bp": 1000, "prices_include_tax": True, "business_number": GOOD_ABN,
            "legal_name": "Example Services Pty Ltd", "payment_terms_days": 14, "bank_details": "BSB 000-000 Account 0000 0000", **extra}
    response = client.put("/api/tax-settings", json=body)
    assert response.status_code == 200, response.text


def issue_invoice(client, world, cents=11000, description="Consultation", family=None):
    made = client.post("/api/invoices", json={"family_id": family or world["family"], "description": description, "amount_cents": cents})
    assert made.status_code == 200, made.text
    invoice_id = made.json()["id"]
    assert client.post(f"/api/invoices/{invoice_id}/approve", json={}).status_code == 200
    sent = client.post(f"/api/invoices/{invoice_id}/send", json={})
    assert sent.status_code == 200, sent.text
    return invoice_id


# ---------- pure helpers ----------

def test_colour_contrast_picks_readable_ink_and_text():
    yellow = colour.palette("#ffd400", "")
    assert yellow["on_primary"] == "#0b0d17"          # dark ink on a light button
    assert colour.contrast(yellow["primary_text"], "#ffffff") >= 4.5
    navy = colour.palette("#1e2a78", "")
    assert navy["on_primary"] == "#ffffff" and navy["primary_text"] == "#1e2a78"
    assert colour.contrast("#000000", "#ffffff") == pytest.approx(21, rel=0.01)


def test_avatar_is_square_small_and_has_no_exif_or_gps():
    made = images.avatar(jpeg_with_gps())
    for key, fmt in (("webp", "WEBP"), ("jpg", "JPEG")):
        img = Image.open(io.BytesIO(made[key]))
        assert img.format == fmt and img.size == (256, 256)
        assert not img.getexif(), key
        assert b"SecretCam" not in made[key]


def test_uploads_reject_fakes_oversize_and_decompression_bombs():
    for bad in (b"<html>not an image</html>", b"GIF89a" + b"\0" * 20, b""):
        with pytest.raises(Exception) as caught:
            images.avatar(bad)
        assert getattr(caught.value, "status", 400) == 400
    with pytest.raises(Exception) as caught:
        images.avatar(b"\xff\xd8\xff" + b"\0" * (images.MAX_PHOTO_BYTES + 1))
    assert caught.value.status == 413
    # A tiny PNG that claims to be 20000 x 20000 pixels must be refused before decoding.
    bomb = io.BytesIO()
    Image.new("1", (20000, 20000)).save(bomb, "PNG", optimize=True)
    assert len(bomb.getvalue()) < images.MAX_PHOTO_BYTES
    with pytest.raises(Exception) as caught:
        images.avatar(bomb.getvalue())
    assert caught.value.status == 400


def test_svg_logo_is_sanitised():
    dirty = (b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
             b'viewBox="0 0 10 10" onload="alert(1)"><script>alert(2)</script><a href="javascript:alert(3)"><rect width="10" height="10" '
             b'fill="red" onclick="x()"/></a><foreignObject><div>hi</div></foreignObject><image xlink:href="https://evil.example/x.png"/>'
             b'<rect style="fill:url(https://evil.example/a)" width="1" height="1"/><circle r="2" fill="url(#g)"/></svg>')
    clean = images.sanitize_svg(dirty).decode()
    for banned in ("onload", "script", "javascript", "onclick", "foreignObject", "evil.example"):
        assert banned not in clean, banned
    assert "<rect" in clean and 'url(#g)' in clean
    with pytest.raises(Exception):
        images.sanitize_svg(b'<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]><svg xmlns="http://www.w3.org/2000/svg">&x;</svg>')
    with pytest.raises(Exception):
        images.sanitize_svg(b"<html><body>no</body></html>")


def test_reminder_stage_maths_sends_only_the_latest_due_step():
    schedule = {"enabled": True, "stages": [{"days": -3, "note": ""}, {"days": 1, "note": ""}, {"days": 7, "note": ""}]}
    due = date(2026, 11, 1)
    assert reminders.due_stage(schedule, due, date(2026, 10, 27), set()) == (None, [])
    assert reminders.due_stage(schedule, due, date(2026, 10, 29), set()) == (0, [])
    stage, skipped = reminders.due_stage(schedule, due, date(2026, 11, 10), set())
    assert stage == 2 and skipped == [0, 1]
    assert reminders.due_stage(schedule, due, date(2026, 11, 10), {0, 1, 2}) == (None, [])
    assert reminders.kind_for(-3) == "invoice_reminder" and reminders.kind_for(7) == "invoice_overdue"


def test_bank_csv_formats_and_gst_maths():
    assert bank.parse_amount("(12.50)") == -1250 and bank.parse_amount("1,234.56") == 123456
    assert bank.parse_amount("12,50") == 1250 and bank.parse_amount("45.00 DR") == -4500 and bank.parse_amount("x") is None
    assert bank.parse_date("03/04/2026", month_first=False) == date(2026, 4, 3)
    assert bank.parse_date("03/04/2026", month_first=True) == date(2026, 3, 4)
    assert bank.parse_date("5 Nov 2026", month_first=False) == date(2026, 11, 5)
    headed = bank.parse("Date,Description,Debit,Credit\n01/11/2026,Coffee beans,22.00,\n02/11/2026,Payment INV-00001,,110.00\n")
    assert [(r["posted_on"], r["amount_cents"]) for r in headed] == [("2026-11-01", -2200), ("2026-11-02", 11000)]
    bare = bank.parse("02/11/2026,-15.00,Card fee\n02/11/2026,-15.00,Card fee\n")
    assert len(bare) == 2 and bare[0]["fingerprint"] != bare[1]["fingerprint"]  # two real identical fees both count
    assert expenses.included_tax(11000, 1000) == 1000 and expenses.included_tax(5500, 1000) == 500


# ---------- brand kit API ----------

def test_brand_settings_flow_to_invoice_email_icons_and_public_config(kit):
    client = kit()
    world = build_world(client)
    as_owner(client, world)
    gst_on(client)
    saved = client.put("/api/brand", json={
        "business_name": "Northwind Studio", "tagline": "Calm, clever care", "legal_name": "Northwind Studio Pty Ltd",
        "tax_id": GOOD_ABN, "address": "1 Example Rd, Melbourne VIC", "email": "hello@northwind.example", "phone": "03 9000 0000",
        "website": "northwind.example", "footer": "Thanks for choosing local.", "signature": "Sam, owner", "primary": "#ffd400",
        "secondary": "#1e2a78", "layout": "bold"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["contact"]["website"] == "https://northwind.example"
    assert client.put("/api/brand/logo/light", content=png(), headers={"Content-Type": "image/png"}).status_code == 200
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 20"><rect width="40" height="20" fill="#fff"/><script>x</script></svg>'
    dark = client.put("/api/brand/logo/dark", content=svg, headers={"Content-Type": "image/svg+xml"})
    assert dark.status_code == 200, dark.text
    assert client.put("/api/brand/logo/icon", content=svg, headers={"Content-Type": "image/svg+xml"}).status_code == 400
    kit_now = client.get("/api/brand").json()
    served = client.get(kit_now["slots"]["dark"]["url"])
    assert served.status_code == 200 and b"script" not in served.content
    assert "sandbox" in served.headers["content-security-policy"] and served.headers["x-content-type-options"] == "nosniff"

    config = client.get("/api/public-config").json()
    assert config["business_name"] == "Northwind Studio" and config["palette"]["on_primary"] == "#0b0d17"
    assert config["logo"].startswith("/media/b/") and config["logo_dark"].endswith(".svg") and config["layout"] == "bold"

    invoice_id = issue_invoice(client, world)
    page = client.get(f"/invoices/{invoice_id}/print").text
    assert "Northwind Studio" in page and "/media/b/" in page and "Thanks for choosing local." in page
    assert "northwind.example" in page and "#ffd400" in page.lower()
    mail = client.outbox[-1]
    assert "Sam, owner" in mail["body"] and "Northwind Studio Pty Ltd" in mail["body"]
    assert "#ffd400" in mail["html"].lower() and "Sam, owner" in mail["html"] and "https://testserver/media/b/" in mail["html"]
    assert mail["body"].count("Sam, owner") == 1

    for path in ("/brand/icon-64.png", "/brand/icon-192.png", "/brand/icon-512.png", "/brand/icon-maskable-512.png", "/brand/og.png"):
        art = client.get(path)
        assert art.status_code == 200 and art.headers["content-type"] == "image/png", path
    assert Image.open(io.BytesIO(client.get("/brand/og.png").content)).size == (1200, 630)
    manifest = client.get("/manifest.webmanifest").json()
    assert manifest["name"] == "Northwind Studio" and manifest["accent_color"] == "#ffd400"
    assert manifest["icons"][0]["src"].startswith("/brand/icon-192.png?v=") and manifest["icons"][-1]["purpose"] == "maskable"
    home = client.get("/").text
    assert 'og:title" content="Northwind Studio"' in home and "/brand/icon-64.png" in home and "/brand/icon-180.png" in home
    assert "/manifest.webmanifest?v=" in home and "<title>Northwind Studio</title>" in home
    assert "Content-Security-Policy" in client.get("/").headers or "content-security-policy" in client.get("/").headers

    as_user(client, FAMILY)
    assert client.get("/api/brand").status_code in (401, 403)
    assert client.put("/api/brand/logo/light", content=png(), headers={"Content-Type": "image/png"}).status_code in (401, 403)


def test_logo_upload_rejects_bad_and_oversize_files(kit):
    client = kit()
    world = build_world(client)
    as_owner(client, world)
    assert client.put("/api/brand/logo/light", content=b"%PDF-1.4 nope", headers={"Content-Type": "image/png"}).status_code == 400
    assert client.put("/api/brand/logo/nope", content=png(), headers={"Content-Type": "image/png"}).status_code in (400, 404, 422)
    huge = b"<svg>" + b" " * (images.MAX_SVG_BYTES + 10) + b"</svg>"
    assert client.put("/api/brand/logo/light", content=huge, headers={"Content-Type": "image/svg+xml"}).status_code == 413
    assert client.put("/api/brand", json={"business_name": "X", "primary": "red"}).status_code == 422


def test_setup_guide_and_brand_kit_share_one_logo_colour_and_contact(kit):
    import base64
    client = kit()
    world = build_world(client)
    as_owner(client, world)
    # The setup guide's logo goes through the brand kit: re-encoded PNG, one copy, shown in both screens.
    guided = client.put("/api/onboarding/brand", json={"logo": "data:image/png;base64," + base64.b64encode(png((300, 100))).decode(),
                                                        "accent": "#0f766e"})
    assert guided.status_code == 200, guided.text
    kit_view = client.get("/api/brand").json()
    assert kit_view["slots"]["light"]["url"] == guided.json()["brand"]["logo"] and kit_view["palette"]["primary"] == "#0f766e"
    version = kit_view["version"]
    # Contact details saved in the brand kit appear in the setup guide (same settings keys).
    body = {"business_name": "Northwind Studio", "email": "hi@northwind.example", "phone": "03 9000 0001", "website": "northwind.example",
            "primary": "#1d4ed8"}
    assert client.put("/api/brand", json=body).status_code == 200
    guide = client.get("/api/onboarding").json()
    assert guide["business"]["contact_email"] == "hi@northwind.example" and guide["business"]["website"] == "https://northwind.example"
    assert guide["brand"]["accent"] == "#1d4ed8" and client.get("/manifest.webmanifest").json()["accent_color"] == "#1d4ed8"
    assert client.get("/api/brand").json()["version"] != version
    # An older setup-guide logo (stored inline before the brand kit) still shows until a new logo replaces it.
    with client.app.state.db.session() as conn:
        conn.execute("DELETE FROM portal_settings WHERE key='brand_logo_light'")
        conn.execute("INSERT INTO portal_settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                     ("brand_logo", "data:image/png;base64," + base64.b64encode(png((64, 64))).decode()))
    legacy = client.get("/api/public-config").json()["logo"]
    assert legacy.startswith("/brand/logo?v=") and client.get(legacy).status_code == 200
    assert client.put("/api/brand/logo/light", content=png(), headers={"Content-Type": "image/png"}).status_code == 200
    assert client.get("/api/public-config").json()["logo"].startswith("/media/b/") and client.get("/brand/logo").status_code == 404
    # Removing the logo from the guide clears it everywhere.
    assert client.put("/api/onboarding/brand", json={"logo": "", "accent": "#1d4ed8"}).status_code == 200
    assert client.get("/api/brand").json()["slots"]["light"]["url"] == ""


# ---------- profile photos ----------

def test_profile_photos_permissions_and_privacy(kit):
    client = kit()
    world = build_world(client)
    as_user(client, FAMILY)
    mine = client.put("/api/me/avatar", content=jpeg_with_gps(), headers={"Content-Type": "image/jpeg"})
    assert mine.status_code == 200, mine.text
    stored = client.get(mine.json()["webp"])
    assert stored.status_code == 200 and stored.headers["content-type"] == "image/webp" and b"SecretCam" not in stored.content
    assert client.put("/api/me/avatar", content=b"nope", headers={"Content-Type": "image/jpeg"}).status_code == 400
    too_big = b"\xff\xd8\xff" + b"\0" * (images.MAX_PHOTO_BYTES + 5)
    assert client.put("/api/me/avatar", content=too_big, headers={"Content-Type": "image/jpeg"}).status_code == 413

    as_owner(client, world)
    staff = client.put(f"/api/users/{world['staff']}/avatar", content=png((300, 300)), headers={"Content-Type": "image/png"})
    assert staff.status_code == 200
    listing = client.get("/api/avatars").json()
    assert {str(world["family"]), str(world["staff"])} <= set(listing["avatars"])
    assert listing["people"][str(world["staff"])]["first_name"] == "Sasha"

    as_user(client, OTHER)
    seen = client.get("/api/avatars").json()["avatars"]
    assert str(world["family"]) not in seen and str(world["staff"]) in seen   # other clients stay private, the team is visible
    assert client.get(mine.json()["webp"]).status_code == 404
    assert client.get(staff.json()["webp"]).status_code == 200
    client.cookies.clear()
    assert client.get(staff.json()["webp"]).status_code in (401, 403)

    as_manager(client, world)
    assert client.put(f"/api/users/{world['owner']}/avatar", content=png(), headers={"Content-Type": "image/png"}).status_code == 404
    assert client.delete(f"/api/users/{world['family']}/avatar").status_code == 200
    assert str(world["family"]) not in client.get("/api/avatars").json()["avatars"]


def test_google_sign_in_picture_is_copied_once_and_removal_sticks(kit):
    client = kit()
    world = build_world(client)
    calls = []
    client.app.state.avatar_fetch = lambda url: calls.append(url) or jpeg_with_gps((120, 160))
    with client.app.state.db.session() as conn:
        conn.execute("UPDATE users SET avatar_url=? WHERE id=?", ("https://lh3.googleusercontent.com/a/photo", world["family"]))
        conn.execute("UPDATE users SET avatar_url=? WHERE id=?", ("https://evil.example/p.png", world["other"]))
    as_user(client, FAMILY)
    found = client.get("/api/avatars").json()["avatars"][str(world["family"])]
    assert found["source"] == "google" and calls == ["https://lh3.googleusercontent.com/a/photo"]
    client.get("/api/avatars")
    assert len(calls) == 1
    assert client.delete("/api/me/avatar").status_code == 200
    assert str(world["family"]) not in client.get("/api/avatars").json()["avatars"] and len(calls) == 1
    client.app.state.background_tick()
    assert len(calls) == 1          # the off-list host is never fetched
    as_user(client, OTHER)
    assert str(world["other"]) not in client.get("/api/avatars").json()["avatars"]


# ---------- reminders and statements ----------

def test_scheduled_reminders_send_latest_stage_stop_when_paid_and_pause(kit):
    client = kit()
    world = build_world(client)
    as_owner(client, world)
    gst_on(client)
    bad = client.put("/api/books/reminders", json={"enabled": True, "stages": [{"days": 1}, {"days": 1}]})
    assert bad.status_code == 400
    saved = client.put("/api/books/reminders", json={"enabled": True, "stages": [{"days": -3}, {"days": 1}, {"days": 7, "note": "Hi {client}!"}]})
    assert saved.status_code == 200 and len(saved.json()["stages"]) == 3
    first = issue_invoice(client, world, description="Late one")
    second = issue_invoice(client, world, description="Paused one")
    third = issue_invoice(client, world, description="Paid one")
    late = (date.today() - timedelta(days=9)).isoformat()
    with client.app.state.db.session() as conn:
        for invoice_id in (first, second, third):
            conn.execute("UPDATE invoices SET due_date=? WHERE id=?", (late, invoice_id))
    assert client.post(f"/api/invoices/{second}/reminders/pause", json={}).status_code == 200
    paid = client.post(f"/api/invoices/{third}/payments", json={"amount_cents": 11000, "method": "bank", "reference": "Paid",
                                                                 "received_on": date.today().isoformat()})
    assert paid.status_code == 200, paid.text
    before = len(client.outbox)
    ran = client.post("/api/books/reminders/run", json={}).json()
    assert ran["queued"] == 1
    reminder = [mail for mail in client.outbox[before:] if "overdue" in mail["subject"].lower()]
    assert len(reminder) == 1 and "Hi Farah!" in reminder[0]["body"] and "overdue" in reminder[0]["body"].lower()
    assert client.post("/api/books/reminders/run", json={}).json()["queued"] == 0
    log = client.get("/api/books/reminders").json()
    assert [row["stage"] for row in log["log"]] == [2] and [row["invoice_id"] for row in log["paused"]] == [second]
    # The old single weekly chase is switched off so clients never get two emails.
    assert client.app.state.background_tick().get("chased", 0) == 0


def test_statements_balance_and_family_sees_only_their_own(kit):
    client = kit()
    world = build_world(client)
    as_owner(client, world)
    gst_on(client)
    one = issue_invoice(client, world, 11000, "First")
    issue_invoice(client, world, 5500, "Second")
    client.post(f"/api/invoices/{one}/payments", json={"amount_cents": 6000, "method": "cash", "reference": "part",
                                                       "received_on": date.today().isoformat()})
    old = (date.today() - timedelta(days=40)).isoformat()
    with client.app.state.db.session() as conn:
        conn.execute("UPDATE invoices SET due_date=? WHERE id=?", (old, one))
    owing = client.get(f"/api/statements/{world['family']}").json()
    assert owing["total_cents"] == 10500 and owing["ages"]["d31_60"] == 5000
    activity = client.get(f"/api/statements/{world['family']}?type=activity").json()
    assert activity["invoiced_cents"] == 16500 and activity["received_cents"] == 6000 and activity["closing_cents"] == 10500
    clients = {row["id"]: row for row in client.get("/api/statements").json()["clients"]}
    assert clients[world["family"]]["owing_cents"] == 10500
    page = client.get(f"/statements/{world['family']}/print?type=outstanding")
    assert page.status_code == 200 and "BSB 000-000" in page.text
    before = len(client.outbox)
    sent = client.post("/api/statements/send-all", json={}).json()
    statements_sent = [mail for mail in client.outbox[before:] if "statement" in mail["subject"].lower()]
    assert sent["queued"] == 1 and len(statements_sent) == 1 and "/statements/" in statements_sent[0]["body"]
    as_user(client, FAMILY)
    assert client.get(f"/api/statements/{world['family']}").status_code == 200
    assert client.get(f"/api/statements/{world['other']}").status_code == 404
    assert client.get("/api/statements").status_code in (401, 403)


# ---------- expenses, GST and bank ----------

def test_expenses_receipts_and_gst_bas_summary(kit):
    client = kit()
    world = build_world(client)
    as_owner(client, world)
    gst_on(client)
    today = date.today().isoformat()
    made = client.post("/api/expenses", json={"spent_on": today, "supplier": "Officeworks", "category": "supplies", "amount_cents": 3300})
    assert made.status_code == 200, made.text
    client.post("/api/expenses", json={"spent_on": today, "supplier": "Insurer", "category": "insurance", "amount_cents": 5000, "includes_tax": False})
    assert client.post("/api/expenses", json={"spent_on": today, "supplier": "X", "category": "yachts", "amount_cents": 100}).status_code == 400
    receipt = client.put(f"/api/expenses/{made.json()['id']}/receipt", content=jpeg_with_gps((2400, 3200)), headers={"Content-Type": "image/jpeg"})
    assert receipt.status_code == 200, receipt.text
    image = client.get(receipt.json()["receipt_url"])
    assert image.status_code == 200 and max(Image.open(io.BytesIO(image.content)).size) <= 1600 and b"SecretCam" not in image.content
    assert client.put(f"/api/expenses/{made.json()['id']}/receipt", content=b"%PDF-1.4\n1 0 obj\n%%EOF", headers={"Content-Type": "application/pdf"}).status_code == 200
    listing = client.get("/api/expenses").json()
    assert listing["total_cents"] == 8300 and listing["tax_cents"] == 300 and listing["missing_receipts"] == 1
    csv_text = client.get("/api/expenses/csv").text
    assert "Officeworks" in csv_text and "33.00" in csv_text

    issued = issue_invoice(client, world, 11000)
    tax = client.get("/api/books/tax?basis=accrual").json()
    assert tax["bas"]["G1"] == 11000 and tax["bas"]["1A"] == 1000 and tax["bas"]["1B"] == 300 and tax["bas"]["net"] == 700
    assert tax["pnl"]["income_cents"] == 10000 and tax["pnl"]["profit_cents"] == 10000 - 3000 - 5000
    cash = client.get("/api/books/tax?basis=cash").json()
    assert cash["bas"]["G1"] == 0
    client.post(f"/api/invoices/{issued}/payments", json={"amount_cents": 11000, "method": "bank", "reference": "x", "received_on": today})
    assert client.get("/api/books/tax?basis=cash").json()["bas"]["1A"] == 1000
    assert "G1" in client.get("/api/books/tax/csv").text
    as_user(client, FAMILY)
    assert client.get("/api/expenses").status_code in (401, 403)
    assert client.get(receipt.json()["receipt_url"]).status_code in (401, 403, 404)


def test_bank_import_dedupes_suggests_matches_and_undoes(kit):
    client = kit()
    world = build_world(client)
    as_owner(client, world)
    gst_on(client)
    invoice_id = issue_invoice(client, world, 11000)
    number = client.get(f"/api/invoices/{invoice_id}").json()["number"]
    today = date.today()
    spent = client.post("/api/expenses", json={"spent_on": today.isoformat(), "supplier": "Adobe", "category": "software", "amount_cents": 2999}).json()
    day = today.strftime("%d/%m/%Y")
    statement = (f"Date,Amount,Description,Reference\n{day},110.00,Transfer from Farah,{number}\n{day},-29.99,ADOBE SYSTEMS,\n"
                 f"{day},-8.80,CAFE LATTE MELB,\n{day},=cmd(),Formula row,\n")
    first = client.post("/api/bank/import?filename=nov.csv", content=statement.encode(), headers={"Content-Type": "text/csv"})
    assert first.status_code == 200, first.text
    assert first.json()["added"] == 3
    again = client.post("/api/bank/import?filename=nov.csv", content=statement.encode(), headers={"Content-Type": "text/csv"}).json()
    assert again["added"] == 0 and again["skipped"] == 3
    lines = {row["description"]: row for row in client.get("/api/bank/lines").json()["lines"]}
    money_in = lines["Transfer from Farah"]
    assert money_in["suggestions"][0]["kind"] == "invoice" and money_in["suggestions"][0]["id"] == invoice_id
    assert lines["ADOBE SYSTEMS"]["suggestions"][0] == {**lines["ADOBE SYSTEMS"]["suggestions"][0], "kind": "expense", "id": spent["id"]}
    assert client.post(f"/api/bank/lines/{lines['CAFE LATTE MELB']['id']}/match", json={"kind": "invoice", "id": invoice_id}).status_code == 400

    auto = client.post("/api/bank/auto", json={}).json()
    assert auto["matched"] == 2
    assert client.get(f"/api/invoices/{invoice_id}").json()["balance_cents"] == 0
    made = client.post(f"/api/bank/lines/{lines['CAFE LATTE MELB']['id']}/expense", json={"category": "supplies"})
    assert made.status_code == 200, made.text
    assert client.get("/api/expenses").json()["total_cents"] == 2999 + 880
    assert client.get("/api/bank/lines").json()["counts"] == {"open": 0, "matched": 3, "ignored": 0}

    assert client.post(f"/api/bank/lines/{money_in['id']}/undo", json={}).status_code == 200
    assert client.get(f"/api/invoices/{invoice_id}").json()["balance_cents"] == 11000
    assert client.post(f"/api/bank/lines/{money_in['id']}/ignore", json={}).status_code == 200
    assert client.post("/api/bank/import", content=b"\x00\x01garbage", headers={"Content-Type": "text/csv"}).status_code == 400
