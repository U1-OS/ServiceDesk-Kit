"""Tests for Worker Profiles (auto-assigned EMP-XXXX codes, DOB, phone, email, job title),
Staff Leave / Sick requests, and enriched Weekly Roster API."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_booking import make_client  # noqa: E402,F401
from test_portal import build_world  # noqa: E402
from test_best_in_class import as_owner  # noqa: E402


def test_worker_profiles_auto_emp_codes_and_leave_workflow(make_client):
    client = make_client()
    world = build_world(client)
    as_owner(client, world)

    # 1. Existing staff automatically get unique EMP-XXXX codes
    initial = client.get("/api/staff")
    assert initial.status_code == 200, initial.text
    workers = initial.json()["workers"]
    assert len(workers) >= 1
    assert all(w["employee_code"].startswith("EMP-") for w in workers)
    assert len({w["employee_code"] for w in workers}) == len(workers)

    # 2. Create a new worker with DOB, phone, email, job title -> auto-assigned EMP code
    created = client.post(
        "/api/staff",
        json={
            "first_name": "Taylor",
            "last_name": "Nguyen",
            "email": "taylor.worker@example.com",
            "phone": "0412 345 678",
            "date_of_birth": "1996-08-14",
            "job_title": "Lead Instructor",
            "emergency_contact": "Minh Nguyen 0499 000 111",
            "role": "staff",
            "hourly_rate_cents": 4200,
        },
    )
    assert created.status_code == 201, created.text
    w = created.json()
    assert w["employee_code"].startswith("EMP-")
    assert w["date_of_birth"] == "1996-08-14"
    assert w["phone"] == "0412 345 678"
    assert w["job_title"] == "Lead Instructor"

    # 3. Update worker profile
    upd = client.put(
        f"/api/staff/{w['id']}",
        json={
            "first_name": "Taylor",
            "last_name": "Nguyen",
            "email": "taylor.worker@example.com",
            "phone": "0412 999 888",
            "date_of_birth": "1996-08-14",
            "job_title": "Head Coach",
            "emergency_contact": "Minh Nguyen 0499 000 111",
            "hourly_rate_cents": 4500,
        },
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["job_title"] == "Head Coach"
    assert upd.json()["phone"] == "0412 999 888"

    # 4. Submit a sick leave request and approve/check in roster feed
    lv = client.post(
        "/api/leave",
        json={
            "staff_id": w["id"],
            "leave_type": "sick",
            "start_date": "2026-12-01",
            "end_date": "2026-12-02",
            "reason": "Flu recovery",
        },
    )
    assert lv.status_code == 201, lv.text
    lv_data = lv.json()
    assert lv_data["employee_code"] == w["employee_code"]
    assert lv_data["leave_type"] == "sick"

    # 5. Enriched /api/roster includes worker employee_code and leave requests
    ros = client.get("/api/roster")
    assert ros.status_code == 200
    body = ros.json()
    assert any(s["employee_code"] == w["employee_code"] for s in body["staff"])
    assert any(r["id"] == lv_data["id"] for r in body["leave"])
