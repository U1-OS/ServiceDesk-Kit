"""Tests for Master Fintech OS additions:
- Grounded AI Business Copilot (profit, overdue, expenses, cashflow, tax, navigation, human-in-the-loop draft invoice)
- Real Command Centre Analytics Overview (/api/analytics/overview)
- Fixed Assets & Straight-Line Depreciation (double-entry journal)
- Accounting Period Lock Date enforcement
- Purchase Orders -> 1-click Supplier Bill conversion
- Smart Automation Centre (toggle & run)
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_booking import make_client  # noqa: E402,F401
from test_portal import build_world  # noqa: E402
from test_best_in_class import as_owner  # noqa: E402


def test_copilot_grounded_queries_and_approval_gate(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)

    for q, expected_intent in [
        ("How much profit did I make this month?", "profit"),
        ("Find all overdue invoices", "overdue"),
        ("Compare this month's expenses with last month", "expenses"),
        ("Forecast my 30-day cash flow", "cashflow"),
        ("Explain my GST and tax liabilities", "tax"),
        ("Open accounting", "navigate"),
    ]:
        r = client.post("/api/copilot/ask", json={"question": q})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == expected_intent
        assert body["answer"]

    # Draft invoice must return an approval action and NOT auto-create an invoice
    before = len(client.get("/api/invoices").json()["invoices"])
    draft = client.post("/api/copilot/ask", json={"question": "Prepare an invoice for $250"})
    assert draft.status_code == 200, draft.text
    dbody = draft.json()
    assert dbody["intent"] == "draft_invoice"
    assert any(a["type"] == "approve_draft_invoice" for a in dbody["actions"])
    after = len(client.get("/api/invoices").json()["invoices"])
    assert after == before


def test_analytics_overview_returns_real_series(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)

    r = client.get("/api/analytics/overview")
    assert r.status_code == 200, r.text
    data = r.json()
    assert len(data["months"]) == 6
    assert "kpis" in data
    assert "net_profit_cents" in data["kpis"]
    assert "forecast_30d_net_cents" in data["kpis"]


def test_fixed_assets_lock_date_purchase_orders_and_automations(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)

    # 1. Fixed Asset + Straight-Line Depreciation
    fa = client.post(
        "/api/accounting/fixed-assets",
        json={
            "name": "Studio Laptop Pro",
            "category": "IT Equipment",
            "purchase_date": "2026-04-01",
            "cost_cents": 360000,
            "salvage_cents": 0,
            "useful_life_months": 36,
        },
    )
    assert fa.status_code == 201, fa.text
    asset = fa.json()
    assert asset["monthly_depreciation_cents"] == 10000

    dep = client.post(f"/api/accounting/fixed-assets/{asset['id']}/depreciate")
    assert dep.status_code == 200, dep.text
    dep_body = dep.json()
    assert dep_body["depreciated_cents"] == 10000
    assert dep_body["asset"]["net_book_value_cents"] == 350000

    # 2. Accounting Period Lock Date blocks backdated entries
    lock = client.put("/api/accounting/lock-date", json={"lock_date": "2026-03-31"})
    assert lock.status_code == 200, lock.text
    blocked = client.post(
        "/api/accounting/fixed-assets",
        json={
            "name": "Locked Asset",
            "purchase_date": "2026-03-15",
            "cost_cents": 100000,
            "useful_life_months": 12,
        },
    )
    assert blocked.status_code == 400
    assert "locked" in blocked.text.lower()

    # Unlock period
    unlock = client.put("/api/accounting/lock-date", json={"lock_date": ""})
    assert unlock.status_code == 200

    # 3. Purchase Order -> 1-click Convert to Supplier Bill
    po = client.post(
        "/api/accounting/purchase-orders",
        json={
            "supplier": "Acme Office Supplies",
            "issue_date": "2026-04-05",
            "expected_date": "2026-04-12",
            "amount_cents": 45000,
            "notes": "Quarterly paper and toner",
        },
    )
    assert po.status_code == 201, po.text
    po_id = po.json()["id"]
    conv = client.post(f"/api/accounting/purchase-orders/{po_id}/convert")
    assert conv.status_code == 200, conv.text
    assert conv.json()["purchase_order"]["status"] == "billed"
    assert conv.json()["bill_id"] > 0

    # 4. Smart Automation Centre
    adv = client.get("/api/accounting/advanced")
    assert adv.status_code == 200, adv.text
    rules = adv.json()["automations"]
    assert len(rules) >= 4
    rule_id = rules[0]["id"]
    tog = client.put(f"/api/accounting/automations/{rule_id}", json={"enabled": False})
    assert tog.status_code == 200 and tog.json()["enabled"] == 0
    ran = client.post(f"/api/accounting/automations/{rule_id}/run")
    assert ran.status_code == 200
    assert ran.json()["rule"]["run_count"] == 1


def test_v10_cash_accrual_csv_yearend_accountant_loyalty_and_signature(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)

    # 1. Cash vs Accrual analytics & CSV export
    cash_r = client.get("/api/analytics/overview?basis=cash")
    acc_r = client.get("/api/analytics/overview?basis=accrual")
    assert cash_r.status_code == 200 and cash_r.json()["basis"] == "cash"
    assert acc_r.status_code == 200 and acc_r.json()["basis"] == "accrual"
    csv_r = client.get("/api/analytics/export.csv?basis=accrual")
    assert csv_r.status_code == 200
    assert "Month,Basis,Revenue,Expenses,Net Profit" in csv_r.text

    # 2. Financial Year-End Closing Wizard
    ye = client.post("/api/accounting/year-end-close", json={"close_date": "2026-06-30", "fy_label": "FY 2025-26"})
    assert ye.status_code == 200, ye.text
    assert ye.json()["lock_date"] == "2026-06-30"
    # Unlock so subsequent tests can post freely
    assert client.put("/api/accounting/lock-date", json={"lock_date": ""}).status_code == 200

    # 3. External Accountant Read-Only Access (grant -> read pack -> revoke -> 403)
    inv = client.post(
        "/api/accounting/accountant-access",
        json={"accountant_name": "Jane CPA", "firm_name": "Harbour Tax", "email": "jane@harbourtax.test", "expires_days": 14},
    )
    assert inv.status_code == 201, inv.text
    token = inv.json()["access_token"]
    access_id = inv.json()["id"]
    pack = client.get(f"/api/accounting/accountant-pack?token={token}")
    assert pack.status_code == 200, pack.text
    assert pack.json()["read_only"] is True
    assert pack.json()["accountant"]["email"] == "jane@harbourtax.test"
    rev = client.delete(f"/api/accounting/accountant-access/{access_id}")
    assert rev.status_code == 200
    assert client.get(f"/api/accounting/accountant-pack?token={token}").status_code == 403

    # 4. Customer Loyalty & Points Program
    adv = client.get("/api/accounting/advanced").json()
    fam_id = adv["loyalty"]["balances"][0]["family_id"]
    aw = client.post("/api/loyalty/award", json={"family_id": fam_id, "points_delta": 150, "reason": "Welcome bonus"})
    assert aw.status_code == 201 and aw.json()["new_balance"] == 150
    red = client.post("/api/loyalty/award", json={"family_id": fam_id, "points_delta": -50, "reason": "Booking discount"})
    assert red.status_code == 201 and red.json()["new_balance"] == 100
    over = client.post("/api/loyalty/award", json={"family_id": fam_id, "points_delta": -200, "reason": "Too much"})
    assert over.status_code == 400

    # 5. Digital Signature Pad on Quotes
    q = client.post(
        "/api/accounting/quotes",
        json={"family_id": fam_id, "title": "Term 3 Package", "description": "10 sessions", "amount_cents": 32000, "valid_until": "2026-12-31"},
    )
    assert q.status_code == 201, q.text
    qid = q.json()["id"]
    fake_png = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    sig = client.post(f"/api/accounting/quotes/{qid}/sign", json={"signer_name": "Alex Client", "signature_data": fake_png})
    assert sig.status_code == 200, sig.text
    assert sig.json()["status"] == "accepted"


def test_v11_copilot_skills_health_scenarios_automation_history_booking_invoice_and_perf(make_client):
    import time

    client = make_client()
    world = build_world(client)
    as_owner(client, world)

    # Seed expenses to exercise Duplicate Detector + Anomaly Detector
    for amt, sup in [(2500, "Coffee Co"), (2500, "Coffee Co"), (3000, "Office Mart"), (180000, "Server Hardware Inc")]:
        r = client.post(
            "/api/expenses",
            json={"spent_on": "2026-04-10", "supplier": sup, "category": "supplies", "amount_cents": amt, "includes_tax": True},
        )
        assert r.status_code in (200, 201), r.text

    # 1. V11 Copilot skills
    dup = client.post("/api/copilot/ask", json={"question": "Check for duplicate transactions"}).json()
    assert dup["intent"] == "duplicates" and "Coffee Co" in dup["answer"]

    anom = client.post("/api/copilot/ask", json={"question": "Flag unusual expenses"}).json()
    assert anom["intent"] == "anomalies" and "Server Hardware Inc" in anom["answer"]

    rec = client.post("/api/copilot/ask", json={"question": "Suggest bank reconciliation matches"}).json()
    assert rec["intent"] == "reconcile"

    ins = client.post("/api/copilot/ask", json={"question": "Give me cost-saving insights"}).json()
    assert ins["intent"] == "insights"

    # 2. V11 Analytics: Health Score, Cash-Flow Scenarios, Action Queue, Timestamp
    ov = client.get("/api/analytics/overview").json()
    assert "as_of" in ov
    assert 0 <= ov["health"]["score"] <= 100
    assert len(ov["health"]["breakdown"]) == 4
    assert set(ov["scenarios"].keys()) == {"conservative", "base", "growth"}
    assert isinstance(ov["action_queue"], list)

    # 3. Automation Execution History
    adv = client.get("/api/accounting/advanced").json()
    rid = adv["automations"][0]["id"]
    run_r = client.post(f"/api/accounting/automations/{rid}/run")
    assert run_r.status_code == 200 and run_r.json()["duration_ms"] >= 1
    hist = client.get("/api/accounting/automations/history").json()
    assert len(hist["runs"]) >= 1 and hist["runs"][0]["status"] == "ok"

    # 4. Connected Workflow: Booking -> Draft Invoice (and duplicate prevention 409)
    assert client.post("/api/bookings/999999/invoice", json={"amount_cents": 5000}).status_code == 404
    open_times = client.get("/api/open-times").json().get("times", [])
    if open_times:
        slot = open_times[0]
        occ = slot.get("occurrence_date") or slot.get("date")
        if occ:
            b_res = client.post(
                "/api/bookings",
                json={"class_id": slot["class_id"], "occurrence_date": occ, "participant_id": world.get("participant_id")},
            )
            if b_res.status_code in (200, 201):
                bid = b_res.json().get("id") or b_res.json().get("booking", {}).get("id")
                if bid:
                    conv1 = client.post(f"/api/bookings/{bid}/invoice", json={"amount_cents": 8500})
                    assert conv1.status_code == 201, conv1.text
                    conv2 = client.post(f"/api/bookings/{bid}/invoice", json={"amount_cents": 8500})
                    assert conv2.status_code == 409

    # 5. Performance Benchmark: all core endpoints under 300ms
    for path in ("/api/dashboard", "/api/analytics/overview", "/api/accounting/overview", "/api/accounting/advanced"):
        t0 = time.perf_counter()
        resp = client.get(path)
        ms = (time.perf_counter() - t0) * 1000
        assert resp.status_code == 200
        assert ms < 300, f"{path} took {ms:.1f}ms (target <300ms)"
