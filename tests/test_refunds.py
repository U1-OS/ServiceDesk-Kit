"""Refunds, returns and credit (adjustment) notes; the scan-to-pay QR code; branded HTML email."""
import csv
import io
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_booking import make_client  # noqa: E402,F401
from test_portal import build_world  # noqa: E402
from test_best_in_class import as_family, as_owner, gst_on  # noqa: E402

from app import email_templates, qr  # noqa: E402


def paid_invoice(client, world, lines=None):
    body = {"family_id": world["family"], "lines": lines or [
        {"description": "Private session", "quantity": 2, "unit_cents": 5500, "taxable": True},
        {"description": "Workbook", "quantity": 1, "unit_cents": 2000, "taxable": False},
    ]}
    invoice = client.post("/api/invoices", json=body).json()
    client.post(f"/api/invoices/{invoice['id']}/approve", json={})
    detail = client.get(f"/api/invoices/{invoice['id']}").json()
    paid = client.post(f"/api/invoices/{invoice['id']}/payments", json={"amount_cents": detail["amount_cents"], "method": "bank"})
    assert paid.status_code == 200, paid.text
    return client.get(f"/api/invoices/{invoice['id']}").json()


def test_owner_refund_by_line_issues_numbered_credit_note_with_gst(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    gst_on(client)
    invoice = paid_invoice(client, world)
    assert invoice["amount_cents"] == 13000 and invoice["tax_cents"] == 1000
    taxable = next(line for line in invoice["lines"] if line["taxable"])
    made = client.post("/api/refunds", json={"invoice_id": invoice["id"], "reason": "service_issue", "method": "bank",
                                              "lines": [{"line_id": taxable["id"], "quantity": 1}], "notes": "One session missed"})
    assert made.status_code == 200, made.text
    result = made.json()
    assert result["status"] == "refunded" and result["number"] == "CN-00001"
    assert result["amount_cents"] == 5500 and result["tax_cents"] == 500  # 1/11 of a GST-inclusive taxable line
    after = client.get(f"/api/invoices/{invoice['id']}").json()
    assert after["credited_cents"] == 5500 and after["balance_cents"] == 0 and after["payment_status"] == "part_refunded"
    assert any(p["kind"] == "refund" and p["amount_cents"] == 5500 for p in after["payments"])
    page = client.get(f"/credit-notes/{result['id']}/print")
    assert page.status_code == 200
    for needle in ("Adjustment note", "CN-00001", after["number"], "GST adjustment", "-$55.00", "-$5.00", "ABN 51 824 753 556", "Service issue"):
        assert needle in page.text, needle
    # Can't credit more than is left.
    too_much = client.post("/api/refunds", json={"invoice_id": invoice["id"], "reason": "goodwill", "method": "bank", "amount_cents": 7600})
    assert too_much.status_code == 409
    rest = client.post("/api/refunds", json={"invoice_id": invoice["id"], "reason": "goodwill", "method": "store_credit", "amount_cents": 7500})
    assert rest.status_code == 200 and rest.json()["number"] == "CN-00002"
    final = client.get(f"/api/invoices/{invoice['id']}").json()
    assert final["payment_status"] == "refunded" and final["credit_balance_cents"] == 7500
    listed = client.get("/api/refunds").json()
    assert listed["summary"]["refunded_month_cents"] == 13000 and listed["summary"]["pending"] == 0
    assert {row["number"] for row in listed["refunds"]} == {"CN-00001", "CN-00002"}
    metrics = client.get("/api/dashboard").json()["metrics"]
    assert metrics[9]["value"] == 13000 and metrics[9]["kind"] == "money" and metrics[8]["value"] == 0
    actions = {row["action"] for row in client.get("/api/audit").json()["events"]}
    assert "create_refund" in actions
    archive = zipfile.ZipFile(io.BytesIO(client.get("/api/export/csv").content))
    rows = list(csv.DictReader(io.StringIO(archive.read("refunds.csv").decode("utf-8-sig"))))
    assert {row["number"] for row in rows} == {"CN-00001", "CN-00002"}
    # Money-back refunds can't exceed what was paid; a draft can't be refunded.
    draft = client.post("/api/invoices", json={"family_id": world["family"], "description": "Draft", "amount_cents": 1000}).json()
    assert client.post("/api/refunds", json={"invoice_id": draft["id"], "reason": "other", "method": "cash", "amount_cents": 100}).status_code == 409


def test_client_requests_owner_approves_or_declines(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    gst_on(client)
    invoice = paid_invoice(client, world, [{"description": "Kit bag", "quantity": 1, "unit_cents": 4400, "taxable": True}])
    as_family(client)
    asked = client.post("/api/refunds/request", json={"invoice_id": invoice["id"], "kind": "return", "reason": "product_return",
                                                      "note": "Wrong size", "items_returned": "1 x Kit bag"})
    assert asked.status_code == 200, asked.text
    again = client.post("/api/refunds/request", json={"invoice_id": invoice["id"], "reason": "other"})
    assert again.status_code == 409
    mine = client.get("/api/refunds").json()["refunds"]
    assert mine[0]["status"] == "requested" and "notes" not in mine[0] and "summary" not in client.get("/api/refunds").json()
    assert client.post("/api/refunds", json={"invoice_id": invoice["id"], "reason": "other", "method": "cash", "amount_cents": 1}).status_code == 403
    as_owner(client, world)
    assert client.get("/api/refunds").json()["summary"]["pending"] == 1
    assert client.get("/api/dashboard").json()["metrics"][8]["value"] == 1
    approved = client.post(f"/api/refunds/{asked.json()['id']}/approve", json={"method": "card", "item_condition": "unopened", "restock": True})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "refunded" and approved.json()["tax_cents"] == 400
    assert client.post(f"/api/refunds/{asked.json()['id']}/decline", json={}).status_code == 409
    note = client.get(f"/credit-notes/{asked.json()['id']}/print").text
    assert "1 x Kit bag" in note and "Unopened" in note and "Restocked" in note
    as_family(client)
    assert client.get("/api/refunds").json()["refunds"][0]["status"] == "refunded"
    assert client.get(f"/credit-notes/{asked.json()['id']}/print").status_code == 200
    assert client.get("/api/invoices").json()["invoices"][0]["payment_status"] == "refunded"
    # A second invoice: the owner declines.
    as_owner(client, world)
    other = paid_invoice(client, world, [{"description": "Session", "quantity": 1, "unit_cents": 3000, "taxable": True}])
    as_family(client)
    second = client.post("/api/refunds/request", json={"invoice_id": other["id"], "reason": "goodwill"}).json()
    as_owner(client, world)
    assert client.post(f"/api/refunds/{second['id']}/decline", json={"notes": "Outside policy"}).json()["status"] == "declined"
    as_family(client)
    statuses = {row["id"]: row["status"] for row in client.get("/api/refunds").json()["refunds"]}
    assert statuses[second["id"]] == "declined"
    assert client.get(f"/credit-notes/{second['id']}/print").status_code == 404


def test_pack_credit_adds_sessions_back_and_xero_gets_a_draft(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    pack = client.post("/api/credit-packs", json={"family_id": world["family"], "name": "Five pack", "kind": "pack", "sessions": 5,
                                                   "low_balance_at": 1, "amount_cents": 10000})
    assert pack.status_code == 200, pack.text
    with client.app.state.db.session() as conn:
        row = conn.execute("SELECT id, invoice_id FROM credit_packs ORDER BY id DESC LIMIT 1").fetchone()
    pack_id, invoice_id = row["id"], row["invoice_id"]
    client.post(f"/api/invoices/{invoice_id}/approve", json={})
    client.post(f"/api/invoices/{invoice_id}/payments", json={"amount_cents": 10000, "method": "cash"})
    calls = []
    client.app.state.xero.enabled = True
    client.app.state.xero._transport = lambda doc, contact: calls.append(doc) or {"provider_id": "CN-DRAFT-1"}
    made = client.post("/api/refunds", json={"invoice_id": invoice_id, "reason": "goodwill", "method": "pack_credit", "amount_cents": 2000,
                                              "pack_id": pack_id, "pack_sessions": 1})
    assert made.status_code == 200, made.text
    assert made.json()["xero"] == "drafted" and calls and calls[0]["type"] == "credit_note"
    packs = {row["pack_id"]: row for row in client.get("/api/credit-packs").json()["packs"]}
    assert packs[pack_id]["sessions_remaining"] == 6


def test_invoice_page_has_pay_box_qr_and_owner_actions(make_client):
    client = make_client(KIT_PAYMENTS_ENABLED="true", KIT_PAYMENT_MODE="link")
    world = build_world(client)
    as_owner(client, world)
    gst_on(client, invoice_accent="#0f766e")
    invoice = client.post("/api/invoices", json={"family_id": world["family"], "description": "Term fee", "amount_cents": 22000}).json()
    client.post(f"/api/invoices/{invoice['id']}/approve", json={})
    with client.app.state.db.session() as conn:
        conn.execute("INSERT INTO invoice_payments(invoice_id,payment_url,payment_note,created_at) VALUES(?,?,?,?)",
                     (invoice["id"], "https://pay.example.test/i/abc", "", "2026-01-01T00:00:00Z"))
    html = client.get(f"/invoices/{invoice['id']}/print").text
    for needle in ("Amount due", "Bank transfer", "BSB 000-000", "Scan to pay", 'class="qr"', "data-pay=", "Record payment", "#0f766e",
                   "@page", "table-header-group", "Payment is due within 14 days"):
        assert needle in html, needle
    as_family(client)
    family_view = client.get(f"/invoices/{invoice['id']}/print").text
    assert "data-pay=" not in family_view and "data-csrf=\"\"" in family_view


def test_qr_matrix_shape_and_finder_patterns():
    for text, size in (("hi", 21), ("https://pay.example.test/i/INV-00012", 29), ("x" * 150, 49)):
        matrix = qr.encode(text)
        assert len(matrix) == size and all(len(row) == size for row in matrix)
        for x0, y0 in ((0, 0), (size - 7, 0), (0, size - 7)):
            ring = [matrix[y0][x0 + i] for i in range(7)]
            assert ring == [True] * 7
            assert matrix[y0 + 3][x0 + 3] and not matrix[y0 + 1][x0 + 1]
    svg = qr.svg("https://pay.example.test/x")
    assert svg.startswith("<svg") and "<rect" in svg
    try:
        import zxingcpp  # optional: a real decoder, when installed
        from PIL import Image
    except ImportError:
        return
    for text in ("https://pay.example.test/i/INV-00012", "y" * 300):
        matrix = qr.encode(text)
        n = len(matrix) + 8
        img = Image.new("L", (n * 4, n * 4), 255)
        for y, row in enumerate(matrix):
            for x, dark in enumerate(row):
                if dark:
                    img.paste(0, ((x + 4) * 4, (y + 4) * 4, (x + 5) * 4, (y + 5) * 4))
        assert zxingcpp.read_barcodes(img)[0].text == text


def test_html_email_is_branded_with_button_and_plain_text_kept():
    html = email_templates.render("invoice", "Invoice INV-1 from Example", "Example sent you invoice INV-1.\nView or print it here: https://portal.example.test/invoices/1/print",
                                  business="Example Studio", accent="#0f766e")
    assert "View invoice" in html and "https://portal.example.test/invoices/1/print" in html and "#0f766e" in html
    assert "You have a new invoice" in html and "Example Studio" in html and "<script" not in html
    hostile = email_templates.render("test", "x", "<b>hi</b>", business="<i>Biz</i>")
    assert "<b>hi</b>" not in hostile and "&lt;b&gt;" in hostile


def test_document_template_studio_six_layouts_and_return_slip(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    gst_on(client)
    # All 6 layouts save cleanly via Brand Kit API
    for layout in ("modern", "classic", "bold", "minimal", "editorial", "compact"):
        saved = client.put("/api/brand", json={
            "business_name": "Northside Studio", "primary": "#2563eb", "layout": layout,
        })
        assert saved.status_code == 200, saved.text
        assert saved.json()["layout"] == layout

    invoice = paid_invoice(client, world)
    # Live ?layout= override + Light/Dark viewer toggle + layout picker on invoice print
    for layout in ("minimal", "editorial", "compact"):
        page = client.get(f"/invoices/{invoice['id']}/print", params={"layout": layout})
        assert page.status_code == 200
        assert "data-layout-pick" in page.text and "data-viewer-theme" in page.text
        assert f'value="{layout}" selected' in page.text

    # Dedicated Return & Restock Slip works even while return is still requested
    as_family(client)
    req = client.post("/api/refunds/request", json={
        "invoice_id": invoice["id"], "kind": "return", "reason": "product_return",
        "items_returned": "1x Workbook (unopened)", "note": "Duplicate copy",
    })
    assert req.status_code == 200, req.text
    rid = req.json()["id"]
    family_slip = client.get(f"/returns/{rid}/print", params={"layout": "editorial"})
    assert family_slip.status_code == 200
    assert "Return &amp; restock slip" in family_slip.text and "Workbook" in family_slip.text
    assert "Checked by" in family_slip.text and 'value="editorial" selected' in family_slip.text

    as_owner(client, world)
    owner_slip = client.get(f"/returns/{rid}/print", params={"layout": "compact"})
    assert owner_slip.status_code == 200 and "max-width: 400px" in owner_slip.text
