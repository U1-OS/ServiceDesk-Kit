"""Explainable reconciliation, feed health, exception detection, and financial evidence timelines.

Every exception and timeline item is derived strictly from persisted database rows.
"""
from __future__ import annotations

import json
import re
from datetime import date

from .. import invoicing
from ..db import audit
from ..errors import PortalError
from ..security import now_iso


def _days_between(day_a: str, day_b: str) -> int | None:
    try:
        return abs((date.fromisoformat(day_a[:10]) - date.fromisoformat(day_b[:10])).days)
    except ValueError:
        return None


def _user_name(conn, user_id: int | None) -> str:
    if not user_id:
        return ""
    u = conn.execute("SELECT first_name, last_name, email FROM users WHERE id=?", (user_id,)).fetchone()
    if not u:
        return f"User #{user_id}"
    full = f"{u['first_name'] or ''} {u['last_name'] or ''}".strip()
    return full or u["email"] or f"User #{user_id}"


def feed_health(conn, *, today_d: date) -> dict:
    last_import = conn.execute("SELECT * FROM bank_imports ORDER BY id DESC LIMIT 1").fetchone()
    latest_line = conn.execute("SELECT posted_on FROM bank_lines ORDER BY posted_on DESC, id DESC LIMIT 1").fetchone()
    counts_rows = conn.execute("SELECT status, COUNT(*) AS n FROM bank_lines GROUP BY status").fetchall()
    counts = {r["status"]: int(r["n"] or 0) for r in counts_rows}
    open_n = counts.get("open", 0)
    matched_n = counts.get("matched", 0)
    ignored_n = counts.get("ignored", 0)
    total_n = open_n + matched_n + ignored_n
    import_at = str(last_import["created_at"]) if last_import else ""
    line_day = str(latest_line["posted_on"]) if latest_line else ""
    today_s = today_d.isoformat()
    days_import = _days_between(today_s, import_at[:10]) if import_at else None
    days_line = _days_between(today_s, line_day) if line_day else None
    stale = bool(last_import is None or (days_import is not None and days_import > 7) or (days_line is not None and days_line > 7))
    match_rate = round((matched_n / total_n) * 100, 1) if total_n > 0 else 100.0
    health_score = max(0, min(100, round(match_rate - (25 if stale else 0) - min(30, open_n * 3))))
    return {
        "latest_import_at": import_at,
        "latest_import_filename": str(last_import["filename"]) if last_import else "",
        "latest_posted_on": line_day,
        "days_since_import": days_import,
        "days_since_line": days_line,
        "stale": stale,
        "stale_reason": (
            "No bank statements imported yet"
            if last_import is None
            else (f"Latest statement line is {days_line}d old" if days_line and days_line > 7 else (f"Last CSV import was {days_import}d ago" if stale else ""))
        ),
        "open_count": open_n,
        "matched_count": matched_n,
        "ignored_count": ignored_n,
        "total_count": total_n,
        "match_rate_pct": match_rate,
        "health_score": health_score,
        "feed_mode": "manual_csv_import",
    }


def _audit_for_entities(conn, targets: list[tuple[str, int | str]]) -> list[dict]:
    if not targets:
        return []
    seen = set()
    rows: list[dict] = []
    for etype, eid in targets:
        for r in conn.execute(
            """SELECT a.id, a.user_id, a.action, a.entity_type, a.entity_id, a.detail, a.created_at,
                      TRIM(COALESCE(u.first_name,'') || ' ' || COALESCE(u.last_name,'')) AS actor_name,
                      u.role AS actor_role
               FROM audit_log a
               LEFT JOIN users u ON u.id = a.user_id
               WHERE a.entity_type=? AND a.entity_id=?
               ORDER BY a.id DESC LIMIT 25""",
            (etype, str(eid)),
        ).fetchall():
            if r["id"] not in seen:
                seen.add(r["id"])
                rows.append(dict(r))
    rows.sort(key=lambda x: (x.get("created_at") or "", int(x.get("id") or 0)))
    return rows


