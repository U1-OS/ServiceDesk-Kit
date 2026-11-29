"""Owner Money & Treasury: owner deposits (capital in), owner withdrawals (drawings),
tax/GST reserves, internal bank transfers, printable transaction vouchers, and a
one-click white-label Accountant Pack report.
"""
from __future__ import annotations

from datetime import date
from html import escape

from .. import documents
from ..db import audit
from ..errors import PortalError
from ..security import now_iso
from . import expenses as exp_mod
from . import taxsummary

KINDS = ("deposit", "withdrawal", "tax_reserve", "transfer")
METHODS = ("bank", "cash", "card", "other")


def summary(conn, *, tax_cfg: dict | None = None) -> dict:
    """Compute plain-English business cash, owner deposits/drawings, tax reserve, and safe-to-take-home."""
    pay_row = conn.execute(
        "SELECT "
        "COALESCE(SUM(CASE WHEN kind='payment' THEN amount_cents ELSE 0 END), 0) AS paid, "
        "COALESCE(SUM(CASE WHEN kind='refund' THEN amount_cents ELSE 0 END), 0) AS refunded "
        "FROM payments WHERE voided_at IS NULL"
    ).fetchone()
    collected = int(pay_row["paid"] or 0) - int(pay_row["refunded"] or 0)

    exp_row = conn.execute(
        "SELECT COALESCE(SUM(amount_cents), 0) AS spent, COALESCE(SUM(tax_cents), 0) AS exp_tax "
        "FROM expenses WHERE voided_at IS NULL"
    ).fetchone()
    spent = int(exp_row["spent"] or 0)

    tx_row = conn.execute(
        "SELECT "
        "COALESCE(SUM(CASE WHEN kind='deposit' THEN amount_cents ELSE 0 END), 0) AS deposits, "
        "COALESCE(SUM(CASE WHEN kind='withdrawal' THEN amount_cents ELSE 0 END), 0) AS withdrawals, "
        "COALESCE(SUM(CASE WHEN kind='tax_reserve' THEN amount_cents ELSE 0 END), 0) AS tax_reserved, "
        "COALESCE(SUM(CASE WHEN kind='transfer' THEN amount_cents ELSE 0 END), 0) AS transfers "
        "FROM owner_transactions WHERE voided_at IS NULL"
    ).fetchone()
    deposits = int(tx_row["deposits"] or 0)
    withdrawals = int(tx_row["withdrawals"] or 0)
    tax_reserved = int(tx_row["tax_reserved"] or 0)
    transfers = int(tx_row["transfers"] or 0)

    # Estimate net GST/tax owed across all time when tax-registered.
    estimated_tax_owed = 0
    if tax_cfg and tax_cfg.get("tax_registered"):
        inv_tax = conn.execute(
            "SELECT COALESCE(SUM(tax_cents), 0) AS n FROM invoices WHERE status != 'void' AND status != 'draft'"
        ).fetchone()
        sales_tax = int(inv_tax["n"] or 0)
        purchase_tax = int(exp_row["exp_tax"] or 0)
        estimated_tax_owed = max(0, sales_tax - purchase_tax)

    net_business_cash = collected - spent + deposits - withdrawals
    unreserved_tax = max(0, estimated_tax_owed - tax_reserved)
    safe_to_withdraw = max(0, net_business_cash - unreserved_tax)

    return {
        "collected_cents": collected,
        "expenses_cents": spent,
        "deposits_cents": deposits,
        "withdrawals_cents": withdrawals,
        "tax_reserved_cents": tax_reserved,
        "transfers_cents": transfers,
        "estimated_tax_owed_cents": estimated_tax_owed,
        "net_business_cash_cents": net_business_cash,
        "safe_to_withdraw_cents": safe_to_withdraw,
    }


