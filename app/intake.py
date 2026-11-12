"""Intake forms and waivers. Field packs follow the business type chosen at setup."""
from __future__ import annotations

import json

from .errors import PortalError
from .security import now_iso

FIELD_TYPES = {"text", "textarea", "checkbox", "select", "date"}

PACKS: dict[str, dict] = {
    "general": {
        "title": "Before your first visit",
        "waiver_text": "I have read the booking and cancellation notes and I agree to follow them.",
        "fields": [
            {"key": "phone", "label": "Phone", "field_type": "text", "required": True},
            {"key": "emergency_contact", "label": "Emergency contact", "field_type": "text", "required": True},
            {"key": "goals", "label": "What do you want from your visits?", "field_type": "textarea", "required": False},
        ],
    },
    "tutoring": {
        "title": "Student details",
        "waiver_text": "I agree that the account holder may receive messages about these sessions.",
        "fields": [
            {"key": "guardian_name", "label": "Account holder", "field_type": "text", "required": True},
            {"key": "school_year", "label": "School year", "field_type": "text", "required": True},
            {"key": "subjects", "label": "Subjects", "field_type": "text", "required": True},
            {"key": "learning_notes", "label": "Anything the tutor should know", "field_type": "textarea", "required": False},
        ],
    },
    "music": {
        "title": "Student details",
        "waiver_text": "I agree to the lesson cancellation notes for this studio.",
        "fields": [
            {"key": "instrument", "label": "Instrument", "field_type": "text", "required": True},
            {"key": "experience", "label": "Experience so far", "field_type": "textarea", "required": False},
            {"key": "guardian_name", "label": "Account holder", "field_type": "text", "required": True},
        ],
    },
    "fitness": {
        "title": "Member details",
        "waiver_text": "I agree to follow the coach's instructions and to stop if I feel unwell.",
        "fields": [
            {"key": "emergency_contact", "label": "Emergency contact", "field_type": "text", "required": True},
            {"key": "health_notes", "label": "Anything you want the team to know", "field_type": "textarea", "required": False},
            {"key": "goals", "label": "What are you working toward?", "field_type": "textarea", "required": False},
        ],
    },
    "clinic": {
        "title": "Patient details",
        "waiver_text": "I agree that the notes I type here are for the practitioner to read before the appointment.",
        "fields": [
            {"key": "visit_reason", "label": "Reason for the visit", "field_type": "textarea", "required": True},
            {"key": "medicines", "label": "Medicines you want us to know about", "field_type": "textarea", "required": False},
            {"key": "emergency_contact", "label": "Emergency contact", "field_type": "text", "required": True},
        ],
    },
    "dance": {
        "title": "Student details",
        "waiver_text": "I agree to the class cancellation notes and to warm up before class.",
        "fields": [
            {"key": "style", "label": "Style you want to study", "field_type": "text", "required": True},
            {"key": "experience", "label": "Experience so far", "field_type": "textarea", "required": False},
            {"key": "emergency_contact", "label": "Emergency contact", "field_type": "text", "required": True},
        ],
    },
}


def business_type(conn) -> str:
    row = conn.execute("SELECT value FROM portal_settings WHERE key='business_type'").fetchone()
    value = row["value"] if row else "general"
    return value if value in PACKS else "general"


def install_defaults(conn, kind: str, *, required: bool) -> int | None:
    if kind not in PACKS:
        raise PortalError(400, "Unknown business type")
    existing = conn.execute("SELECT id FROM intake_templates WHERE business_type=?", (kind,)).fetchone()
    if existing:
        return existing["id"]
    pack = PACKS[kind]
    template_id = conn.execute(
        """INSERT INTO intake_templates(business_type,title,waiver_text,required_before_booking,active,created_at)
           VALUES(?,?,?,?,1,?)""",
        (kind, pack["title"], pack["waiver_text"], 1 if required else 0, now_iso()),
    ).lastrowid
    _replace_fields(conn, template_id, pack["fields"])
    return template_id


def _field_row(row: dict) -> dict:
    options = []
    if row["options_json"]:
        try:
            loaded = json.loads(row["options_json"])
            if isinstance(loaded, list):
                options = [str(item) for item in loaded]
        except json.JSONDecodeError:
            options = []
    return {
        "key": row["field_key"],
        "label": row["label"],
        "field_type": row["field_type"],
        "required": bool(row["required"]),
        "options": options,
        "sort_order": row["sort_order"],
    }


