"""Tests for Incident Reports, First Aid / Injury Reports (with white-label printable A4 forms),
and Saved Service & Product Catalog for 1-click invoicing."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_booking import make_client  # noqa: E402,F401
from test_portal import build_world  # noqa: E402
from test_best_in_class import as_owner, gst_on  # noqa: E402


def test_incident_and_first_aid_reports_and_printable_templates(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)
    gst_on(client)

    # 1. Create an Incident Report
    inc = client.post(
        "/api/safety-reports",
        json={
            "kind": "incident",
            "occurred_on": "2026-03-15",
            "occurred_time": "14:20",
            "location": "Main Studio Floor",
            "severity": "medium",
            "person_name": "Alex Chen",
            "person_role": "client",
            "category": "Near Miss",
            "description": "Loose mat corner near entrance caused a stumble.",
            "action_taken": "Taped down mat edge and placed warning cone.",
            "preventive_action": "Replace mat with non-slip bevelled mat.",
        },
    )
    assert inc.status_code == 201, inc.text
    inc_data = inc.json()
    assert inc_data["report_number"].startswith("INC-")

    # 2. Create a First Aid / Injury Report
    fa = client.post(
        "/api/safety-reports",
        json={
            "kind": "first_aid",
            "occurred_on": "2026-03-16",
            "occurred_time": "10:05",
            "location": "Training Room B",
            "severity": "low",
            "person_name": "Sam Taylor",
            "person_role": "client",
            "emergency_contact": "Jordan Taylor 0400 111 222",
            "category": "Sprain / Strain",
            "body_part": "Left ankle",
            "description": "Rolled ankle during warm-up.",
            "action_taken": "Applied ice pack and compression bandage.",
            "supplies_used": "Instant ice pack, crepe bandage",
            "first_aider": "Rowan Blake (HLTAID011)",
            "outcome": "sent_home",
            "notified_party": "Emergency contact called at 10:15",
        },
    )
    assert fa.status_code == 201, fa.text
    fa_data = fa.json()
    assert fa_data["report_number"].startswith("FA-")

    # 3. Print filled First Aid report + blank Incident & First Aid templates
    printed = client.get(f"/api/safety-reports/{fa_data['id']}/print")
    assert printed.status_code == 200
    assert "FIRST AID" in printed.text
    assert "Sam Taylor" in printed.text
    assert "Left ankle" in printed.text

    blank_inc = client.get("/api/safety-reports/blank/incident/print")
    assert blank_inc.status_code == 200
    assert "INCIDENT REPORT" in blank_inc.text

    blank_fa = client.get("/api/safety-reports/blank/first_aid/print")
    assert blank_fa.status_code == 200
    assert "FIRST AID" in blank_fa.text

    # 4. Close the incident report
    closed = client.post(f"/api/safety-reports/{inc_data['id']}/status", json={"status": "closed"})
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"


def test_saved_service_catalog_crud(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)

    made = client.post(
        "/api/catalog",
        json={
            "name": "60-min Private Consultation",
            "sku": "CONS-60",
            "description": "1-on-1 strategy session",
            "unit_cents": 15000,
            "taxable": True,
        },
    )
    assert made.status_code == 201, made.text
    item_id = made.json()["id"]

    listed = client.get("/api/catalog").json()["items"]
    assert any(it["id"] == item_id and it["unit_cents"] == 15000 for it in listed)

    arch = client.delete(f"/api/catalog/{item_id}")
    assert arch.status_code == 200
    assert arch.json()["archived"] is True
    assert not any(it["id"] == item_id for it in client.get("/api/catalog").json()["items"])
