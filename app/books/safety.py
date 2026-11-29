"""Workplace Incident Reports, First Aid / Injury Reports (with detailed white-label printable A4 forms),
and Saved Service & Product Catalog for 1-click invoicing.
"""
from __future__ import annotations

from datetime import date
from html import escape

from ..db import audit
from ..errors import PortalError
from ..security import now_iso

REPORT_KINDS = ("incident", "first_aid")
SEVERITIES = ("low", "medium", "high", "critical")
STATUSES = ("open", "reviewed", "closed")


def _next_number(conn, kind: str) -> str:
    prefix = "FA-" if kind == "first_aid" else "INC-"
    row = conn.execute("SELECT COUNT(*) AS n FROM safety_reports WHERE kind=?", (kind,)).fetchone()
    seq = int(row["n"] or 0) + 1
    while True:
        cand = f"{prefix}{seq:04d}"
        if not conn.execute("SELECT 1 FROM safety_reports WHERE report_number=?", (cand,)).fetchone():
            return cand
        seq += 1


def create_report(conn, data: dict, *, actor_id: int) -> dict:
    kind = data.get("kind", "incident")
    if kind not in REPORT_KINDS:
        raise PortalError(400, "Invalid report type.")
    severity = data.get("severity", "low")
    if severity not in SEVERITIES:
        severity = "low"
    try:
        date.fromisoformat(data["occurred_on"])
    except (KeyError, ValueError) as exc:
        raise PortalError(400, "Invalid date.") from exc
    number = _next_number(conn, kind)
    created = now_iso()
    rid = conn.execute(
        """INSERT INTO safety_reports(
             report_number, kind, occurred_on, occurred_time, location, severity,
             person_name, person_role, person_contact, emergency_contact,
             category, body_part, description, action_taken, supplies_used,
             first_aider, witnesses, outcome, notified_party, preventive_action,
             status, created_by, created_at
           ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            number,
            kind,
            data["occurred_on"],
            (data.get("occurred_time") or "")[:16],
            (data.get("location") or "")[:160],
            severity,
            (data.get("person_name") or "")[:120],
            (data.get("person_role") or "client")[:40],
            (data.get("person_contact") or "")[:160],
            (data.get("emergency_contact") or "")[:160],
            (data.get("category") or "")[:80],
            (data.get("body_part") or "")[:120],
            (data.get("description") or "")[:2000],
            (data.get("action_taken") or "")[:2000],
            (data.get("supplies_used") or "")[:400],
            (data.get("first_aider") or "")[:120],
            (data.get("witnesses") or "")[:400],
            (data.get("outcome") or "resolved")[:60],
            (data.get("notified_party") or "")[:200],
            (data.get("preventive_action") or "")[:1000],
            "open",
            actor_id,
            created,
        ),
    ).lastrowid
    audit(conn, actor_id, f"safety_{kind}_create", "safety_report", rid, f"{number} {severity}")
    row = conn.execute("SELECT * FROM safety_reports WHERE id=?", (rid,)).fetchone()
    return dict(row)


def list_reports(conn, *, kind: str = "") -> list[dict]:
    if kind in REPORT_KINDS:
        rows = conn.execute(
            "SELECT r.*, u.first_name AS reporter_first_name, u.last_name AS reporter_last_name "
            "FROM safety_reports r LEFT JOIN users u ON u.id=r.created_by "
            "WHERE r.kind=? ORDER BY r.occurred_on DESC, r.id DESC",
            (kind,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT r.*, u.first_name AS reporter_first_name, u.last_name AS reporter_last_name "
            "FROM safety_reports r LEFT JOIN users u ON u.id=r.created_by "
            "ORDER BY r.occurred_on DESC, r.id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def set_status(conn, report_id: int, status: str, *, actor_id: int) -> dict:
    if status not in STATUSES:
        raise PortalError(400, "Invalid status.")
    row = conn.execute("SELECT * FROM safety_reports WHERE id=?", (report_id,)).fetchone()
    if not row:
        raise PortalError(404, "Report not found.")
    conn.execute("UPDATE safety_reports SET status=? WHERE id=?", (status, report_id))
    audit(conn, actor_id, "safety_report_status", "safety_report", report_id, status)
    return dict(conn.execute("SELECT * FROM safety_reports WHERE id=?", (report_id,)).fetchone())


def _box(checked: bool, label: str) -> str:
    mark = "&#9745;" if checked else "&#9744;"
    return f'<span class="chk">{mark} {escape(label)}</span>'


def report_html(report: dict | None, *, kind: str, brand: dict, tax_cfg: dict) -> str:
    """Detailed white-label A4 printable Incident Report or First Aid / Injury Report.
    Works both for recorded reports and blank clipboard templates (report=None).
    """
    r = report or {}
    is_fa = kind == "first_aid"
    biz = escape(brand.get("business_name") or tax_cfg.get("legal_name") or "Business")
    abn = escape(tax_cfg.get("business_number") or "")
    abn_lbl = escape(tax_cfg.get("business_number_label") or "ABN")
    contact = brand.get("contact") or {}
    addr = escape(tax_cfg.get("business_address") or contact.get("address") or "")
    comm = " · ".join(x for x in (contact.get("phone"), contact.get("email")) if x)
    accent = escape(brand.get("accent") or brand.get("colours", {}).get("blue") or ("#0f766e" if is_fa else "#b45309"))
    logo = brand.get("logo") or ""
    logo_html = f'<img src="{escape(logo)}" alt="" style="height:44px;max-width:170px;object-fit:contain;margin-bottom:6px;">' if logo else ""

    title = "FIRST AID &amp; INJURY REPORT" if is_fa else "WORKPLACE &amp; CLIENT INCIDENT REPORT"
    ref_num = escape(r.get("report_number") or ("FA-____" if is_fa else "INC-____"))
    sev = (r.get("severity") or "").lower()
    sev_boxes = " ".join(_box(sev == s, s.title()) for s in SEVERITIES)
    val = lambda k: escape(str(r.get(k) or "")) or "&nbsp;"

    if is_fa:
        inj_types = ["Cut / Laceration", "Bruise / Contusion", "Sprain / Strain", "Burn", "Fracture", "Head / Concussion", "Allergic Reaction", "Other"]
        cat_val = (r.get("category") or "").lower()
        cat_grid = " ".join(_box(t.lower() in cat_val and bool(cat_val), t) for t in inj_types)
        outcomes = [("returned", "Returned to activity"), ("sent_home", "Sent home"), ("gp", "Referred to GP"), ("ambulance", "Ambulance called"), ("hospital", "Transported to hospital")]
        out_val = (r.get("outcome") or "").lower()
        out_grid = " ".join(_box(out_val == k, lbl) for k, lbl in outcomes)
        body_sections = f"""
        <h2>1. Injured Person &amp; Emergency Contact</h2>
        <div class="grid-2">
          <div class="cell"><label>Full Name</label><div class="val">{val('person_name')}</div></div>
          <div class="cell"><label>Role (Client / Staff / Visitor)</label><div class="val">{val('person_role')}</div></div>
          <div class="cell"><label>Phone / Email</label><div class="val">{val('person_contact')}</div></div>
          <div class="cell"><label>Emergency Contact (Name &amp; Phone)</label><div class="val">{val('emergency_contact')}</div></div>
        </div>

        <h2>2. Injury Details</h2>
        <div class="grid-3">
          <div class="cell"><label>Date of Injury</label><div class="val">{val('occurred_on')}</div></div>
          <div class="cell"><label>Time</label><div class="val">{val('occurred_time')}</div></div>
          <div class="cell"><label>Exact Location</label><div class="val">{val('location')}</div></div>
        </div>
        <div class="cell" style="margin-top:8px"><label>Severity</label><div class="chk-row">{sev_boxes}</div></div>
        <div class="cell" style="margin-top:8px"><label>Injury Type</label><div class="chk-row">{cat_grid}</div></div>
        <div class="cell" style="margin-top:8px"><label>Affected Body Area</label><div class="val">{val('body_part')}</div></div>
        <div class="cell" style="margin-top:8px"><label>How the Injury Occurred</label><div class="val tall">{val('description')}</div></div>

        <h2>3. First Aid Treatment Administered</h2>
        <div class="cell"><label>Treatment Provided &amp; Observations</label><div class="val tall">{val('action_taken')}</div></div>
        <div class="grid-2" style="margin-top:8px">
          <div class="cell"><label>First Aid Supplies Used</label><div class="val">{val('supplies_used')}</div></div>
          <div class="cell"><label>Attending First Aider &amp; Qualification</label><div class="val">{val('first_aider')}</div></div>
        </div>

        <h2>4. Outcome &amp; Notifications</h2>
        <div class="cell"><label>Outcome / Referral</label><div class="chk-row">{out_grid}</div></div>
        <div class="grid-2" style="margin-top:8px">
          <div class="cell"><label>Parent / Guardian / Next-of-Kin Notified</label><div class="val">{val('notified_party')}</div></div>
          <div class="cell"><label>Witnesses</label><div class="val">{val('witnesses')}</div></div>
        </div>
        <div class="cell" style="margin-top:8px"><label>Preventive / Follow-Up Action</label><div class="val">{val('preventive_action')}</div></div>

        <h2>5. Sign-Off &amp; Compliance Record</h2>
        <div class="sig-grid">
          <div class="sig"><span>Injured Person / Guardian Signature</span><small>Date: ____ / ____ / ______</small></div>
          <div class="sig"><span>First Aider Signature</span><small>Date: ____ / ____ / ______</small></div>
          <div class="sig"><span>Manager / Supervisor Review</span><small>Date: ____ / ____ / ______</small></div>
        </div>"""
    else:
        inc_cats = ["Safety Hazard", "Near Miss", "Property Damage", "Security", "Client Complaint", "Equipment Fault", "Other"]
        cat_val = (r.get("category") or "").lower()
        cat_grid = " ".join(_box(t.lower() in cat_val and bool(cat_val), t) for t in inc_cats)
        outcomes = [("resolved", "Resolved on site"), ("investigating", "Under investigation"), ("escalated", "Escalated to management"), ("external", "Regulator / Insurer notified")]
        out_val = (r.get("outcome") or "").lower()
        out_grid = " ".join(_box(out_val == k, lbl) for k, lbl in outcomes)
        body_sections = f"""
        <h2>1. Incident Overview</h2>
        <div class="grid-3">
          <div class="cell"><label>Date of Incident</label><div class="val">{val('occurred_on')}</div></div>
          <div class="cell"><label>Time</label><div class="val">{val('occurred_time')}</div></div>
          <div class="cell"><label>Exact Location / Area</label><div class="val">{val('location')}</div></div>
        </div>
        <div class="cell" style="margin-top:8px"><label>Severity Level</label><div class="chk-row">{sev_boxes}</div></div>
        <div class="cell" style="margin-top:8px"><label>Incident Category</label><div class="chk-row">{cat_grid}</div></div>

        <h2>2. People Involved &amp; Witnesses</h2>
        <div class="grid-2">
          <div class="cell"><label>Primary Person Involved</label><div class="val">{val('person_name')}</div></div>
          <div class="cell"><label>Role (Client / Staff / Visitor)</label><div class="val">{val('person_role')}</div></div>
          <div class="cell"><label>Contact Details</label><div class="val">{val('person_contact')}</div></div>
          <div class="cell"><label>Witnesses (Names &amp; Contact)</label><div class="val">{val('witnesses')}</div></div>
        </div>

        <h2>3. Detailed Description &amp; Immediate Action</h2>
        <div class="cell"><label>What Happened (Factual Sequence of Events)</label><div class="val tall">{val('description')}</div></div>
        <div class="cell" style="margin-top:8px"><label>Immediate Actions Taken to Make Area Safe</label><div class="val tall">{val('action_taken')}</div></div>

        <h2>4. Root Cause, Preventive Actions &amp; Notifications</h2>
        <div class="cell"><label>Corrective &amp; Preventive Actions</label><div class="val tall">{val('preventive_action')}</div></div>
        <div class="grid-2" style="margin-top:8px">
          <div class="cell"><label>Outcome / Status</label><div class="chk-row">{out_grid}</div></div>
          <div class="cell"><label>Parties Notified (Management / Insurer / WHS)</label><div class="val">{val('notified_party')}</div></div>
        </div>

        <h2>5. Sign-Off &amp; Governance</h2>
        <div class="sig-grid">
          <div class="sig"><span>Reported By (Name &amp; Signature)</span><small>Date: ____ / ____ / ______</small></div>
          <div class="sig"><span>Manager / Owner Review Signature</span><small>Date: ____ / ____ / ______</small></div>
          <div class="sig"><span>Follow-Up Verified By</span><small>Date: ____ / ____ / ______</small></div>
        </div>"""

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{title} {ref_num} — {biz}</title>
<style>
  @page{{size:A4;margin:14mm}}
  body{{margin:0;padding:24px;background:#f8fafc;color:#0f172a;font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;font-size:12.5px;line-height:1.45}}
  .bar{{max-width:820px;margin:0 auto 12px;display:flex;justify-content:flex-end;gap:8px}}
  .btn{{padding:8px 14px;border-radius:8px;border:1px solid #cbd5e1;background:#fff;color:#0f172a;font-weight:600;font-size:12.5px;cursor:pointer}}
  .sheet{{max-width:820px;margin:0 auto;background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:28px 32px;box-shadow:0 4px 20px rgba(15,23,42,.06)}}
  .top{{display:flex;justify-content:space-between;align-items:flex-start;gap:20px;padding-bottom:14px;border-bottom:3px solid {accent}}}
  .top h1{{margin:0;font-size:18px;letter-spacing:-.02em}}.muted{{color:#64748b;font-size:11.5px;margin:2px 0 0}}
  .doc-title{{text-align:right}}.doc-title strong{{display:block;font-size:15px;letter-spacing:.03em;color:{accent}}}
  .conf{{display:inline-block;margin-top:6px;padding:2px 8px;border-radius:999px;background:#fef2f2;color:#b91c1c;font-size:10.5px;font-weight:700;letter-spacing:.05em;text-transform:uppercase}}
  h2{{font-size:12.5px;text-transform:uppercase;letter-spacing:.05em;color:{accent};margin:16px 0 8px;padding-bottom:4px;border-bottom:1px solid #e2e8f0}}
  .grid-2{{display:grid;grid-template-columns:1fr 1fr;gap:8px}}
  .grid-3{{display:grid;grid-template-columns:1fr 1fr 1.4fr;gap:8px}}
  .cell{{border:1px solid #cbd5e1;border-radius:6px;padding:6px 9px;background:#fff}}
  .cell label{{display:block;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;color:#64748b;margin-bottom:3px}}
  .val{{font-size:12.5px;color:#0f172a;min-height:18px;white-space:pre-wrap}}.val.tall{{min-height:54px}}
  .chk-row{{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px}}.chk{{white-space:nowrap}}
  .sig-grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:8px}}
  .sig{{border:1px solid #cbd5e1;border-radius:6px;padding:26px 10px 8px;display:flex;flex-direction:column;gap:4px}}
  .sig span{{border-top:1px solid #94a3b8;padding-top:4px;font-size:11px;font-weight:600;color:#334155}}.sig small{{font-size:10.5px;color:#64748b}}
  .foot{{margin-top:18px;padding-top:10px;border-top:1px solid #e2e8f0;display:flex;justify-content:space-between;font-size:10.5px;color:#64748b}}
  @media print{{body{{background:#fff;padding:0}}.bar{{display:none}}.sheet{{border:0;box-shadow:none;padding:0;max-width:none}}}}
</style></head><body>
<div class="bar"><button class="btn" onclick="window.print()">Print / Save PDF</button></div>
<article class="sheet">
  <header class="top">
    <div>{logo_html}<h1>{biz}</h1>{f'<p class="muted">{abn_lbl}: {abn}</p>' if abn else ''}{f'<p class="muted">{addr}</p>' if addr else ''}{f'<p class="muted">{escape(comm)}</p>' if comm else ''}</div>
    <div class="doc-title"><strong>{title}</strong><p class="muted">Record #: {ref_num}</p><span class="conf">Confidential WHS Record</span></div>
  </header>
  {body_sections}
  <footer class="foot"><span>{biz} · Official Compliance &amp; Safety Record</span><span>Generated {escape(now_iso()[:10])}</span></footer>
</article></body></html>"""


# ---------- Saved Service & Product Catalog ----------
def list_catalog(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT id, name, sku, description, unit_cents, taxable FROM catalog_items WHERE active=1 ORDER BY name, id"
    ).fetchall()
    return [dict(r) for r in rows]


def create_catalog_item(conn, data: dict, *, actor_id: int) -> dict:
    name = (data.get("name") or "").strip()[:120]
    if not name:
        raise PortalError(400, "Item name is required.")
    unit = int(data.get("unit_cents") or 0)
    if unit < 0:
        raise PortalError(400, "Price must be zero or more.")
    iid = conn.execute(
        "INSERT INTO catalog_items(name, sku, description, unit_cents, taxable, active, created_by, created_at) "
        "VALUES(?,?,?,?,?,1,?,?)",
        (name, (data.get("sku") or "").strip()[:40], (data.get("description") or "").strip()[:300],
         unit, 1 if data.get("taxable", True) else 0, actor_id, now_iso()),
    ).lastrowid
    audit(conn, actor_id, "catalog_create", "catalog_item", iid, name)
    return dict(conn.execute("SELECT id, name, sku, description, unit_cents, taxable FROM catalog_items WHERE id=?", (iid,)).fetchone())


def archive_catalog_item(conn, item_id: int, *, actor_id: int) -> dict:
    row = conn.execute("SELECT id, name FROM catalog_items WHERE id=? AND active=1", (item_id,)).fetchone()
    if not row:
        raise PortalError(404, "Catalog item not found.")
    conn.execute("UPDATE catalog_items SET active=0 WHERE id=?", (item_id,))
    audit(conn, actor_id, "catalog_archive", "catalog_item", item_id, row["name"])
    return {"id": item_id, "archived": True}
