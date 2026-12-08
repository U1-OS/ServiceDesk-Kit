import React, { useEffect, useState } from "react";
import { api } from "../api";
import { IconSearch } from "./Icons";
import { Modal } from "./Modal";

export function CommandPalette({
  open,
  onClose,
  onNavigate,
  onQuickAction,
}: {
  open: boolean;
  onClose: () => void;
  onNavigate: (tab: string, sub?: string) => void;
  onQuickAction: (action: "invoice" | "bill" | "expense" | "copilot") => void;
}) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<any[]>([]);

  useEffect(() => {
    if (!open) {
      setQ("");
      setHits([]);
      return;
    }
    const clean = q.trim();
    if (clean.length < 2) {
      setHits([]);
      return;
    }
    const id = setTimeout(() => {
      api(`/api/accounting/search?q=${encodeURIComponent(clean)}`)
        .then((res) => setHits(res?.results || []))
        .catch(() => setHits([]));
    }, 180);
    return () => clearTimeout(id);
  }, [q, open]);

  if (!open) return null;

  const navItems: [string, string, string | undefined][] = [
    ["Dashboard — Overview", "dashboard", undefined],
    ["Business — Sales Invoices", "business", "invoices"],
    ["Business — Quotes & Estimates", "business", "quotes"],
    ["Business — Bills to Pay", "business", "bills"],
    ["Business — Expenses", "business", "expenses"],
    ["Business — Purchase Orders", "business", "pos"],
    ["Business — Inventory & Stock", "business", "inventory"],
    ["Accounting — Bank Reconciliation", "accounting", "bank"],
    ["Accounting — Owner Treasury", "accounting", "treasury"],
    ["Accounting — Reports & GST/BAS", "accounting", "reports"],
    ["Accounting — Chart of Accounts & Journals", "accounting", "coa"],
    ["Accounting — Fixed Assets & Depreciation", "accounting", "assets"],
    ["Accounting — Lock Dates & Year-End", "accounting", "controls"],
    ["Accounting — Smart Automations", "accounting", "automations"],
    ["Payroll — Employees, Clock & Payslips", "payroll", "employees"],
    ["Contacts — Clients & Loyalty", "contacts", "clients"],
    ["Contacts — Bookings & Schedule", "contacts", "bookings"],
    ["Settings — Country Presets, Brand & Security", "settings", "universal"],
  ];

  const clean = q.trim().toLowerCase();
  const filteredNav = navItems.filter(([label]) => !clean || label.toLowerCase().includes(clean)).slice(0, 8);

  return (
    <Modal title="Quick Jump & Ledger Search (⌘K)" onClose={onClose} wide>
      <div className="x-modal-body">
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 14 }}>
          <IconSearch size={16} />
          <input
            autoFocus
            className="x-input"
            placeholder="Search invoices, bills, clients, accounts, or jump to a page..."
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </div>

        {!clean && (
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 14 }}>
            <button type="button" className="x-chip" onClick={() => { onClose(); onQuickAction("invoice"); }}>
              + New Invoice
            </button>
            <button type="button" className="x-chip" onClick={() => { onClose(); onQuickAction("bill"); }}>
              + New Bill
            </button>
            <button type="button" className="x-chip" onClick={() => { onClose(); onQuickAction("expense"); }}>
              + Record Expense
            </button>
            <button type="button" className="x-chip" onClick={() => { onClose(); onQuickAction("copilot"); }}>
              Ask AI Assistant
            </button>
          </div>
        )}

        {hits.length > 0 && (
          <div style={{ marginBottom: 14 }}>
            <div className="x-label" style={{ marginBottom: 6 }}>Live Ledger Matches</div>
            {hits.slice(0, 6).map((h, i) => (
              <button
                key={i}
                type="button"
                className="x-q-row"
                onClick={() => {
                  onClose();
                  if (h.kind === "invoice" || h.kind === "bill") onNavigate("business", h.kind === "bill" ? "bills" : "invoices");
                  else if (h.kind === "client") onNavigate("contacts", "clients");
                  else onNavigate("accounting", "coa");
                }}
              >
                <div>
                  <strong style={{ display: "block", fontSize: 13 }}>{h.title || h.label}</strong>
                  <span className="x-label">{h.subtitle || h.kind}</span>
                </div>
                <span className="x-pill blue">{h.kind}</span>
              </button>
            ))}
          </div>
        )}

        <div className="x-label" style={{ marginBottom: 6 }}>Pages &amp; Workflows</div>
        {filteredNav.map(([label, tab, sub]) => (
          <button
            key={label}
            type="button"
            className="x-q-row"
            onClick={() => {
              onClose();
              onNavigate(tab, sub);
            }}
          >
            <strong style={{ fontSize: 13 }}>{label}</strong>
            <span className="x-label">Open →</span>
          </button>
        ))}
      </div>
    </Modal>
  );
}
