"""V13 Comprehensive Accounting, Evidence Timeline, Exception Centre, Security & Copilot Tests."""
from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.security import csv_safe_cell, resolve_client_ip  # noqa: E402
from test_booking import make_client  # noqa: E402,F401
from test_best_in_class import FAMILY, as_family, as_owner  # noqa: E402
from test_portal import build_world, login  # noqa: E402


def test_trusted_proxy_ip_and_correlation_headers(make_client):
    assert resolve_client_ip("203.0.113.5", "198.51.100.1", "") == "203.0.113.5"
    assert resolve_client_ip("203.0.113.5", "198.51.100.1", "10.0.0.0/8") == "203.0.113.5"
    assert resolve_client_ip("10.0.0.4", "198.51.100.1, 10.0.0.4", "10.0.0.0/8") == "198.51.100.1"
    assert csv_safe_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert csv_safe_cell("-42.50") == "-42.50"

    client = make_client()
    r1 = client.get("/api/health", headers={"X-Request-ID": "req-abc-123"})
    assert r1.status_code == 200 and r1.headers.get("X-Request-ID") == "req-abc-123"
    r2 = client.get("/api/health", headers={"X-Request-ID": "bad\nheader"})
    assert r2.status_code == 200 and r2.headers.get("X-Request-ID") and "\n" not in r2.headers["X-Request-ID"]


def test_idempotency_key_and_invoice_duplicate(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    fid = client.get("/api/accounting/overview").json()["clients"][0]["id"]

    payload = {"family_id": fid, "description": "Consulting retainer", "amount_cents": 12500}
    r1 = client.post("/api/invoices", json=payload, headers={"Idempotency-Key": "inv-key-0001"})
    r2 = client.post("/api/invoices", json=payload, headers={"Idempotency-Key": "inv-key-0001"})
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]
    assert r2.headers.get("Idempotent-Replayed") == "true"

    conflict = client.post(
        "/api/invoices",
        json={"family_id": fid, "description": "Different amount", "amount_cents": 99900},
        headers={"Idempotency-Key": "inv-key-0001"},
    )
    assert conflict.status_code == 409

    # Duplicate invoice into clean draft
    dup = client.post(f"/api/invoices/{r1.json()['id']}/duplicate")
    assert dup.status_code == 201
    assert dup.json()["id"] != r1.json()["id"]
    assert dup.json()["status"] == "draft"
    assert dup.json()["total_cents"] == r1.json()["total_cents"]


def test_bill_approval_recurring_bills_reversing_journal_and_opening_balances(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)

    # Bill requiring explicit approval
    b = client.post(
        "/api/accounting/bills",
        json={
            "supplier_name": "Origin Power",
            "bill_number": "EL-100",
            "account_code": "6100",
            "issue_date": "2026-12-01",
            "due_date": "2026-12-15",
            "amount_cents": 15400,
            "approval_status": "pending_approval",
        },
    )
    assert b.status_code == 201
    bid = b.json()["id"]
    assert client.post(f"/api/accounting/bills/{bid}/pay", json={"method": "bank"}).status_code == 409
    assert client.post(f"/api/accounting/bills/{bid}/approve").status_code == 200
    assert client.post(f"/api/accounting/bills/{bid}/pay", json={"method": "bank"}).status_code == 200

    # Recurring bill run-due
    rb = client.post(
        "/api/accounting/recurring-bills",
        json={"supplier_name": "Cloud Host", "amount_cents": 4900, "cadence": "monthly", "next_run_date": "2020-01-01"},
    )
    assert rb.status_code == 201
    due_res = client.post("/api/accounting/recurring-bills/run-due")
    assert due_res.status_code == 200 and due_res.json()["generated"] >= 1

    # Opening balances
    assert client.post(
        "/api/accounting/opening-balances",
        json={"as_of_date": "2026-07-01", "lines": [{"account_code": "1000", "debit_cents": 50000, "credit_cents": 0}, {"account_code": "3000", "debit_cents": 0, "credit_cents": 10000}]},
    ).status_code == 400
    ob = client.post(
        "/api/accounting/opening-balances",
        json={
            "as_of_date": "2026-07-01",
            "lines": [
                {"account_code": "1000", "debit_cents": 50000, "credit_cents": 0, "description": "Opening bank"},
                {"account_code": "3000", "debit_cents": 0, "credit_cents": 50000, "description": "Opening equity"},
            ],
        },
    )
    assert ob.status_code == 201
    assert client.get("/api/accounting/opening-balances").json()["latest"]["as_of_date"] == "2026-07-01"

    # Reverse manual journal cleanly and prevent double-reversal
    je = client.post(
        "/api/accounting/journals",
        json={
            "entry_date": "2026-12-01",
            "reference": "ADJ-1",
            "memo": "Accrual test",
            "lines": [
                {"account_code": "6200", "debit_cents": 2500, "credit_cents": 0},
                {"account_code": "1000", "debit_cents": 0, "credit_cents": 2500},
            ],
        },
    )
    assert je.status_code == 201
    jid = je.json()["id"]
    rev = client.post(f"/api/accounting/journals/{jid}/reverse", json={"reason": "Entered in error"})
    assert rev.status_code == 201
    assert rev.json()["reverses_entry_id"] == jid
    assert client.post(f"/api/accounting/journals/{jid}/reverse", json={"reason": "Retry"}).status_code == 409