def build_evidence_timeline(conn, *, entity_type: str, entity_id: int, today_d: date) -> dict:
    """Assemble full booking -> quote -> invoice -> payment/refund -> fees -> bank line -> audit chain."""
    et = (entity_type or "").strip().lower()
    invoice = None
    payments: list[dict] = []
    refunds: list[dict] = []
    bill = None
    expense = None
    bank_lines: list[dict] = []
    po = None
    quote = None
    booking = None
    journal_fees: list[dict] = []
    audit_targets: list[tuple[str, int | str]] = [(et, entity_id)]

    if et == "invoice":
        invoice = invoicing.detail(conn, entity_id, today_d)
        payments = [dict(p) for p in invoice.get("payments") or []]
    elif et == "payment":
        pay = conn.execute("SELECT * FROM payments WHERE id=?", (entity_id,)).fetchone()
        if not pay:
            raise PortalError(404, "Payment not found.")
        payments = [dict(pay)]
        if pay.get("invoice_id"):
            invoice = invoicing.detail(conn, int(pay["invoice_id"]), today_d)
    elif et == "refund":
        rf = conn.execute("SELECT * FROM refunds WHERE id=?", (entity_id,)).fetchone()
        if not rf:
            raise PortalError(404, "Refund / credit note not found.")
        refunds = [dict(rf)]
        if rf.get("invoice_id"):
            invoice = invoicing.detail(conn, int(rf["invoice_id"]), today_d)
    elif et == "expense":
        ex = conn.execute("SELECT * FROM expenses WHERE id=?", (entity_id,)).fetchone()
        if not ex:
            raise PortalError(404, "Expense not found.")
        expense = dict(ex)
        if expense.get("bank_line_id"):
            bl = conn.execute("SELECT * FROM bank_lines WHERE id=?", (expense["bank_line_id"],)).fetchone()
            if bl:
                bank_lines.append(dict(bl))
    elif et in {"bill", "supplier_bill"}:
        b = conn.execute("SELECT * FROM supplier_bills WHERE id=?", (entity_id,)).fetchone()
        if not b:
            raise PortalError(404, "Supplier bill not found.")
        bill = dict(b)
        audit_targets.append(("supplier_bill", entity_id))
        po_row = conn.execute("SELECT * FROM purchase_orders WHERE bill_id=?", (entity_id,)).fetchone()
        if po_row:
            po = dict(po_row)
            audit_targets.append(("purchase_order", po["id"]))
    elif et == "bank_line":
        bl = conn.execute("SELECT * FROM bank_lines WHERE id=?", (entity_id,)).fetchone()
        if not bl:
            raise PortalError(404, "Bank statement line not found.")
        bank_lines = [dict(bl)]
        if bl.get("match_kind") == "payment" and bl.get("match_id"):
            pay = conn.execute("SELECT * FROM payments WHERE id=?", (bl["match_id"],)).fetchone()
            if pay:
                payments = [dict(pay)]
                if pay.get("invoice_id"):
                    invoice = invoicing.detail(conn, int(pay["invoice_id"]), today_d)
        elif bl.get("match_kind") == "expense" and bl.get("match_id"):
            ex = conn.execute("SELECT * FROM expenses WHERE id=?", (bl["match_id"],)).fetchone()
            if ex:
                expense = dict(ex)
    else:
        raise PortalError(400, f"Unsupported evidence entity type: {entity_type}")

    if invoice:
        audit_targets.append(("invoice", invoice["id"]))
        inv_id = int(invoice["id"])
        refunds = refunds or [dict(r) for r in conn.execute("SELECT * FROM refunds WHERE invoice_id=? ORDER BY id", (inv_id,)).fetchall()]
        for p in payments:
            audit_targets.append(("payment", p["id"]))
            for bl in conn.execute(
                "SELECT * FROM bank_lines WHERE match_kind='payment' AND match_id=?", (p["id"],)
            ).fetchall():
                if bl["id"] not in {x["id"] for x in bank_lines}:
                    bank_lines.append(dict(bl))
        q_row = conn.execute("SELECT * FROM business_quotes WHERE invoice_id=?", (inv_id,)).fetchone()
        if q_row:
            quote = dict(q_row)
            audit_targets.append(("business_quote", quote["id"]))
        bid = invoice.get("booking_id")
        if not bid:
            ib = conn.execute("SELECT booking_id FROM invoice_bookings WHERE invoice_id=? LIMIT 1", (inv_id,)).fetchone()
            bid = ib["booking_id"] if ib else None
        if bid:
            bk = conn.execute(
                "SELECT b.*, c.title AS class_title FROM bookings b LEFT JOIN classes c ON c.id=b.class_id WHERE b.id=?",
                (bid,),
            ).fetchone()
            if bk:
                booking = dict(bk)
                audit_targets.append(("booking", bk["id"]))

    enriched_lines = []
    for bl in bank_lines:
        imp = conn.execute("SELECT * FROM bank_imports WHERE id=?", (bl["import_id"],)).fetchone()
        audit_targets.append(("bank_line", bl["id"]))
        rule_hit = None
        if bl.get("match_kind") == "rule" and bl.get("match_id"):
            rule_hit = conn.execute("SELECT * FROM bank_rules WHERE id=?", (bl["match_id"],)).fetchone()
        enriched_lines.append({
            **bl,
            "import_filename": imp["filename"] if imp else "",
            "import_date": imp["created_at"] if imp else bl.get("created_at"),
            "statement_date": bl.get("posted_on"),
            "transaction_identifier": bl.get("fingerprint"),
            "matched_rule": dict(rule_hit) if rule_hit else None,
            "matched_by_name": _user_name(conn, bl.get("matched_by")),
        })

    # Fees (matching fee split journals by invoice number/reference or payment reference)
    refs = set()
    if invoice:
        if invoice.get("number"):
            refs.add(str(invoice["number"]).lower())
        refs.add(f"inv-{invoice['id']}")
    for bl in enriched_lines:
        refs.add(f"line#{bl['id']}")
        refs.add(f"line #{bl['id']}")
    for p in payments:
        if p.get("reference"):
            refs.add(str(p["reference"]).lower())
    if refs:
        for je in conn.execute("SELECT * FROM journal_entries ORDER BY id DESC LIMIT 80").fetchall():
            hay = f"{je['reference']} {je['memo']}".lower()
            if any(tok and tok in hay for tok in refs):
                lines = [dict(x) for x in conn.execute("SELECT * FROM journal_lines WHERE entry_id=?", (je["id"],)).fetchall()]
                fee_amt = sum(int(x["debit_cents"]) for x in lines if x["account_code"] == "6900" and "fee" in (x["description"] or "").lower())
                if fee_amt > 0:
                    journal_fees.append({"journal_id": je["id"], "entry_date": je["entry_date"], "memo": je["memo"], "fee_cents": fee_amt})

    total_fees = sum(int(f["fee_cents"]) for f in journal_fees)
    if invoice:
        review_state = (
            "draft" if invoice["status"] == "draft"
            else "void" if invoice.get("voided_at")
            else "reconciled" if enriched_lines
            else "paid_awaiting_statement" if invoice.get("payment_status") == "paid"
            else "open_receivable"
        )
    elif bill:
        review_state = "void" if bill["status"] == "void" else ("reconciled" if bill["status"] == "paid" else bill.get("approval_status", "approved"))
    elif expense:
        review_state = "reconciled" if enriched_lines else "awaiting_statement"
    elif enriched_lines:
        review_state = enriched_lines[0]["status"]
    else:
        review_state = "recorded"

    customer_or_supplier = (
        invoice.get("buyer") if invoice
        else ({"name": bill["supplier_name"]} if bill else ({"name": expense["supplier"]} if expense else None))
    )
    approver_name = (
        _user_name(conn, invoice.get("approved_by")) if invoice and invoice.get("approved_by")
        else (_user_name(conn, bill.get("approved_by")) if bill and bill.get("approved_by") else "")
    )
    return {
        "entity_type": et,
        "entity_id": entity_id,
        "source_record": (
            {"kind": "booking", "id": booking["id"], "title": booking.get("class_title") or "Appointment", "date": booking.get("occurrence_date")}
            if booking else (
                {"kind": "quote", "id": quote["id"], "number": quote["quote_number"], "title": quote["title"]}
                if quote else (
                    {"kind": "purchase_order", "id": po["id"], "number": po["po_number"], "supplier": po["supplier"]}
                    if po else {"kind": "direct_entry", "id": entity_id}
                )
            )
        ),
        "customer_or_supplier": customer_or_supplier,
        "invoice": invoice,
        "bill": bill,
        "expense": expense,
        "payments": payments,
        "refunds": refunds,
        "fees_cents": total_fees,
        "fees": journal_fees,
        "bank_transactions": enriched_lines,
        "review_state": review_state,
        "confidence": "high" if (enriched_lines and not total_fees) else ("verified_with_fees" if enriched_lines else "pending_statement"),
        "approved_by_name": approver_name,
        "audit_history": _audit_for_entities(conn, audit_targets),
    }


