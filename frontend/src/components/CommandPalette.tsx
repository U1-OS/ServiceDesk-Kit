import React, { useEffect, useState } from "react";
import { api } from "../api";
import { IconSearch } from "./Icons";
import { Modal } from "./Modal";
import { ALL_NAV_ITEMS, RouteId } from "./nav";

export function CommandPalette({
  open,
  role,
  onClose,
  onNavigate,
  onQuickAction,
}: {
  open: boolean;
  role: string;
  onClose: () => void;
  onNavigate: (route: RouteId, sub?: string) => void;
  onQuickAction: (action: "invoice" | "bill" | "expense" | "copilot") => void;
}) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<any[]>([]);
  const [searchErr, setSearchErr] = useState("");

  useEffect(() => {
    if (!open) {
      setQ("");
      setHits([]);
      setSearchErr("");
      return;
    }
    const clean = q.trim();
    if (clean.length < 2) {
      setHits([]);
      setSearchErr("");
      return;
    }
    const ac = new AbortController();
    const id = setTimeout(() => {
      api(`/api/accounting/search?q=${encodeURIComponent(clean)}`, { signal: ac.signal })
        .then((res) => {
          setHits(res?.results || []);
          setSearchErr("");
        })
        .catch((err) => {
          if (err?.name !== "AbortError") setSearchErr(err?.message || "Search failed");
        });
    }, 180);
    return () => {
      clearTimeout(id);
      ac.abort();
    };
  }, [q, open]);

  if (!open) return null;

  const clean = q.trim().toLowerCase();
  const visibleRoutes = ALL_NAV_ITEMS.filter((item) => item.roles.includes(role as any));
  const filteredNav = visibleRoutes
    .filter((item) => !clean || `${item.section} ${item.label} ${item.keywords || ""}`.toLowerCase().includes(clean))
    .slice(0, 9);

  function mapHitRoute(hit: any): RouteId {
    if (hit.type === "bill") return "bills";
    if (hit.type === "quote") return "quotes";
    if (hit.type === "account") return "tax_summary";
    if (hit.type === "client") return "contacts";
    return "invoices";
  }

  return (
    <Modal title="Command Search & Quick Jump (⌘K)" onClose={onClose} wide>
      <div className="sd-modal-body">
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 14 }}>
          <IconSearch size={16} />
          <input
            autoFocus
            className="sd-input"
            aria-label="Search ledger records or workspace pages"
            placeholder="Search invoices, bills, clients, accounts, or jump to any view..."
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </div>

        {!clean && (
          <div className="sd-chip-row" style={{ marginBottom: 14 }}>
            <button type="button" className="sd-chip" onClick={() => { onClose(); onQuickAction("invoice"); }}>
              + New Invoice
            </button>
            <button type="button" className="sd-chip" onClick={() => { onClose(); onQuickAction("bill"); }}>
              + New Bill
            </button>
            <button type="button" className="sd-chip" onClick={() => { onClose(); onQuickAction("expense"); }}>
              + Record Expense
            </button>
            <button type="button" className="sd-chip" onClick={() => { onClose(); onQuickAction("copilot"); }}>
              Ask AI Copilot
            </button>
          </div>
        )}

        {searchErr && (
          <div className="sd-alert error" style={{ marginBottom: 12 }}>
            <span>{searchErr}</span>
          </div>
        )}

        {hits.length > 0 && (
          <div style={{ marginBottom: 14 }}>
            <div className="sd-label" style={{ marginBottom: 6 }}>Live Ledger Matches</div>
            <div style={{ display: "grid", gap: 4 }}>
              {hits.slice(0, 6).map((h, i) => (
                <button
                  key={`${h.type}-${h.id}-${i}`}
                  type="button"
                  className="sd-btn ghost"
                  style={{ width: "100%", justifyContent: "space-between" }}
                  onClick={() => {
                    onNavigate(mapHitRoute(h));
                    onClose();
                  }}
                >
                  <span>
                    <strong style={{ textTransform: "capitalize" }}>{h.type}:</strong> {h.label}
                  </span>
                  <span style={{ color: "var(--muted)", fontSize: 12 }}>{h.sub || ""}</span>
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="sd-label" style={{ marginBottom: 6 }}>Workspace Navigation</div>
        <div style={{ display: "grid", gap: 4 }}>
          {filteredNav.map((item) => (
            <button
              key={item.id}
              type="button"
              className="sd-btn ghost"
              style={{ width: "100%", justifyContent: "space-between" }}
              onClick={() => {
                onNavigate(item.id);
                onClose();
              }}
            >
              <span>{item.section} / <strong>{item.label}</strong></span>
              <span style={{ fontSize: 12, color: "var(--muted)" }}>Open</span>
            </button>
          ))}
        </div>
      </div>
    </Modal>
  );
}