def test_evidence_timeline_exception_centre_split_settlement_and_copilot_rollback(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    fid = client.get("/api/accounting/overview").json()["clients"][0]["id"]

    # Create + approve invoice for $100.00
    inv = client.post("/api/invoices", json={"family_id": fid, "description": "Session fee", "amount_cents": 10000}).json()
    app_inv = client.post(f"/api/invoices/{inv['id']}/approve").json()

    # Import bank CSV with a $97.50 net settlement line + a duplicate pair
    csv_body = "\n".join([
        "Date,Description,Amount",
        f"2026-12-05,STRIPE PAYOUT {app_inv['number']},97.50",
        "2026-12-05,Office Supplies Co,-32.00",
        "2026-12-05,Office Supplies Co,-32.00",
    ])
    imp = client.post("/api/bank/import?filename=dec.csv", content=csv_body.encode("utf-8"))
    assert imp.status_code == 200 and imp.json()["added"] == 3

    excs = client.get("/api/accounting/exceptions").json()
    cats = {e["category"] for e in excs["exceptions"]}
    assert "duplicate_bank_line" in cats
    assert "fee_adjusted_settlement" in cats

    # Resolve one exception
    dup_exc = next(e for e in excs["exceptions"] if e["category"] == "duplicate_bank_line")
    res = client.post(
        f"/api/accounting/exceptions/{dup_exc['key']}/resolve",
        json={"status": "resolved", "resolution_note": "Confirmed bank CSV duplicate"},
    )
    assert res.status_code == 200 and res.json()["status"] == "resolved"

    # Perform fee-adjusted split settlement on $97.50 line -> $2.50 fee + $100 invoice paid
    lines = client.get("/api/bank/lines?status=open").json()["lines"]
    payout_line = next(l for l in lines if l["amount_cents"] == 9750)
    settled = client.post(
        f"/api/bank/lines/{payout_line['id']}/settlement",
        json={"invoice_id": inv["id"], "fee_cents": 250, "provider": "Stripe"},
    )
    assert settled.status_code == 200 and settled.json()["fee_cents"] == 250

    ev = client.get(f"/api/accounting/evidence/invoice/{inv['id']}").json()
    assert ev["invoice"]["payment_status"] == "paid"
    assert ev["fees_cents"] == 250
    assert len(ev["bank_transactions"]) == 1
    assert len(ev["audit_history"]) >= 1

    # Copilot evidence, refusal, proposal, approval & rollback
    refused = client.post("/api/copilot/ask", json={"question": "Predict stock price tomorrow"}).json()
    assert refused["intent"] == "refused" and refused["explanation"]

    prop = client.post("/api/copilot/ask", json={"question": "Prepare an invoice for $180"}).json()
    assert prop["intent"] == "draft_invoice"
    assert "sql_citations" in prop and "assumptions" in prop and "records_used" in prop
    action_id = prop["proposed_action"]["id"]

    approved = client.post(f"/api/copilot/actions/{action_id}/approve").json()
    assert approved["status"] == "approved"
    created_inv_id = approved["result"]["entity_id"]
    assert client.get(f"/api/invoices/{created_inv_id}").json()["status"] == "draft"

    rolled = client.post(f"/api/copilot/actions/{action_id}/rollback").json()
    assert rolled["status"] == "rolled_back"
    assert client.get(f"/api/invoices/{created_inv_id}").json()["payment_status"] == "void"


def test_staff_rates_backups_verify_export_sanitization_and_pagination(make_client, tmp_path, monkeypatch):
    monkeypatch.setenv("KIT_BACKUP_DIR", str(tmp_path))
    client = make_client()
    world = build_world(client)
    as_owner(client, world)

    # Historical rate history (owner only)
    workers = client.get("/api/staff").json()["workers"]
    sid = workers[0]["id"]
    r_add = client.post(
        f"/api/staff/{sid}/rates",
        json={"effective_from": "2025-01-01", "hourly_rate_cents": 5200, "super_rate_pct": 11.5, "note": "Award increase"},
    )
    assert r_add.status_code == 201
    assert len(client.get(f"/api/staff/{sid}/rates").json()["rates"]) >= 1

    # CSV export strips accountant token_hash & sanitizes formulas
    client.post("/api/accounting/accountant-access", json={"accountant_name": "=HYPERLINK()", "email": "acct@example.test"})
    zbytes = client.get("/api/export/csv").content
    with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
        acct_csv = zf.read("accountant_access.csv").decode("utf-8")
        assert "token_hash" not in acct_csv.splitlines()[0]
        assert "'=HYPERLINK()" in acct_csv

    # Backup run & verify + audit pagination
    bk_run = client.post("/api/backups/run")
    assert bk_run.status_code == 200
    bk_ver = client.post("/api/backups/verify")
    assert bk_ver.status_code == 200 and bk_ver.json()["verified"] is True

    aud = client.get("/api/audit?page=1&page_size=5").json()
    assert len(aud["events"]) <= 5 and aud["total"] >= len(aud["events"])

    # RBAC check: family user cannot reach evidence, exceptions, rate history, or backup verify
    as_family(client, FAMILY)
    assert client.get("/api/accounting/exceptions").status_code == 403
    assert client.get(f"/api/staff/{sid}/rates").status_code == 403
    assert client.post("/api/backups/verify").status_code == 403