def detect_exceptions(conn, *, today_d: date) -> dict:
    """Detect real reconciliation exceptions across 9 accounting controls."""
    health = feed_health(conn, today_d=today_d)
    saved_rows = {
        r["exception_key"]: dict(r)
        for r in conn.execute(
            """SELECT e.*,
                      TRIM(COALESCE(ou.first_name,'') || ' ' || COALESCE(ou.last_name,'')) AS owner_name,
                      TRIM(COALESCE(ru.first_name,'') || ' ' || COALESCE(ru.last_name,'')) AS resolved_by_name
               FROM recon_exceptions e
               LEFT JOIN users ou ON ou.id = e.owner_id
               LEFT JOIN users ru ON ru.id = e.resolved_by"""
        ).fetchall()
    }
    default_owner = conn.execute("SELECT id, first_name, last_name FROM users WHERE role='owner' AND active=1 ORDER BY id LIMIT 1").fetchone()
    default_owner_name = f"{default_owner['first_name']} {default_owner['last_name']}".strip() if default_owner else "Owner"

    open_invs = [
        r for r in invoicing.list_invoices(conn, family_id=None, today=today_d)
        if r["payment_status"] in {"unpaid", "partial", "overdue"} and r["balance_cents"] > 0
    ]

    exceptions: list[dict] = []

    def add_exc(*, key: str, category: str, severity: str, title: str, reason: str, recommended_action: str,
                recommended_kind: str, entity_type: str, entity_id: int | None, amount_cents: int, evidence: dict):
        saved = saved_rows.get(key) or {}
        exceptions.append({
            "key": key,
            "category": category,
            "severity": severity,
            "title": title,
            "reason": reason,
            "recommended_action": recommended_action,
            "recommended_kind": recommended_kind,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "amount_cents": amount_cents,
            "owner_id": saved.get("owner_id") or (default_owner["id"] if default_owner else None),
            "owner_name": (saved.get("owner_name") or "").strip() or default_owner_name,
            "status": saved.get("status") or "open",
            "resolution_note": saved.get("resolution_note") or "",
            "resolved_by_name": (saved.get("resolved_by_name") or "").strip(),
            "resolved_at": saved.get("resolved_at") or "",
            "evidence": evidence,
        })

    # 1. Stale bank feed
    if health["stale"]:
        add_exc(
            key="feed:stale",
            category="stale_bank_feed",
            severity="medium" if health["total_count"] > 0 else "low",
            title="Bank statement feed needs refresh",
            reason=health["stale_reason"] or "Bank statement CSV has not been imported in the last 7 days.",
            recommended_action="Import latest bank CSV statement",
            recommended_kind="import_csv",
            entity_type="bank_import",
            entity_id=None,
            amount_cents=0,
            evidence={"days_since_import": health["days_since_import"], "days_since_line": health["days_since_line"]},
        )

    # Scan all bank_lines for unmatched, duplicates, fee-adjusted, partial, date mismatch, amount diff
    all_lines = [dict(r) for r in conn.execute("SELECT * FROM bank_lines ORDER BY posted_on DESC, id DESC LIMIT 500").fetchall()]
    sig_groups: dict[tuple, list[dict]] = {}
    for l in all_lines:
        norm_desc = re.sub(r"\s+", " ", (l.get("description") or "").strip().lower())
        sig_groups.setdefault((l["posted_on"], int(l["amount_cents"]), norm_desc), []).append(l)

    dup_line_ids = set()
    for sig, grp in sig_groups.items():
        if len(grp) > 1:
            for item in grp[1:]:
                dup_line_ids.add(item["id"])
            ids = [x["id"] for x in grp]
            add_exc(
                key=f"dup_bank:{grp[0]['id']}",
                category="duplicate_bank_line",
                severity="high",
                title=f"Possible duplicate bank lines ({len(grp)}×)",
                reason=f"Multiple bank lines share date {sig[0]}, amount {sig[1]}c, and narrative '{grp[0]['description'][:48]}'.",
                recommended_action="Review and ignore duplicate line",
                recommended_kind="ignore_duplicate",
                entity_type="bank_line",
                entity_id=grp[1]["id"],
                amount_cents=abs(sig[1]),
                evidence={"line_ids": ids, "posted_on": sig[0], "description": grp[0]["description"]},
            )

    for l in all_lines:
        amt = int(l["amount_cents"] or 0)
        if l["status"] == "open":
            if amt > 0:
                # Fee-adjusted settlement detection (net within 0.3%-5% below an open invoice balance)
                fee_hit = None
                for inv in open_invs:
                    bal = int(inv["balance_cents"])
                    if bal > amt and 0.003 <= (bal - amt) / max(1, bal) <= 0.05:
                        fee_hit = inv
                        break
                if fee_hit:
                    fee_diff = int(fee_hit["balance_cents"]) - amt
                    add_exc(
                        key=f"fee_settle:{l['id']}",
                        category="fee_adjusted_settlement",
                        severity="medium",
                        title=f"Fee-adjusted settlement candidate ({fee_hit.get('number') or 'INV-' + str(fee_hit['id'])})",
                        reason=f"Deposit {amt}c is {fee_diff}c below invoice balance {fee_hit['balance_cents']}c (~{fee_diff*100/fee_hit['balance_cents']:.1f}% gateway fee).",
                        recommended_action="Record split settlement (payment + fee)",
                        recommended_kind="fee_split_settlement",
                        entity_type="bank_line",
                        entity_id=l["id"],
                        amount_cents=amt,
                        evidence={"bank_line_id": l["id"], "invoice_id": fee_hit["id"], "fee_cents": fee_diff, "posted_on": l["posted_on"]},
                    )
                    continue
                partial_hit = next((inv for inv in open_invs if amt < int(inv["balance_cents"]) and (inv.get("number") or "").lower() in (l["description"] or "").lower()), None)
                if partial_hit:
                    add_exc(
                        key=f"partial:{l['id']}",
                        category="partial_match",
                        severity="medium",
                        title=f"Partial settlement for {partial_hit.get('number')}",
                        reason=f"Deposit {amt}c partially covers open invoice balance {partial_hit['balance_cents']}c.",
                        recommended_action="Apply partial payment match",
                        recommended_kind="match_invoice",
                        entity_type="bank_line",
                        entity_id=l["id"],
                        amount_cents=amt,
                        evidence={"bank_line_id": l["id"], "invoice_id": partial_hit["id"], "balance_cents": partial_hit["balance_cents"]},
                    )
                    continue
            if l["id"] not in dup_line_ids:
                add_exc(
                    key=f"unmatched:{l['id']}",
                    category="unmatched",
                    severity="medium" if abs(amt) >= 20000 else "low",
                    title=f"Unmatched bank {'inflow' if amt > 0 else 'outflow'}: {(l['description'] or 'Statement entry')[:48]}",
                    reason=f"Bank statement line on {l['posted_on']} ({l['import_id']}) has not been matched or coded.",
                    recommended_action="Match to invoice/payment or code as expense" if amt > 0 else "Code as supplier expense or ignore",
                    recommended_kind="reconcile_line",
                    entity_type="bank_line",
                    entity_id=l["id"],
                    amount_cents=abs(amt),
                    evidence={"bank_line_id": l["id"], "posted_on": l["posted_on"], "fingerprint": l["fingerprint"]},
                )
        elif l["status"] == "matched" and l.get("match_kind") in {"payment", "expense"} and l.get("match_id"):
            if l["match_kind"] == "payment":
                rec = conn.execute("SELECT amount_cents, received_on, receipt_number FROM payments WHERE id=?", (l["match_id"],)).fetchone()
                rec_amt = int(rec["amount_cents"]) if rec else 0
                rec_day = str(rec["received_on"]) if rec else ""
            else:
                rec = conn.execute("SELECT amount_cents, spent_on, supplier FROM expenses WHERE id=?", (l["match_id"],)).fetchone()
                rec_amt = -(int(rec["amount_cents"])) if rec else 0
                rec_day = str(rec["spent_on"]) if rec else ""
            if rec:
                dd = _days_between(l["posted_on"], rec_day)
                if dd is not None and dd > 10:
                    add_exc(
                        key=f"date_diff:{l['id']}",
                        category="date_mismatch",
                        severity="low",
                        title=f"Statement vs ledger date gap ({dd}d)",
                        reason=f"Bank line {l['posted_on']} matched to {l['match_kind']} #{l['match_id']} dated {rec_day[:10]}.",
                        recommended_action="Confirm settlement lag or undo match",
                        recommended_kind="undo_match",
                        entity_type="bank_line",
                        entity_id=l["id"],
                        amount_cents=abs(amt),
                        evidence={"bank_date": l["posted_on"], "ledger_date": rec_day[:10], "gap_days": dd},
                    )
                if abs(amt) != abs(rec_amt):
                    add_exc(
                        key=f"amt_diff:{l['id']}",
                        category="amount_difference",
                        severity="high",
                        title=f"Matched amount variance ({abs(amt - rec_amt)}c)",
                        reason=f"Bank line ({amt}c) differs from matched {l['match_kind']} #{l['match_id']} ({rec_amt}c).",
                        recommended_action="Undo match and record fee adjustment",
                        recommended_kind="undo_match",
                        entity_type="bank_line",
                        entity_id=l["id"],
                        amount_cents=abs(amt - rec_amt),
                        evidence={"bank_amount_cents": amt, "ledger_amount_cents": rec_amt},
                    )

    # Missing statement lines: settled bank payments not linked to any matched bank_line (> 3 days old)
    cutoff_3d = date.fromordinal(max(1, today_d.toordinal() - 3)).isoformat()
    unmatched_payments = conn.execute(
        """SELECT p.id, p.amount_cents, p.received_on, p.receipt_number, p.method, i.number AS invoice_number
           FROM payments p
           LEFT JOIN invoices i ON i.id = p.invoice_id
           WHERE p.voided_at IS NULL AND p.kind='payment'
             AND p.method IN ('bank','payid','stripe','card')
             AND p.received_on <= ?
             AND p.id NOT IN (SELECT match_id FROM bank_lines WHERE match_kind='payment' AND status='matched' AND match_id IS NOT NULL)
           ORDER BY p.received_on DESC LIMIT 15""",
        (cutoff_3d,),
    ).fetchall()
    for p in unmatched_payments:
        add_exc(
            key=f"missing_stmt:pay:{p['id']}",
            category="missing_statement_line",
            severity="low",
            title=f"Receipt {p['receipt_number'] or '#' + str(p['id'])} missing bank statement line",
            reason=f"{p['method'].upper()} receipt for {p['invoice_number'] or 'invoice'} on {p['received_on']} has no matched bank CSV line yet.",
            recommended_action="Import statement CSV or verify direct deposit",
            recommended_kind="import_csv",
            entity_type="payment",
            entity_id=p["id"],
            amount_cents=int(p["amount_cents"]),
            evidence={"payment_id": p["id"], "received_on": p["received_on"], "method": p["method"]},
        )

    # Suspicious changes: recently voided invoices/payments/expenses or bills pending approval
    for sus in conn.execute(
        """SELECT a.id, a.action, a.entity_type, a.entity_id, a.detail, a.created_at,
                  TRIM(COALESCE(u.first_name,'') || ' ' || COALESCE(u.last_name,'')) AS actor_name
           FROM audit_log a LEFT JOIN users u ON u.id = a.user_id
           WHERE a.action IN ('void_invoice','void_payment','expense_void','bill_void','year_end_close')
           ORDER BY a.id DESC LIMIT 10"""
    ).fetchall():
        add_exc(
            key=f"suspicious:audit:{sus['id']}",
            category="suspicious_change",
            severity="medium",
            title=f"Sensitive ledger event: {sus['action'].replace('_', ' ')}",
            reason=f"{sus['actor_name'] or 'User'} executed {sus['action']} on {sus['entity_type']} #{sus['entity_id'] or ''} ({sus['detail'] or ''}).",
            recommended_action="Review forensic timeline & mark verified",
            recommended_kind="acknowledge",
            entity_type="invoice" if sus["entity_type"] == "invoice" else ("expense" if sus["entity_type"] == "expense" else "bank_line"),
            entity_id=int(sus["entity_id"]) if str(sus["entity_id"] or "").isdigit() else None,
            amount_cents=0,
            evidence={"audit_id": sus["id"], "created_at": sus["created_at"], "actor": sus["actor_name"]},
        )

    summary_by_cat: dict[str, int] = {}
    open_total = 0
    for exc in exceptions:
        summary_by_cat[exc["category"]] = summary_by_cat.get(exc["category"], 0) + 1
        if exc["status"] in {"open", "in_review"}:
            open_total += 1
    return {
        "feed_health": health,
        "exceptions": exceptions,
        "open_count": open_total,
        "total_count": len(exceptions),
        "by_category": summary_by_cat,
    }