def active_template(conn, kind: str | None = None) -> dict | None:
    kind = kind or business_type(conn)
    row = conn.execute(
        "SELECT * FROM intake_templates WHERE business_type=? AND active=1 ORDER BY id DESC LIMIT 1",
        (kind,),
    ).fetchone()
    if not row:
        return None
    fields = conn.execute(
        "SELECT * FROM intake_fields WHERE template_id=? ORDER BY sort_order, id",
        (row["id"],),
    ).fetchall()
    return {
        "id": row["id"],
        "business_type": row["business_type"],
        "title": row["title"],
        "waiver_text": row["waiver_text"],
        "required_before_booking": bool(row["required_before_booking"]),
        "fields": [_field_row(field) for field in fields],
    }


def _replace_fields(conn, template_id: int, fields: list[dict]) -> None:
    conn.execute("DELETE FROM intake_fields WHERE template_id=?", (template_id,))
    seen = set()
    for index, field in enumerate(fields):
        key = str(field.get("key") or "").strip().lower()
        label = str(field.get("label") or "").strip()
        field_type = str(field.get("field_type") or "text")
        if not key.replace("_", "").isalnum() or not key[0].isalpha() or len(key) > 40:
            raise PortalError(400, "Field keys use short letters, numbers and underscores")
        if key in seen:
            raise PortalError(400, "Field keys must be unique")
        seen.add(key)
        if not label or len(label) > 80 or field_type not in FIELD_TYPES:
            raise PortalError(400, "Check the field label and type")
        options = field.get("options") or []
        if not isinstance(options, list) or any(not isinstance(item, str) or len(item) > 80 for item in options):
            raise PortalError(400, "Select options must be short text")
        if field_type == "select" and not options:
            raise PortalError(400, "A select field needs at least one option")
        conn.execute(
            """INSERT INTO intake_fields(template_id,field_key,label,field_type,required,options_json,sort_order)
               VALUES(?,?,?,?,?,?,?)""",
            (template_id, key, label, field_type, 1 if field.get("required") else 0, json.dumps(options), index),
        )


def save_template(conn, *, business_type_name: str, title: str, waiver_text: str, required: bool, fields: list[dict]) -> dict:
    if business_type_name not in PACKS:
        raise PortalError(400, "Unknown business type")
    if len(title) < 2 or len(title) > 120 or len(waiver_text) > 4000:
        raise PortalError(400, "Check the form title and waiver text")
    if len(fields) > 30:
        raise PortalError(400, "Use 30 fields or fewer")
    row = conn.execute(
        "SELECT id FROM intake_templates WHERE business_type=? AND active=1 ORDER BY id DESC LIMIT 1",
        (business_type_name,),
    ).fetchone()
    if row:
        template_id = row["id"]
        conn.execute(
            "UPDATE intake_templates SET title=?, waiver_text=?, required_before_booking=? WHERE id=?",
            (title, waiver_text, 1 if required else 0, template_id),
        )
    else:
        template_id = conn.execute(
            """INSERT INTO intake_templates(business_type,title,waiver_text,required_before_booking,active,created_at)
               VALUES(?,?,?,?,1,?)""",
            (business_type_name, title, waiver_text, 1 if required else 0, now_iso()),
        ).lastrowid
    _replace_fields(conn, template_id, fields)
    template = active_template(conn, business_type_name)
    if template is None:
        raise PortalError(500, "The intake form could not be saved")
    return template


def submission_for(conn, template_id: int, family_id: int, unseal) -> dict | None:
    row = conn.execute(
        "SELECT * FROM intake_submissions WHERE template_id=? AND family_id=?",
        (template_id, family_id),
    ).fetchone()
    if not row:
        return None
    try:
        answers = json.loads(unseal(row["answers"]) or "{}")
    except json.JSONDecodeError:
        answers = {}
    if not isinstance(answers, dict):
        answers = {}
    return {
        "id": row["id"],
        "family_id": row["family_id"],
        "participant_id": row["participant_id"],
        "answers": answers,
        "waiver_accepted": bool(row["waiver_accepted"]),
        "submitted_at": row["submitted_at"],
    }


