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
