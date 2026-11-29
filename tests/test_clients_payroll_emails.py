"""Tests for clickable Client Profiles (GET/PUT), Location-stamped Time Clock + Payroll Payslips,
and Business Email Inbox/Outbox."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_booking import make_client  # noqa: E402,F401
from test_portal import build_world  # noqa: E402
from test_best_in_class import as_owner  # noqa: E402


def test_client_profile_detail_and_update(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)

    pid = world["participant"]
    detail = client.get(f"/api/participants/{pid}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["participant"]["id"] == pid

    upd = client.put(
        f"/api/participants/{pid}",
        json={
            "first_name": "Updated",
            "last_name": "Client",
            "level": "VIP",
            "care_alert": "Prefers morning slots",
            "email": "updated.client@example.com",
            "phone": "0400 777 888",
        },
    )
    assert upd.status_code == 200, upd.text
    after = client.get(f"/api/participants/{pid}").json()["participant"]
    assert after["first_name"] == "Updated"
    assert after["level"] == "VIP"
    assert after["care_alert"] == "Prefers morning slots"
    assert after["account_email"] == "updated.client@example.com"


def test_time_clock_location_payroll_payslip_and_business_emails(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)

    # Set owner hourly rate via staff profile
    me = client.get("/api/staff").json()["workers"][0]
    client.put(
        f"/api/staff/{me['id']}",
        json={
            "first_name": me["first_name"],
            "last_name": me["last_name"],
            "email": me["email"],
            "phone": me["phone"],
            "date_of_birth": "",
            "job_title": "Owner",
            "emergency_contact": "",
            "hourly_rate_cents": 6000,
        },
    )

    # Clock in & out with location stamp
    ci = client.post("/api/clock", json={"action": "in", "location": "Northside Studio Main"})
    assert ci.status_code == 200, ci.text
    co = client.post("/api/clock", json={"action": "out", "location": "Northside Studio Main"})
    assert co.status_code == 200, co.text

    ts = client.get("/api/timesheets")
    assert ts.status_code == 200
    assert len(ts.json()["entries"]) >= 1
    assert ts.json()["entries"][0]["clock_in_location"] == "Northside Studio Main"

    csv_res = client.get("/api/timesheets/csv")
    assert csv_res.status_code == 200
    assert "Northside Studio Main" in csv_res.text

    slip = client.get(f"/api/payroll/payslip/{me['id']}/print")
    assert slip.status_code == 200
    assert "EMPLOYEE PAYSLIP" in slip.text

    # Send & list business emails
    sent = client.post(
        "/api/business-emails",
        json={"to_address": "vip@example.com", "subject": "Welcome to Northside", "body": "Looking forward to seeing you!"},
    )
    assert sent.status_code == 201, sent.text
    box = client.get("/api/business-emails")
    assert box.status_code == 200
    assert any(m["subject"] == "Welcome to Northside" for m in box.json()["sent"])
