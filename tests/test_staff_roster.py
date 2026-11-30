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

    # 3. Update worker profile (including custom Staff ID and hire start_date for tenure tracking)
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
            "employee_code": "STF-0042",
            "start_date": "2024-06-15",
        },
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["job_title"] == "Head Coach"
    assert upd.json()["phone"] == "0412 999 888"
    assert upd.json()["employee_code"] == "STF-0042"
    assert upd.json()["start_date"] == "2024-06-15"
    assert upd.json()["tenure_days"] > 365
    assert "yr" in upd.json()["tenure_label"]
    w = upd.json()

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

    # 6. Upload and download a worker resume (PDF)
    pdf_bytes = b"%PDF-1.4\n1 0 obj <<>> endobj\ntrailer <<>>\n%%EOF\n"
    up_res = client.put(
        f"/api/staff/{w['id']}/resume",
        content=pdf_bytes,
        headers={"Content-Type": "application/pdf", "X-Filename": "Taylor_Nguyen_CV.pdf"},
    )
    assert up_res.status_code == 200, up_res.text
    assert up_res.json()["resume_name"] == "Taylor_Nguyen_CV.pdf"

    dl_res = client.get(f"/api/staff/{w['id']}/resume")
    assert dl_res.status_code == 200
    assert dl_res.content == pdf_bytes

    after_list = client.get("/api/staff").json()["workers"]
    taylor = next(x for x in after_list if x["id"] == w["id"])
    assert taylor["has_resume"] is True
    assert taylor["resume_name"] == "Taylor_Nguyen_CV.pdf"

    # 7. Security overview includes the all-users 2FA check
    sec = client.get("/api/security/overview")
    assert sec.status_code == 200, sec.text
    check_ids = {c["id"] for c in sec.json()["checks"]}
    assert "all_mfa" in check_ids

    # 8. Staff privacy rule: coworkers only see name, photo, job title, EMP code & direct message
    from test_portal import login
    client.cookies.clear()
    login(client, "staff@example.test", "StaffPortal!26")

    staff_view = client.get("/api/staff")
    assert staff_view.status_code == 200, staff_view.text
    staff_workers = staff_view.json()["workers"]
    self_card = next(x for x in staff_workers if x["is_self"])
    coworker_card = next(x for x in staff_workers if x["id"] == w["id"])
    assert self_card["email"] == "staff@example.test"
    assert coworker_card["is_self"] is False
    assert coworker_card["first_name"] == "Taylor"
    assert coworker_card["employee_code"] == w["employee_code"]
    assert coworker_card["email"] == ""
    assert coworker_card["phone"] == ""
    assert coworker_card["date_of_birth"] == ""
    assert coworker_card["emergency_contact"] == ""
    assert coworker_card["hourly_rate_cents"] == 0
    assert coworker_card["has_resume"] is False

    # Staff cannot download another staff member's resume
    forbidden_resume = client.get(f"/api/staff/{w['id']}/resume")
    assert forbidden_resume.status_code == 403

    # Only owners can view staff pay rates, earnings, payslips, or payroll CSV
    assert staff_view.json()["can_view_pay"] is False
    assert self_card["hourly_rate_cents"] == 0
    ts_staff = client.get("/api/timesheets")
    assert ts_staff.status_code == 200
    assert ts_staff.json()["can_view_pay"] is False
    assert ts_staff.json()["summary"]["total_pay_cents"] == 0
    assert client.get(f"/api/payroll/payslip/{world['staff']}/print").status_code == 403
    assert client.get("/api/timesheets/csv").status_code == 403