def list_transactions(conn, *, kind: str = "", include_void: bool = False) -> list[dict]:
    where = [] if include_void else ["t.voided_at IS NULL"]
    params: list = []
    if kind and kind in KINDS:
        where.append("t.kind = ?")
        params.append(kind)
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    rows = conn.execute(
        f"SELECT t.*, u.first_name AS actor_first_name, u.last_name AS actor_last_name "
        f"FROM owner_transactions t LEFT JOIN users u ON u.id=t.created_by "
        f"{clause} ORDER BY t.occurred_on DESC, t.id DESC",
        tuple(params),
    ).fetchall()
    return [dict(r) for r in rows]


def record(
    conn,
    *,
    occurred_on: str,
    kind: str,
    amount_cents: int,
    account_name: str,
    method: str,
    reference: str,
    note: str,
    actor_id: int,
) -> dict:
    if kind not in KINDS:
        raise PortalError(400, "Invalid transaction type.")
    if method not in METHODS:
        method = "bank"
    if amount_cents <= 0:
        raise PortalError(400, "Amount must be greater than zero.")
    try:
        date.fromisoformat(occurred_on)
    except ValueError as exc:
        raise PortalError(400, "Invalid date.") from exc
    acct = (account_name or "Business Operating").strip()[:80]
    ref = (reference or "").strip()[:120]
    memo = (note or "").strip()[:400]
    created = now_iso()
    tx_id = conn.execute(
        "INSERT INTO owner_transactions(occurred_on, kind, amount_cents, account_name, method, reference, note, created_by, created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (occurred_on, kind, int(amount_cents), acct, method, ref, memo, actor_id, created),
    ).lastrowid
    audit(conn, actor_id, f"treasury_{kind}", "owner_transaction", tx_id, f"{amount_cents}c {acct} {ref}".strip())
    row = conn.execute("SELECT * FROM owner_transactions WHERE id=?", (tx_id,)).fetchone()
    return dict(row)


def void(conn, tx_id: int, actor_id: int) -> dict:
    row = conn.execute("SELECT * FROM owner_transactions WHERE id=?", (tx_id,)).fetchone()
    if not row:
        raise PortalError(404, "Transaction not found.")
    if row["voided_at"]:
        return dict(row)
    ts = now_iso()
    conn.execute("UPDATE owner_transactions SET voided_at=?, voided_by=? WHERE id=?", (ts, actor_id, tx_id))
    audit(conn, actor_id, "treasury_void", "owner_transaction", tx_id, f"{row['kind']} {row['amount_cents']}c")
    updated = conn.execute("SELECT * FROM owner_transactions WHERE id=?", (tx_id,)).fetchone()
    return dict(updated)


def _kind_label(kind: str) -> str:
    return {
        "deposit": "Owner Deposit (Capital In)",
        "withdrawal": "Owner Withdrawal (Drawings)",
        "tax_reserve": "Tax / GST Reserve Transfer",
        "transfer": "Internal Bank Transfer",
    }.get(kind, kind.title())


def voucher_html(tx: dict, *, brand: dict, tax_cfg: dict, currency: str) -> str:
    """Clean white-label printable voucher for an owner deposit, withdrawal, or transfer."""
    biz = escape(brand.get("business_name") or tax_cfg.get("legal_name") or "Business")
    abn = escape(tax_cfg.get("business_number") or "")
    abn_lbl = escape(tax_cfg.get("business_number_label") or "ABN")
    addr = escape(tax_cfg.get("business_address") or brand.get("contact", {}).get("address") or "")
    accent = escape(brand.get("accent") or brand.get("colours", {}).get("blue") or "#4f46e5")
    logo = brand.get("logo") or ""
    logo_html = f'<img src="{escape(logo)}" alt="" style="height:40px;max-width:160px;object-fit:contain;margin-bottom:8px;">' if logo else ""
    amt = escape(documents.money(int(tx["amount_cents"]), currency))
    title = escape(_kind_label(tx["kind"]))
    actor = escape(f"{tx.get('actor_first_name') or ''} {tx.get('actor_last_name') or ''}".strip() or "Owner")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{title} #{tx['id']} — {biz}</title>
