"""Quotes (estimates) with optional extras that the client ticks, signs and accepts online, then one click to an invoice."""
from __future__ import annotations

from datetime import date, timedelta

from .. import invoicing
from .. import tax as tax_service
from ..errors import PortalError
from ..i18n import t
from ..payments import reject_card_material
from ..security import now_iso
from . import signatures


def _lines(payload: list[dict]) -> list[dict]:
    cleaned = invoicing._clean_lines(payload)
    for line, raw in zip(cleaned, payload):
        line["optional"] = 1 if raw.get("optional") else 0
        line["selected"] = 0 if line["optional"] and not raw.get("selected", False) else 1
    if not any(not line["optional"] for line in cleaned):
        raise PortalError(400, t("demand.quote.needsCore"))
    return cleaned


def _totals(lines: list[dict], cfg: dict) -> dict:
    chosen = [line for line in lines if line["selected"]]
    return tax_service.totals(chosen, registered=cfg["tax_registered"], rate_bp=cfg["tax_rate_bp"], inclusive=cfg["prices_include_tax"])


def create(conn, *, family_id: int, title: str, notes: str, valid_days: int, lines: list[dict], actor_id: int, cfg: dict, today: date) -> dict:
    family = conn.execute("SELECT id FROM users WHERE id=? AND role='family' AND active=1", (family_id,)).fetchone()
    if not family:
        raise PortalError(404, t("error.familyMissing"))
    reject_card_material(notes)
    reject_card_material(title)
    cleaned = _lines(lines)
    sums = _totals(cleaned, cfg)
    number = invoicing.next_number(conn, "quote", "Q-")
    quote_id = conn.execute(
        """INSERT INTO quotes(family_id,number,title,notes,status,valid_until,amount_cents,tax_cents,created_by,created_at)
           VALUES(?,?,?,?,'draft',?,?,?,?,?)""",
        (family_id, number, title.strip()[:160], notes.strip()[:2000], (today + timedelta(days=max(1, min(valid_days, 365)))).isoformat(),
         sums["total_cents"], sums["tax_cents"], actor_id, now_iso()),
    ).lastrowid
    for line in cleaned:
        conn.execute(
            """INSERT INTO quote_lines(quote_id,description,quantity_x100,unit_cents,line_cents,taxable,optional,selected,sort_order)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (quote_id, line["description"], line["quantity_x100"], line["unit_cents"], line["line_cents"], line["taxable"],
             line["optional"], line["selected"], line["sort_order"]),
        )
    return detail(conn, quote_id, cfg=cfg, today=today)


def _load(conn, quote_id: int) -> dict:
    row = conn.execute(
        """SELECT q.*, u.first_name, u.last_name, u.email FROM quotes q JOIN users u ON u.id=q.family_id WHERE q.id=?""", (quote_id,)
    ).fetchone()
    if not row:
        raise PortalError(404, t("demand.quote.missing"))
    return row


def detail(conn, quote_id: int, *, cfg: dict, today: date) -> dict:
    row = dict(_load(conn, quote_id))
    row["lines"] = conn.execute("SELECT * FROM quote_lines WHERE quote_id=? ORDER BY sort_order, id", (quote_id,)).fetchall()
    row["expired"] = row["status"] == "sent" and bool(row["valid_until"]) and row["valid_until"] < today.isoformat()
    row["signature"] = signatures.summary(signatures.for_doc(conn, "quote", quote_id, row["family_id"]))
    return row


def list_quotes(conn, *, family_id: int | None, today: date) -> list[dict]:
    if family_id is None:
        rows = conn.execute(
            "SELECT q.*, u.first_name, u.last_name FROM quotes q JOIN users u ON u.id=q.family_id ORDER BY q.id DESC"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT q.*, u.first_name, u.last_name FROM quotes q JOIN users u ON u.id=q.family_id WHERE q.family_id=? AND q.status<>'draft' ORDER BY q.id DESC",
            (family_id,),
        ).fetchall()
    for row in rows:
        row["expired"] = row["status"] == "sent" and bool(row["valid_until"]) and row["valid_until"] < today.isoformat()
    return rows


def document_text(quote: dict, money) -> str:
    """The exact words a client agrees to, stored with the signature."""
    parts = [f"{quote['number']} {quote['title']}"]
    for line in quote["lines"]:
        if line["selected"]:
            parts.append(f"- {line['description']} x{line['quantity_x100'] / 100:g} = {money(line['line_cents'])}")
    parts.append(t("demand.quote.totalLine", total=money(quote["amount_cents"])))
    if quote.get("notes"):
        parts.append(quote["notes"])
    return "\n".join(parts)


def mark_sent(conn, quote_id: int) -> dict:
    row = _load(conn, quote_id)
    if row["status"] not in {"draft", "sent"}:
        raise PortalError(409, t("demand.quote.notOpen"))
    conn.execute("UPDATE quotes SET status='sent', sent_at=? WHERE id=?", (now_iso(), quote_id))
    return _load(conn, quote_id)


def accept(conn, quote_id: int, *, family_id: int, selected_ids: list[int], name: str, method: str, image: str, ip: str, agent: str,
           cfg: dict, today: date, money) -> dict:
    quote = detail(conn, quote_id, cfg=cfg, today=today)
    if quote["family_id"] != family_id or quote["status"] == "draft":
        raise PortalError(404, t("demand.quote.missing"))
    if quote["status"] != "sent":
        raise PortalError(409, t("demand.quote.notOpen"))
    if quote["expired"]:
        raise PortalError(409, t("demand.quote.expired"))
    chosen = set(int(item) for item in selected_ids)
    for line in quote["lines"]:
        selected = 1 if (not line["optional"] or line["id"] in chosen) else 0
        line["selected"] = selected
        conn.execute("UPDATE quote_lines SET selected=? WHERE id=?", (selected, line["id"]))
    sums = _totals(quote["lines"], cfg)
    quote["amount_cents"] = sums["total_cents"]
    signature = signatures.record(conn, doc_type="quote", doc_id=quote_id, family_id=family_id, name=name, method=method, image=image,
                                  text=document_text(quote, money), ip=ip, agent=agent)
    conn.execute("UPDATE quotes SET status='accepted', decided_at=?, amount_cents=?, tax_cents=? WHERE id=?",
                 (now_iso(), sums["total_cents"], sums["tax_cents"], quote_id))
    return {"id": quote_id, "status": "accepted", "amount_cents": sums["total_cents"], "signature": signature}


def decline(conn, quote_id: int, *, family_id: int) -> dict:
    quote = _load(conn, quote_id)
    if quote["family_id"] != family_id or quote["status"] == "draft":
        raise PortalError(404, t("demand.quote.missing"))
    if quote["status"] != "sent":
        raise PortalError(409, t("demand.quote.notOpen"))
    conn.execute("UPDATE quotes SET status='declined', decided_at=? WHERE id=?", (now_iso(), quote_id))
    return {"id": quote_id, "status": "declined"}


def convert(conn, quote_id: int, *, actor_id: int, cfg: dict, today: date) -> dict:
    quote = detail(conn, quote_id, cfg=cfg, today=today)
    if quote["status"] != "accepted":
        raise PortalError(409, t("demand.quote.acceptFirst"))
    lines = [{"description": line["description"], "quantity": line["quantity_x100"] / 100, "unit_cents": line["unit_cents"],
              "taxable": bool(line["taxable"])} for line in quote["lines"] if line["selected"]]
    created = invoicing.create_invoice(
        conn, family_id=quote["family_id"], lines=lines, notes=t("demand.quote.invoiceNote", number=quote["number"]),
        kind="invoice", booking_id=None, actor_id=actor_id, cfg=cfg,
    )
    conn.execute("UPDATE quotes SET status='converted', invoice_id=? WHERE id=?", (created["id"], quote_id))
    return {"id": quote_id, "status": "converted", "invoice_id": created["id"]}