def validate_answers(template: dict, answers: dict, waiver_accepted: bool) -> dict:
    if not isinstance(answers, dict):
        raise PortalError(400, "Answers must be a set of fields")
    if template["waiver_text"] and not waiver_accepted:
        raise PortalError(400, "Accept the waiver before continuing")
    cleaned = {}
    known = {field["key"] for field in template["fields"]}
    extra = set(answers) - known
    if extra:
        raise PortalError(400, "Unknown field on the intake form")
    for field in template["fields"]:
        raw = answers.get(field["key"])
        if field["field_type"] == "checkbox":
            checked = raw is True or raw == "true" or raw == "on"
            if field["required"] and not checked:
                raise PortalError(400, f"{field['label']} is required")
            cleaned[field["key"]] = checked
            continue
        text = "" if raw is None else str(raw).strip()
        if field["required"] and not text:
            raise PortalError(400, f"{field['label']} is required")
        if len(text) > 2000:
            raise PortalError(400, f"{field['label']} is too long")
        if field["field_type"] == "select" and text and text not in field["options"]:
            raise PortalError(400, f"{field['label']} is not one of the options")
        if field["field_type"] == "date" and text:
            from datetime import datetime
            try:
                datetime.strptime(text, "%Y-%m-%d")
            except ValueError as exc:
                raise PortalError(400, f"{field['label']} needs a real date") from exc
        cleaned[field["key"]] = text
    return cleaned


def store_submission(conn, *, template: dict, family_id: int, participant_id: int | None, answers: dict, waiver_accepted: bool, seal) -> dict:
    cleaned = validate_answers(template, answers, waiver_accepted)
    if participant_id is not None:
        person = conn.execute(
            "SELECT id FROM participants WHERE id=? AND family_id=? AND active=1",
            (participant_id, family_id),
        ).fetchone()
        if not person:
            raise PortalError(404, "Person not found")
    payload = seal(json.dumps(cleaned))
    existing = conn.execute(
        "SELECT id FROM intake_submissions WHERE template_id=? AND family_id=?",
        (template["id"], family_id),
    ).fetchone()
    if existing:
        conn.execute(
            """UPDATE intake_submissions
               SET participant_id=?, answers=?, waiver_accepted=?, submitted_at=?
               WHERE id=?""",
            (participant_id, payload, 1 if waiver_accepted else 0, now_iso(), existing["id"]),
        )
        submission_id = existing["id"]
    else:
        submission_id = conn.execute(
            """INSERT INTO intake_submissions(template_id,family_id,participant_id,answers,waiver_accepted,submitted_at)
               VALUES(?,?,?,?,?,?)""",
            (template["id"], family_id, participant_id, payload, 1 if waiver_accepted else 0, now_iso()),
        ).lastrowid
    return {"id": submission_id, "submitted": True}


def require_intake(conn, family_id: int) -> None:
    template = active_template(conn)
    if not template or not template["required_before_booking"]:
        return
    done = conn.execute(
        "SELECT id FROM intake_submissions WHERE template_id=? AND family_id=?",
        (template["id"], family_id),
    ).fetchone()
    if not done:
        raise PortalError(409, "Complete the intake form before booking.")


def list_submissions(conn, unseal, family_ids: set[int] | None = None) -> list[dict]:
    rows = conn.execute(
        """SELECT s.*, u.email, u.first_name, u.last_name, t.title
           FROM intake_submissions s
           JOIN users u ON u.id=s.family_id
           JOIN intake_templates t ON t.id=s.template_id
           ORDER BY s.id DESC"""
    ).fetchall()
    items = []
    for row in rows:
        if family_ids is not None and row["family_id"] not in family_ids:
            continue
        try:
            answers = json.loads(unseal(row["answers"]) or "{}")
        except json.JSONDecodeError:
            answers = {}
        items.append({
            "id": row["id"],
            "family_id": row["family_id"],
            "email": row["email"],
            "name": f"{row['first_name']} {row['last_name']}".strip(),
            "title": row["title"],
            "participant_id": row["participant_id"],
            "answers": answers if isinstance(answers, dict) else {},
            "waiver_accepted": bool(row["waiver_accepted"]),
            "submitted_at": row["submitted_at"],
        })
    return items
