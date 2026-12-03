"""Security, RBAC, IDOR & Readiness Regression Suite for ServiceDesk Kit.

Tests every sensitive accounting, copilot, treasury, universal-config, and client
endpoint across unauthenticated, family (client), staff, manager, and owner roles.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_booking import make_client  # noqa: E402,F401
from test_portal import build_world, login  # noqa: E402
from test_best_in_class import as_owner, as_family, FAMILY, OTHER  # noqa: E402


SENSITIVE_GETS = [
    "/api/analytics/overview",
    "/api/analytics/export.csv",
    "/api/accounting/overview",
    "/api/accounting/advanced",
    "/api/accounting/automations/history",
    "/api/accounting/accountant-access",
    "/api/accounting/batch-pay.aba",
    "/api/universal-config",
    "/api/universal-config/export",
    "/api/loyalty",
    "/api/staff",
]


def test_health_and_ready_probes(make_client):
    client = make_client()
    h = client.get("/api/health")
    assert h.status_code == 200 and h.json()["status"] == "ok"
    r = client.get("/api/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"] == "ok"
    assert body["checks"]["schema"] == "ok"


def test_unauthenticated_blocked_on_all_sensitive_routes(make_client):
    client = make_client()
    build_world(client)
    client.cookies.clear()

    for path in SENSITIVE_GETS:
        resp = client.get(path)
        assert resp.status_code == 401, f"Expected 401 on GET {path}, got {resp.status_code}"

    for path, payload in [
        ("/api/copilot/ask", {"question": "How much profit?"}),
        ("/api/accounting/year-end-close", {"close_date": "2026-06-30", "fy_label": "FY26"}),
        ("/api/accounting/accountant-access", {"accountant_name": "X", "email": "x@x.test"}),
        ("/api/loyalty/award", {"family_id": 1, "points_delta": 10, "reason": "test"}),
    ]:
        resp = client.post(path, json=payload)
        assert resp.status_code == 401, f"Expected 401 on POST {path}, got {resp.status_code}"

    assert client.put("/api/accounting/lock-date", json={"lock_date": "2026-01-01"}).status_code == 401


def test_family_client_cannot_escalate_to_management_or_owner_routes(make_client):
    client = make_client()
    build_world(client)
    as_family(client, FAMILY)

    for path in SENSITIVE_GETS:
        resp = client.get(path)
        assert resp.status_code == 403, f"Family user should get 403 on GET {path}, got {resp.status_code}"

    assert client.post("/api/copilot/ask", json={"question": "profit"}).status_code == 403
    assert client.put("/api/accounting/lock-date", json={"lock_date": "2026-01-01"}).status_code == 403
    assert client.post("/api/accounting/year-end-close", json={"close_date": "2026-06-30", "fy_label": "FY26"}).status_code == 403
    assert client.post("/api/accounting/accountant-access", json={"accountant_name": "X", "email": "x@x.test"}).status_code == 403


def test_staff_and_manager_owner_only_boundaries(make_client):
    client = make_client()
    world = build_world(client)

    # Staff cannot reach accounting/copilot/owner routes
    client.cookies.clear()
    login(client, "staff@example.test", "StaffPortal!26")
    for path in ("/api/analytics/overview", "/api/accounting/overview", "/api/accounting/advanced", "/api/universal-config"):
        assert client.get(path).status_code == 403, f"Staff should get 403 on {path}"
    assert client.post("/api/copilot/ask", json={"question": "profit"}).status_code == 403

    # Manager can view accounting/copilot, but CANNOT run Owner-only controls
    client.cookies.clear()
    login(client, "manager@example.test", "ManagerPortal!26", world["manager_secret"])
    assert client.get("/api/analytics/overview").status_code == 200
    assert client.post("/api/copilot/ask", json={"question": "profit"}).status_code == 200
    assert client.put("/api/accounting/lock-date", json={"lock_date": "2026-01-01"}).status_code == 403
    assert client.post("/api/accounting/year-end-close", json={"close_date": "2026-06-30", "fy_label": "FY26"}).status_code == 403
    assert client.get("/api/accounting/accountant-access").status_code == 403
    assert client.get("/api/accounting/batch-pay.aba").status_code == 403
    assert client.get("/api/universal-config/export").status_code == 403


def test_accountant_readonly_token_security(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)

    # Missing or forged token rejected
    assert client.get("/api/accounting/accountant-pack").status_code == 401
    assert client.get("/api/accounting/accountant-pack?token=acct_forged_invalid_token").status_code == 403


def test_idor_family_cannot_read_other_family_invoices(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    invs = client.get("/api/invoices").json().get("invoices", [])

    # Sign in as OTHER family user and verify they cannot fetch FAMILY's invoices by ID
    as_family(client, OTHER)
    own = client.get("/api/invoices").json().get("invoices", [])
    own_ids = {i["id"] for i in own}
    for inv in invs:
        if inv["id"] not in own_ids:
            r = client.get(f"/api/invoices/{inv['id']}")
            assert r.status_code in (403, 404), f"IDOR leak on invoice {inv['id']}: {r.status_code}"
