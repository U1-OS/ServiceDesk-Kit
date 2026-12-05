"""Financial search shared by the accounting workspace."""
from decimal import Decimal, InvalidOperation


def universal_search(conn, query: str) -> dict:
    q = (query or "").strip()
    if not q:
        return {"query": "", "results": []}
    like = f"%{q.lower()}%"
    cents_match = None
    cleaned_num = q.replace("$", "").replace(",", "").strip()
    try:
        value = Decimal(cleaned_num)
        if value.is_finite() and value.copy_abs() < 10**17:
            amount = round(value * 100)
            if -(2**63) <= amount < 2**63:
                cents_match = amount
    except InvalidOperation:
        cents_match = None
    results = []
    # Invoices
    inv_rows = conn.execute(
        "SELECT i.id, i.number, i.description, i.amount_cents, i.status, u.first_name, u.last_name "
        "FROM invoices i LEFT JOIN users u ON u.id=i.family_id "
        "WHERE LOWER(COALESCE(i.number,'') || ' ' || COALESCE(i.description,'') || ' ' || COALESCE(u.first_name,'') || ' ' || COALESCE(u.last_name,'')) LIKE ? "
        "OR i.amount_cents = ? ORDER BY i.id DESC LIMIT 12",
        (like, cents_match),
    ).fetchall()
    for r in inv_rows:
        inv_lbl = r["number"] or f"INV-{r['id']}"
        results.append({
            "kind": "invoice", "id": r["id"],
            "title": f"{inv_lbl} — {r['first_name'] or ''} {r['last_name'] or ''}".strip(),
            "sub": r["description"], "amount_cents": r["amount_cents"], "view": "finance",
        })
    # Bills
    bill_rows = conn.execute(
        "SELECT id, supplier_name, bill_number, amount_cents, status FROM supplier_bills "
        "WHERE LOWER(supplier_name || ' ' || bill_number || ' ' || note) LIKE ? OR amount_cents = ? "
        "ORDER BY id DESC LIMIT 10",
        (like, cents_match),
    ).fetchall()
    for r in bill_rows:
        bill_lbl = r["bill_number"] or f"BILL-{r['id']}"
        results.append({
            "kind": "bill", "id": r["id"],
            "title": f"{r['supplier_name']} ({bill_lbl})",
            "sub": r["status"], "amount_cents": r["amount_cents"], "view": "accounting",
        })
    # Clients
    cli_rows = conn.execute(
        "SELECT id, first_name, last_name, email FROM users WHERE role='family' AND active=1 "
        "AND LOWER(first_name || ' ' || last_name || ' ' || email) LIKE ? LIMIT 10",
        (like,),
    ).fetchall()
    for r in cli_rows:
        results.append({
            "kind": "client", "id": r["id"],
            "title": f"{r['first_name']} {r['last_name']}".strip(),
            "sub": r["email"], "amount_cents": None, "view": "people",
        })
    # Inventory
    inv_items = conn.execute(
        "SELECT id, sku, name, sell_cents, qty_on_hand FROM inventory_items WHERE active=1 "
        "AND (LOWER(sku || ' ' || name || ' ' || supplier_name) LIKE ? OR sell_cents = ?) LIMIT 8",
        (like, cents_match),
    ).fetchall()
    for r in inv_items:
        results.append({
            "kind": "inventory", "id": r["id"],
            "title": f"{r['sku']} — {r['name']}",
            "sub": f"Qty: {r['qty_on_hand']}", "amount_cents": r["sell_cents"], "view": "accounting",
        })
    return {"query": q, "results": results[:25]}
