"""Tests for Owner Money (Treasury: deposits, withdrawals, tax reserve, transfers, Accountant Pack)
and the Security Center (health score, active device sessions, sign-out-others)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_booking import make_client  # noqa: E402,F401
from test_portal import build_world  # noqa: E402
from test_best_in_class import as_owner, gst_on  # noqa: E402


def test_owner_money_treasury_lifecycle_and_accountant_pack(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    gst_on(client)

    # 1. Record an owner deposit (capital in)
    dep = client.post(
        "/api/treasury",
        json={
            "occurred_on": "2026-03-01",
            "kind": "deposit",
            "amount_cents": 500000,
            "account_name": "Business Operating",
            "method": "bank",
            "reference": "Startup float",
            "note": "Initial capital",
        },
    )
    assert dep.status_code == 201, dep.text
    dep_id = dep.json()["id"]

    # 2. Record an owner withdrawal (drawing) and a tax reserve transfer
    wd = client.post(
        "/api/treasury",
        json={
            "occurred_on": "2026-03-10",
            "kind": "withdrawal",
            "amount_cents": 120000,
            "account_name": "Business Operating",
            "method": "bank",
            "reference": "Owner draw",
        },
    )
    assert wd.status_code == 201, wd.text
    wd_id = wd.json()["id"]

    tr = client.post(
        "/api/treasury",
        json={
            "occurred_on": "2026-03-12",
            "kind": "tax_reserve",
            "amount_cents": 40000,
            "account_name": "Tax Savings",
            "method": "bank",
            "reference": "Q1 GST reserve",
        },
    )
    assert tr.status_code == 201, tr.text

    # 3. Verify overview calculations
    ov = client.get("/api/treasury")
    assert ov.status_code == 200
    body = ov.json()
    assert body["summary"]["deposits_cents"] == 500000
    assert body["summary"]["withdrawals_cents"] == 120000
    assert body["summary"]["tax_reserved_cents"] == 40000
    assert body["can_withdraw"] is True
    assert len(body["transactions"]) == 3

    # 4. Printable receipt voucher, CSV export, and Accountant Pack HTML
    rcpt = client.get(f"/api/treasury/{wd_id}/receipt")
    assert rcpt.status_code == 200
    assert "Owner Withdrawal" in rcpt.text
    assert "Owner draw" in rcpt.text

    csv_res = client.get("/api/treasury/csv")
    assert csv_res.status_code == 200
    assert "Startup float" in csv_res.text
    assert "-1200.00" in csv_res.text

    pack = client.get("/reports/accountant-pack/print?start=2026-03-01&end=2026-03-31")
    assert pack.status_code == 200
    assert "Accountant Financial Pack" in pack.text
    assert "Owner Deposits" in pack.text

    # 5. Soft-void the deposit and verify totals update cleanly
    vd = client.delete(f"/api/treasury/{dep_id}")
    assert vd.status_code == 200
    assert vd.json()["voided_at"] is not None
    ov2 = client.get("/api/treasury").json()
    assert ov2["summary"]["deposits_cents"] == 0


def test_security_center_overview_and_session_revocation(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)

    # Create a second session for the same owner by clearing cookies and signing in again
    client.cookies.clear()
    as_owner(client, world)

    ov = client.get("/api/security/overview")
    assert ov.status_code == 200, ov.text
    data = ov.json()
    assert 0 <= data["score"] <= 100
    assert len(data["sessions"]) >= 2
    assert any(s["current"] for s in data["sessions"])
    assert any(not s["current"] for s in data["sessions"])

    # Revoke all other devices
    rev = client.post("/api/security/sessions/revoke-others", json={})
    assert rev.status_code == 200, rev.text
    assert rev.json()["revoked"] >= 1


def test_linked_bank_payouts_and_auto_payslip_cycles(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)

    # 1. Link owner business bank account with $10,000 opening balance
    bk = client.put(
        "/api/treasury/bank",
        json={
            "bank_name": "Commonwealth Bank",
            "account_label": "Business Operating",
            "account_holder": "Northside Studio Pty Ltd",
            "routing_code": "062-000",
            "account_number": "10459988",
            "opening_balance_cents": 1000000,
        },
    )
    assert bk.status_code == 200, bk.text
    assert bk.json()["account_number_masked"] == "•••• 9988"

    # 2. Pay a staff member directly from the linked business account
    staff_id = world["staff"]
    po = client.post(
        "/api/treasury/payout",
        json={
            "occurred_on": "2026-03-15",
            "payout_type": "staff_pay",
            "recipient_user_id": staff_id,
            "recipient_name": "",
            "amount_cents": 85000,
            "method": "bank",
            "reference": "Fortnight 6 wages",
        },
    )
    assert po.status_code == 201, po.text
    pid = po.json()["id"]

    ov = client.get("/api/treasury").json()
    assert ov["bank_account"]["bank_name"] == "Commonwealth Bank"
    assert ov["summary"]["opening_balance_cents"] == 1000000
    assert ov["summary"]["payouts_cents"] == 85000
    assert len(ov["payouts"]) == 1

    # 3. Printable payout remittance receipt
    rcpt = client.get(f"/api/treasury/payouts/{pid}/receipt")
    assert rcpt.status_code == 200
    assert "Staff Payroll Payout" in rcpt.text
    assert "•••• 9988" in rcpt.text

    # 4. Configure weekly/fortnightly/monthly auto-payslips
    for cycle in ("weekly", "monthly", "fortnightly"):
        ps = client.put(
            "/api/payroll/settings",
            json={"pay_cycle": cycle, "auto_generate": True, "super_rate_pct": 11.5, "standard_day_hours": 7.6},
        )
        assert ps.status_code == 200, ps.text
        assert ps.json()["pay_cycle"] == cycle

    ts = client.get("/api/timesheets")
    assert ts.status_code == 200, ts.text
    body = ts.json()
    assert body["period"]["cycle"] == "fortnightly"
    assert len(body["payslips"]) >= 1

    slip_html = client.get(f"/api/payroll/payslip/{staff_id}/print")
    assert slip_html.status_code == 200
    assert "EMPLOYEE PAYSLIP (Fortnightly)" in slip_html.text
    assert "Annual Leave (Paid)" in slip_html.text

    # 5. Full Accounting Suite: COA, Bills to Pay (+ Pay from Bank), Recurring Invoices, Balance Sheet PDF
    ov_acct = client.get("/api/accounting/overview")
    assert ov_acct.status_code == 200, ov_acct.text
    assert len(ov_acct.json()["coa"]) >= 16

    coa_new = client.post(
        "/api/accounting/coa",
        json={"code": "6450", "name": "Insurance", "acct_type": "expense", "tax_default": "Taxable"},
    )
    assert coa_new.status_code == 201, coa_new.text

    bill = client.post(
        "/api/accounting/bills",
        json={
            "supplier_name": "Studio Power Co",
            "bill_number": "PWR-882",
            "account_code": "6100",
            "issue_date": "2026-03-01",
            "due_date": "2026-03-15",
            "amount_cents": 24500,
        },
    )
    assert bill.status_code == 201, bill.text
    bid = bill.json()["id"]

    paid_bill = client.post(f"/api/accounting/bills/{bid}/pay", json={"method": "payid", "reference": "PayID utilities"})
    assert paid_bill.status_code == 200, paid_bill.text
    assert paid_bill.json()["status"] == "paid"
    assert paid_bill.json()["payout_id"] is not None

    rec = client.post(
        "/api/accounting/recurring",
        json={
            "family_id": world["family"],
            "description": "Monthly Retainer",
            "amount_cents": 19900,
            "cadence": "monthly",
            "next_run_date": "2026-01-01",
            "auto_issue": True,
        },
    )
    assert rec.status_code == 201, rec.text

    ran = client.post("/api/accounting/recurring/run-due", json={})
    assert ran.status_code == 200, ran.text
    assert ran.json()["generated"] >= 1

    stmt = client.get("/api/accounting/statements/print")
    assert stmt.status_code == 200
    assert "Balance Sheet" in stmt.text
    assert "Aged Receivables" in stmt.text

    tb = client.get("/api/accounting/trial-balance.csv")
    assert tb.status_code == 200
    assert "Business Bank Account" in tb.text

    rem = client.post("/api/accounting/send-overdue-reminders", json={})
    assert rem.status_code == 200
    assert "queued" in rem.json()

    # 6. Double-Entry Journal, Inventory, Projects, Auto Tax Vault & Universal Search
    jrn = client.post(
        "/api/accounting/journals",
        json={
            "entry_date": "2026-03-16",
            "reference": "JRN-001",
            "memo": "Equipment depreciation",
            "lines": [
                {"account_code": "6900", "debit_cents": 15000, "credit_cents": 0, "description": "Depreciation"},
                {"account_code": "1000", "debit_cents": 0, "credit_cents": 15000, "description": "Cash offset"},
            ],
        },
    )
    assert jrn.status_code == 201, jrn.text

    inv_it = client.post(
        "/api/accounting/inventory",
        json={"sku": "KIT-01", "name": "Starter Pack", "cost_cents": 2000, "sell_cents": 5000, "qty_on_hand": 12, "reorder_level": 5},
    )
    assert inv_it.status_code == 201, inv_it.text
    assert inv_it.json()["margin_pct"] == 60.0
    adj = client.post(f"/api/accounting/inventory/{inv_it.json()['id']}/adjust", json={"delta": -2})
    assert adj.status_code == 200 and adj.json()["qty_on_hand"] == 10

    prj = client.post(
        "/api/accounting/projects",
        json={"code": "PRJ-01", "name": "Q1 Expansion", "client_name": "Internal", "revenue_cents": 250000, "cost_cents": 90000},
    )
    assert prj.status_code == 201 and prj.json()["profit_cents"] == 160000

    tv = client.post("/api/accounting/auto-tax-vault", json={})
    assert tv.status_code == 200 and "transferred_cents" in tv.json()

    srch = client.get("/api/accounting/search?q=Starter")
    assert srch.status_code == 200
    assert any(r["kind"] == "inventory" for r in srch.json()["results"])

    amount_hits = client.get("/api/accounting/search", params={"q": "$50.00"}).json()["results"]
    assert any(r["kind"] == "inventory" and r["id"] == inv_it.json()["id"] for r in amount_hits)
    for query in ("1e999", "Infinity"):
        assert client.get("/api/accounting/search", params={"q": query}).status_code == 200

    # 7. Bank Rules, Stripe/Square Fee Split, Receipt Scan, Quotes -> Invoice, Multi-Entity, ABA Export
    br = client.post("/api/accounting/bank-rules", json={"match_text": "OPENAI", "account_code": "6200", "category": "software"})
    assert br.status_code == 201, br.text
    assert client.post("/api/accounting/bank-rules/apply", json={}).status_code == 200

    fs = client.post("/api/accounting/fee-split", json={"provider": "Stripe", "gross_cents": 100000, "net_cents": 97050})
    assert fs.status_code == 201 and fs.json()["fee_cents"] == 2950

    sc = client.post("/api/accounting/scan-bill", json={"raw_text": "OpenAI Cloud\nInvoice #INV-909\nDate: 2026-03-10\nGST $10.00\nTotal $110.00"})
    assert sc.status_code == 200
    assert sc.json()["amount_cents"] == 11000
    assert sc.json()["account_code"] == "6200"

    qt = client.post("/api/accounting/quotes", json={"family_id": world["family"], "title": "Full Studio Fitout", "amount_cents": 450000})
    assert qt.status_code == 201, qt.text
    conv = client.post(f"/api/accounting/quotes/{qt.json()['id']}/convert", json={})
    assert conv.status_code == 200 and conv.json()["invoice_number"]

    ent = client.post("/api/accounting/entities", json={"name": "Sydney Branch", "location": "Sydney", "tax_number": "12 345 678 901"})
    assert ent.status_code == 201
    act = client.post(f"/api/accounting/entities/{ent.json()['id']}/activate", json={})
    assert act.status_code == 200 and act.json()["is_default"] == 1

    aba = client.get("/api/accounting/batch-pay.aba")
    assert aba.status_code == 200
    assert aba.text.startswith("0") and "\r\n7999-999" in aba.text

    # 8. Universal Configuration Center (14 global jurisdictions, 5 industries, portable JSON export)
    ug = client.get("/api/universal-config")
    assert ug.status_code == 200 and len(ug.json()["countries"]) >= 14
    up = client.put("/api/universal-config", json={"country": "GB", "industry": "agency" if False else "clinic"})
    assert up.status_code == 200
    assert up.json()["active"]["currency"] == "GBP"
    assert up.json()["active"]["tax_label"] == "VAT"
    assert up.json()["active"]["industry"] == "clinic"
    ex = client.get("/api/universal-config/export")
    assert ex.status_code == 200 and "servicedesk-kit-universal-config-v1" in ex.text

    # Confirm only current session remains
    ov2 = client.get("/api/security/overview").json()
    assert len(ov2["sessions"]) == 1
    assert ov2["sessions"][0]["current"] is True