def resolve_exception(
    conn,
    *,
    key: str,
    status: str,
    resolution_note: str,
    owner_id: int | None,
    actor_id: int,
    today_d: date,
) -> dict:
    clean_status = status if status in {"open", "in_review", "resolved", "dismissed"} else "resolved"
    clean_key = (key or "").strip()[:120]
    if not clean_key:
        raise PortalError(400, "Exception key is required.")
    cur = detect_exceptions(conn, today_d=today_d)
    target = next((e for e in cur["exceptions"] if e["key"] == clean_key), None)
    if not target:
        raise PortalError(404, "Reconciliation exception not found.")
    ts = now_iso()
    res_by = actor_id if clean_status in {"resolved", "dismissed"} else None
    res_at = ts if clean_status in {"resolved", "dismissed"} else ""
    use_owner = owner_id if owner_id is not None else target.get("owner_id")
    conn.execute(
        """INSERT INTO recon_exceptions(exception_key, kind, status, owner_id, resolution_note, evidence_json, resolved_by, resolved_at, updated_at, created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(exception_key) DO UPDATE SET
             status=excluded.status, owner_id=excluded.owner_id, resolution_note=excluded.resolution_note,
             resolved_by=excluded.resolved_by, resolved_at=excluded.resolved_at, updated_at=excluded.updated_at""",
        (
            clean_key,
            target["category"],
            clean_status,
            use_owner,
            (resolution_note or "").strip()[:400],
            json.dumps(target.get("evidence") or {}),
            res_by,
            res_at,
            ts,
            ts,
        ),
    )
    audit(conn, actor_id, "recon_exception_update", "recon_exception", None, f"{clean_key} -> {clean_status}")
    refreshed = detect_exceptions(conn, today_d=today_d)
    return next(e for e in refreshed["exceptions"] if e["key"] == clean_key)
