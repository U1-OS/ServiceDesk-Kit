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

    # Confirm only current session remains
    ov2 = client.get("/api/security/overview").json()
    assert len(ov2["sessions"]) == 1
    assert ov2["sessions"][0]["current"] is True
