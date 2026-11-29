"""Automatic payment reminders on a schedule: before, on and after the due date (up to five stages).

Xero and Square both cap at five stages; Xero still makes you press Send, so here the background tick sends them.
Reminders stop the moment the balance is zero, skip paused invoices, and never back-fill: when several stages are
due at once (say, reminders were just switched on) only the latest one goes out and the earlier ones are logged
as skipped.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

DEFAULT = {"enabled": False, "stages": [{"days": -3, "note": ""}, {"days": 1, "note": ""}, {"days": 7, "note": ""}, {"days": 14, "note": ""}]}
OPEN = {"unpaid", "partial", "overdue"}


def read(stored: dict) -> dict:
    try:
        value = json.loads(stored.get("reminder_schedule") or "")
    except ValueError:
        value = None
    if not isinstance(value, dict):
        return json.loads(json.dumps(DEFAULT))
    stages = sorted(({"days": int(s.get("days", 0)), "note": str(s.get("note", ""))[:400]} for s in value.get("stages", [])
                     if isinstance(s, dict)), key=lambda s: s["days"])[:5]
    return {"enabled": bool(value.get("enabled")), "stages": stages}


def due_stage(schedule: dict, due_on: date, today: date, sent: set[int]) -> tuple[int | None, list[int]]:
    """Index of the stage to send today (or None), plus earlier unsent stages to mark as skipped."""
    ready = [i for i, stage in enumerate(schedule["stages"]) if today >= due_on + timedelta(days=stage["days"]) and i not in sent]
    if not ready:
        return None, []
    latest = ready[-1]
    return latest, [i for i in ready if i != latest]


def kind_for(days: int) -> str:
    return "invoice_overdue" if days > 0 else "invoice_reminder"