<style>
  body{{margin:0;padding:32px;background:#f8fafc;color:#0f172a;font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}}
  .sheet{{max-width:720px;margin:0 auto;background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:36px 40px;box-shadow:0 4px 20px rgba(15,23,42,.06)}}
  .top{{display:flex;justify-content:space-between;align-items:flex-start;gap:24px;padding-bottom:20px;border-bottom:2px solid {accent}}}
  .top h1{{margin:0;font-size:20px;color:#0f172a}}.muted{{color:#64748b;font-size:13px;margin:3px 0 0}}
  .badge{{display:inline-block;padding:4px 10px;border-radius:999px;background:#eef2ff;color:{accent};font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.05em}}
  .amount-box{{margin:24px 0;padding:20px 24px;border-radius:10px;background:#f8fafc;border:1px solid #e2e8f0;display:flex;justify-content:space-between;align-items:center}}
  .amount-box span{{font-size:13px;font-weight:600;color:#64748b;text-transform:uppercase;letter-spacing:.05em}}
  .amount-box strong{{font-size:30px;font-variant-numeric:tabular-nums;color:#0f172a}}
  dl{{display:grid;grid-template-columns:180px 1fr;gap:12px 18px;margin:0;font-size:14px}}
  dt{{color:#64748b;font-weight:600}}dd{{margin:0;color:#0f172a;font-weight:500}}
  .foot{{margin-top:32px;padding-top:16px;border-top:1px solid #e2e8f0;display:flex;justify-content:space-between;font-size:12px;color:#64748b}}
  .bar{{max-width:720px;margin:0 auto 16px;display:flex;justify-content:flex-end;gap:8px}}
  .btn{{padding:8px 14px;border-radius:8px;border:1px solid #cbd5e1;background:#fff;color:#0f172a;font-weight:600;font-size:13px;cursor:pointer}}
  @media print{{body{{background:#fff;padding:0}}.bar{{display:none}}.sheet{{border:0;box-shadow:none;padding:0}}}}
</style></head><body>
<div class="bar"><button class="btn" onclick="window.print()">Print / Save PDF</button></div>
<article class="sheet">
  <header class="top">
    <div>{logo_html}<h1>{biz}</h1>{f'<p class="muted">{abn_lbl}: {abn}</p>' if abn else ''}{f'<p class="muted">{addr}</p>' if addr else ''}</div>
    <div style="text-align:right"><span class="badge">Owner Money Record</span><p class="muted" style="margin-top:8px">Record #TX-{tx['id']}</p><p class="muted">{escape(tx['occurred_on'])}</p></div>
  </header>
  <div class="amount-box"><span>{title}</span><strong>{amt}</strong></div>
  <dl>
    <dt>Date</dt><dd>{escape(tx['occurred_on'])}</dd>
    <dt>Account</dt><dd>{escape(tx['account_name'])}</dd>
    <dt>Method</dt><dd>{escape(tx['method'].title())}</dd>
    <dt>Reference</dt><dd>{escape(tx['reference'] or '—')}</dd>
    <dt>Notes</dt><dd>{escape(tx['note'] or '—')}</dd>
    <dt>Recorded by</dt><dd>{actor}</dd>
    <dt>Status</dt><dd>{'VOIDED' if tx.get('voided_at') else 'Recorded'}</dd>
  </dl>
  <footer class="foot"><span>Owner equity / treasury record — does not inflate taxable sales.</span><span>Generated {escape(now_iso()[:10])}</span></footer>
</article></body></html>"""


def accountant_pack_html(conn, *, brand: dict, tax_cfg: dict, currency: str, start: str, end: str) -> str:
    """One-click white-label printable Accountant Pack: P&L, GST/BAS, Owner Deposits & Drawings, Expenses, Receivables."""
    biz = escape(brand.get("business_name") or tax_cfg.get("legal_name") or "Business")
    abn = escape(tax_cfg.get("business_number") or "")
    abn_lbl = escape(tax_cfg.get("business_number_label") or "ABN")
    addr = escape(tax_cfg.get("business_address") or brand.get("contact", {}).get("address") or "")
    accent = escape(brand.get("accent") or brand.get("colours", {}).get("blue") or "#4f46e5")
    logo = brand.get("logo") or ""
    logo_html = f'<img src="{escape(logo)}" alt="" style="height:40px;max-width:160px;object-fit:contain;margin-bottom:8px;">' if logo else ""
    fmt = lambda cents: escape(documents.money(int(cents or 0), currency))

    tax_rep = taxsummary.build(conn, start=start, end=end, basis="cash", cfg=tax_cfg)
    pnl = tax_rep["pnl"]
    bas = tax_rep["bas"]
    treas = summary(conn, tax_cfg=tax_cfg)
    txs = list_transactions(conn)
    period_txs = [t for t in txs if start <= t["occurred_on"] <= end]

    cat_rows = "".join(
        f"<tr><td>{escape(c['label'])}</td><td class='num'>{fmt(c['amount_cents'])}</td></tr>"
        for c in pnl["categories"]
    ) or "<tr><td colspan='2' class='muted'>No expenses in this period.</td></tr>"

    tx_rows = "".join(
        f"<tr><td>{escape(t['occurred_on'])}</td><td>{escape(_kind_label(t['kind']))}</td><td>{escape(t['account_name'])}</td><td>{escape(t['reference'] or t['note'] or '—')}</td><td class='num'>{fmt(t['amount_cents'])}</td></tr>"
        for t in period_txs
    ) or "<tr><td colspan='5' class='muted'>No owner deposits or withdrawals in this period.</td></tr>"

    owed_rows = conn.execute(
        "SELECT i.amount_cents, "
        "COALESCE((SELECT SUM(CASE WHEN p.kind='payment' THEN p.amount_cents ELSE -p.amount_cents END) "
        "FROM payments p WHERE p.invoice_id=i.id AND p.voided_at IS NULL), 0) AS paid_cents "
        "FROM invoices i WHERE i.status NOT IN ('void','draft','paid') AND i.voided_at IS NULL"
    ).fetchall()
    open_balances = [int(r["amount_cents"]) - int(r["paid_cents"]) for r in owed_rows if int(r["amount_cents"]) > int(r["paid_cents"])]
    open_inv_count = len(open_balances)
    open_inv_bal = sum(open_balances)

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Accountant Pack ({escape(start)} to {escape(end)}) — {biz}</title>
<style>
  body{{margin:0;padding:28px;background:#f8fafc;color:#0f172a;font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;font-size:13.5px;line-height:1.5}}
  .sheet{{max-width:860px;margin:0 auto;background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:36px 40px;box-shadow:0 4px 24px rgba(15,23,42,.06)}}
  .top{{display:flex;justify-content:space-between;align-items:flex-start;gap:24px;padding-bottom:18px;border-bottom:2px solid {accent}}}
  .top h1{{margin:0;font-size:22px}}.muted{{color:#64748b;font-size:12.5px;margin:2px 0 0}}
  h2{{font-size:15px;margin:24px 0 10px;padding-bottom:6px;border-bottom:1px solid #e2e8f0;color:#0f172a}}
  .kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:20px 0}}
  .kpi{{padding:14px;border:1px solid #e2e8f0;border-radius:10px;background:#f8fafc}}
  .kpi span{{display:block;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.05em;color:#64748b}}
  .kpi strong{{display:block;margin-top:4px;font-size:18px;font-variant-numeric:tabular-nums;color:#0f172a}}
  table{{width:100%;border-collapse:collapse;margin-top:8px}}
  th,td{{text-align:left;padding:8px 10px;border-bottom:1px solid #e2e8f0}}
  th{{background:#f8fafc;font-size:11px;text-transform:uppercase;letter-spacing:.05em;color:#64748b}}
  .num{{text-align:right;font-variant-numeric:tabular-nums;font-weight:600}}
  .bar{{max-width:860px;margin:0 auto 14px;display:flex;justify-content:flex-end;gap:8px}}
  .btn{{padding:8px 14px;border-radius:8px;border:1px solid #cbd5e1;background:#fff;color:#0f172a;font-weight:600;font-size:13px;cursor:pointer}}
  .foot{{margin-top:28px;padding-top:14px;border-top:1px solid #e2e8f0;display:flex;justify-content:space-between;font-size:11.5px;color:#64748b}}
  @media print{{body{{background:#fff;padding:0}}.bar{{display:none}}.sheet{{border:0;box-shadow:none;padding:0}}}}
</style></head><body>
<div class="bar"><button class="btn" onclick="window.print()">Print / Save PDF</button></div>
<article class="sheet">
  <header class="top">
    <div>{logo_html}<h1>{biz}</h1>{f'<p class="muted">{abn_lbl}: {abn}</p>' if abn else ''}{f'<p class="muted">{addr}</p>' if addr else ''}</div>
    <div style="text-align:right"><strong>Accountant Financial Pack</strong><p class="muted">Period: {escape(start)} to {escape(end)}</p><p class="muted">Currency: {escape(currency)}</p></div>
  </header>

  <section class="kpis">
    <div class="kpi"><span>Net Income (Ex-Tax)</span><strong>{fmt(pnl['income_cents'])}</strong></div>
    <div class="kpi"><span>Business Expenses</span><strong>{fmt(pnl['expenses_cents'])}</strong></div>
    <div class="kpi"><span>Net Profit (Period)</span><strong>{fmt(pnl['profit_cents'])}</strong></div>
    <div class="kpi"><span>Net {escape(tax_cfg.get('tax_label') or 'Tax')} Payable</span><strong>{fmt(bas['net'])}</strong></div>
  </section>

  <h2>1. Owner Cash, Equity &amp; BAS Summary</h2>
  <table>
    <tbody>
      <tr><td>Total Sales (G1, Tax-Inclusive)</td><td class="num">{fmt(bas['G1'])}</td></tr>
      <tr><td>{escape(tax_cfg.get('tax_label') or 'Tax')} on Sales (1A) / on Purchases (1B)</td><td class="num">{fmt(bas['1A'])} / {fmt(bas['1B'])}</td></tr>
      <tr><td>Total Owner Deposits (Capital In, All-Time)</td><td class="num">{fmt(treas['deposits_cents'])}</td></tr>
      <tr><td>Total Owner Withdrawals (Drawings, All-Time)</td><td class="num">{fmt(treas['withdrawals_cents'])}</td></tr>
      <tr><td>Tax Reserve Set Aside</td><td class="num">{fmt(treas['tax_reserved_cents'])}</td></tr>
      <tr><td>Net Business Cash Balance</td><td class="num">{fmt(treas['net_business_cash_cents'])}</td></tr>
      <tr><td>Open Accounts Receivable ({open_inv_count} unpaid invoices)</td><td class="num">{fmt(open_inv_bal)}</td></tr>
    </tbody>
  </table>

  <h2>2. Expenses by Category ({escape(start)} – {escape(end)})</h2>
  <table><thead><tr><th>Category</th><th class="num">Amount</th></tr></thead><tbody>{cat_rows}</tbody></table>

  <h2>3. Owner Deposits, Withdrawals &amp; Transfers ({escape(start)} – {escape(end)})</h2>
  <table><thead><tr><th>Date</th><th>Type</th><th>Account</th><th>Reference / Note</th><th class="num">Amount</th></tr></thead><tbody>{tx_rows}</tbody></table>

  <footer class="foot"><span>Prepared natively by {biz} · Ready for BAS / Tax review</span><span>Generated {escape(now_iso()[:10])}</span></footer>
</article></body></html>"""
