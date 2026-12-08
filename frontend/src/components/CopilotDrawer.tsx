import React, { useEffect, useState } from "react";
import { api } from "../api";
import { IconClose, IconSparkle } from "./Icons";

type Msg = {
  role: "user" | "ai";
  text: string;
  citations?: { label: string; view: string }[];
  actions?: { type: string; label: string; view?: string; payload?: any }[];
};

const VIEW_MAP: Record<string, [string, string | undefined]> = {
  home: ["dashboard", undefined],
  finance: ["business", "invoices"],
  accounting: ["accounting", "bank"],
  treasury: ["accounting", "treasury"],
  roster: ["payroll", "employees"],
  timesheets: ["payroll", "timesheets"],
  clients: ["contacts", "clients"],
  people: ["contacts", "clients"],
  schedule: ["contacts", "bookings"],
  settings: ["settings", "universal"],
};

const QUICK_PROMPTS = [
  "How much profit did I make this month?",
  "Find all overdue invoices",
  "Check for duplicate transactions",
  "Flag unusual expenses",
  "Forecast my 30-day cash flow",
  "Prepare an invoice for $250",
];

export function CopilotDrawer({
  open,
  onClose,
  onNavigate,
  onToast,
}: {
  open: boolean;
  onClose: () => void;
  onNavigate: (tab: string, sub?: string) => void;
  onToast: (msg: string, bad?: boolean) => void;
}) {
  const [msgs, setMsgs] = useState<Msg[]>([
    {
      role: "ai",
      text: "Ask me about monthly profit, overdue invoices, duplicate expenses, cash flow forecasts, GST estimates, or draft an invoice for your approval. Every figure is queried live from your ledger.",
    },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  async function ask(q: string) {
    const clean = q.trim();
    if (!clean || busy) return;
    setInput("");
    setMsgs((m) => [...m, { role: "user", text: clean }]);
    setBusy(true);
    try {
      const res = await api("/api/copilot/ask", {
        method: "POST",
        body: JSON.stringify({ question: clean }),
      });
      setMsgs((m) => [
        ...m,
        {
          role: "ai",
          text: res.answer || "Done.",
          citations: res.citations || [],
          actions: res.actions || [],
        },
      ]);
      if (res.auto_navigate) {
        const [t, s] = VIEW_MAP[res.auto_navigate] || ["dashboard", undefined];
        onNavigate(t, s);
      }
    } catch (err: any) {
      setMsgs((m) => [...m, { role: "ai", text: err?.message || "Unable to query ledger." }]);
    } finally {
      setBusy(false);
    }
  }

  async function handleAction(act: NonNullable<Msg["actions"]>[number]) {
    if (act.type === "navigate" && act.view) {
      const [t, s] = VIEW_MAP[act.view] || ["dashboard", undefined];
      onNavigate(t, s);
      return;
    }
    if (act.type === "approve_draft_invoice" && act.payload) {
      try {
        const created = await api("/api/invoices", {
          method: "POST",
          body: JSON.stringify({
            family_id: act.payload.family_id,
            description: act.payload.description || "Draft invoice item",
            amount_cents: act.payload.amount_cents,
            notes: act.payload.due_date ? `Due target: ${act.payload.due_date}` : "",
          }),
        });
        onToast(`Draft invoice ${created?.number || ""} saved for ${act.payload.client_name}.`);
        setMsgs((m) => [
          ...m,
          {
            role: "ai",
            text: `Approved and saved draft invoice ${created?.number || ""} for ${act.payload.client_name}.`,
            actions: [{ type: "navigate", label: "Open Invoices", view: "finance" }],
          },
        ]);
      } catch (err: any) {
        onToast(err?.message || "Could not create draft invoice.", true);
      }
    }
  }

  return (
    <>
      <div className="x-drawer-backdrop" onClick={onClose} />
      <aside className="x-drawer" aria-label="AI Accounting Assistant">
      <div className="x-card-head">
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span style={{ color: "var(--brand)", display: "inline-flex" }}><IconSparkle size={18} /></span>
          <div>
            <strong style={{ display: "block", fontSize: 14 }}>AI Business Assistant</strong>
            <span className="x-label">Live SQL ledger · Approval required to post</span>
          </div>
        </div>
        <button type="button" className="x-btn sm" onClick={onClose} aria-label="Close assistant">
          <IconClose size={14} />
        </button>
      </div>

      <div className="x-drawer-msgs">
        {msgs.map((m, idx) => (
          <div key={idx} className={`x-msg ${m.role}`}>
            <div style={{ whiteSpace: "pre-line" }}>{m.text.replace(/\*\*/g, "")}</div>
            {m.citations && m.citations.length > 0 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 5, marginTop: 8 }}>
                {m.citations.map((c, ci) => (
                  <button
                    key={ci}
                    type="button"
                    className="x-chip"
                    onClick={() => {
                      const [t, s] = VIEW_MAP[c.view] || ["dashboard", undefined];
                      onNavigate(t, s);
                    }}
                  >
                    {c.label}
                  </button>
                ))}
              </div>
            )}
            {m.actions && m.actions.length > 0 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 8 }}>
                {m.actions.map((a, ai) => (
                  <button
                    key={ai}
                    type="button"
                    className={`x-btn sm ${a.type === "approve_draft_invoice" ? "primary" : ""}`}
                    onClick={() => handleAction(a)}
                  >
                    {a.label}
                  </button>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>

      <div className="x-chips">
        {QUICK_PROMPTS.map((q) => (
          <button key={q} type="button" className="x-chip" onClick={() => ask(q)}>
            {q.replace("How much profit did I make this month?", "Monthly profit")
              .replace("Find all overdue invoices", "Overdue invoices")
              .replace("Check for duplicate transactions", "Duplicates")
              .replace("Flag unusual expenses", "Unusual spend")
              .replace("Forecast my 30-day cash flow", "Cash flow")
              .replace("Prepare an invoice for $250", "Draft invoice")}
          </button>
        ))}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask(input);
        }}
        style={{ display: "flex", gap: 8, padding: 12, borderTop: "1px solid var(--line)" }}
      >
        <input
          className="x-input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about profit, overdue invoices, cash flow..."
          disabled={busy}
        />
        <button type="submit" className="x-btn primary" disabled={busy}>
          {busy ? "..." : "Ask"}
        </button>
      </form>
    </aside>
    </>
  );
}
