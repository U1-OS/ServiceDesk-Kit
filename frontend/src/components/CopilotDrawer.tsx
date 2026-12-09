import React, { useEffect, useState } from "react";
import { api, fmtDateTime } from "../api";
import { IconCheck, IconClose, IconRefresh, IconShield, IconSparkle } from "./Icons";
import { RouteId } from "./nav";
import { Badge, ErrorBanner } from "./StateNotice";

type Msg = {
  role: "user" | "ai";
  text: string;
  data_mode?: string;
  explanation?: string;
  records_used?: any[];
  sql_citations?: any[];
  assumptions?: string[];
  data_gaps?: string[];
  refused?: boolean;
  citations?: { label: string; view: string }[];
  actions?: { type: string; label: string; view?: string; action_id?: number; payload?: any }[];
};

const ROUTE_MAP: Record<string, RouteId> = {
  home: "dashboard",
  dashboard: "dashboard",
  finance: "invoices",
  invoices: "invoices",
  bills: "bills",
  payments: "payments",
  expenses: "expenses",
  accounting: "bank_rec",
  exceptions: "bank_rec",
  treasury: "cash_flow",
  cash_flow: "cash_flow",
  tax_summary: "tax_summary",
  reports: "pnl",
  roster: "payroll",
  timesheets: "payroll",
  payroll: "payroll",
  clients: "contacts",
  people: "contacts",
  contacts: "contacts",
  schedule: "contacts",
  settings: "settings",
  onboarding: "onboarding",
};

const QUICK_PROMPTS = [
  "How much profit did I make this month?",
  "Find all overdue invoices",
  "Check for duplicate transactions",
  "Flag unusual expenses",
  "Forecast my 30-day cash flow",
  "What is my GST liability?",
  "Prepare an invoice for $250",
];

export function CopilotDrawer({
  open,
  onClose,
  onNavigate,
  onToast,
  onLedgerChanged,
}: {
  open: boolean;
  onClose: () => void;
  onNavigate: (route: RouteId, sub?: string) => void;
  onToast: (msg: string, bad?: boolean) => void;
  onLedgerChanged?: () => void;
}) {
  const [msgs, setMsgs] = useState<Msg[]>([
    {
      role: "ai",
      text: "Ask about profitability, overdue invoices, exceptions, cash flow, GST, or ask me to draft a change proposal for approval. Every answer includes records used, SQL filters, assumptions, and any data gaps.",
    },
  ]);
  const [actionsList, setActionsList] = useState<any[]>([]);
  const [actionsErr, setActionsErr] = useState("");
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);

  function renderRichText(raw: string) {
    const parts = String(raw || "").split(/(\*\*[^*]+\*\*)/g);
    return parts.map((part, idx) => {
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
        return <strong key={idx}>{part.slice(2, -2)}</strong>;
      }
      return <React.Fragment key={idx}>{part}</React.Fragment>;
    });
  }

  async function loadProposals() {
    try {
      const res = await api("/api/copilot/actions");
      setActionsList(res?.actions || []);
      setActionsErr("");
    } catch (err: any) {
      setActionsErr(err?.message || "Failed to load action proposals");
    }
  }

  useEffect(() => {
    if (!open) return;
    loadProposals();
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
          text: res.answer || "Completed query.",
          data_mode: res.data_mode,
          explanation: res.explanation,
          records_used: res.records_used || [],
          sql_citations: res.sql_citations || [],
          assumptions: res.assumptions || [],
          data_gaps: res.data_gaps || [],
          refused: Boolean(res.refused),
          citations: res.citations || [],
          actions: res.actions || [],
        },
      ]);
      loadProposals();
      if (res.auto_navigate) {
        const dest = ROUTE_MAP[res.auto_navigate];
        if (dest) onNavigate(dest);
      }
    } catch (err: any) {
      setMsgs((m) => [...m, { role: "ai", text: `Query error: ${err?.message || "Unable to query ledger."}` }]);
    } finally {
      setBusy(false);
    }
  }

  async function mutateProposal(actionId: number, op: "approve" | "reject" | "rollback") {
    setBusy(true);
    try {
      const res = await api(`/api/copilot/actions/${actionId}/${op}`, { method: "POST" });
      const entityId = res.result?.entity_id || res.applied_id || "";
      const entityType = res.result?.entity_type || res.applied_entity || "change";
      onToast(
        op === "approve"
          ? `Approved & applied (${entityType}${entityId ? ` #${entityId}` : ""}).`
          : op === "reject"
            ? "Proposal rejected."
            : "Approved change rolled back cleanly."
      );
      await loadProposals();
      onLedgerChanged?.();
    } catch (err: any) {
      onToast(err?.message || `Could not ${op} proposal.`, true);
    } finally {
      setBusy(false);
    }
  }

  function handleViewAction(act: NonNullable<Msg["actions"]>[number]) {
    if (act.type === "navigate" && act.view) {
      onNavigate(ROUTE_MAP[act.view] || "dashboard");
    }
  }

  return (
    <div className="sd-backdrop" onClick={onClose} role="presentation" style={{ justifyContent: "flex-end", padding: 0 }}>
      <aside
        className="sd-drawer"
        role="dialog"
        aria-modal="true"
        aria-label="Evidence-Based AI Copilot"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="sd-drawer-head">
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <IconSparkle size={18} />
            <div>
              <strong style={{ display: "block", fontSize: 15 }}>Evidence-Based Copilot</strong>
              <span style={{ fontSize: 11.5, color: "var(--muted)" }}>
                SQL citations · Proposes before mutating · Rollback ready
              </span>
            </div>
          </div>
          <button type="button" className="sd-btn icon sm" onClick={onClose} aria-label="Close Copilot">
            <IconClose size={14} />
          </button>
        </div>

        <div style={{ padding: "8px 16px", borderBottom: "1px solid var(--line)", background: "var(--surface-2)" }}>
          <div className="sd-chip-row">
            {QUICK_PROMPTS.map((q) => (
              <button key={q} type="button" className="sd-chip" onClick={() => ask(q)} disabled={busy}>
                {q}
              </button>
            ))}
          </div>
        </div>

        <div className="sd-drawer-body" style={{ display: "grid", gap: 12, alignContent: "start" }}>
          {actionsErr && <ErrorBanner message={actionsErr} onRetry={loadProposals} />}

          {actionsList.filter((a) => a.status === "proposed" || a.status === "approved" || a.status === "applied").slice(0, 5).map((p) => (
            <div
              key={p.id}
              style={{
                padding: 12,
                borderRadius: 8,
                border: "1px solid var(--accent)",
                background: "var(--surface-2)",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 6 }}>
                <strong style={{ fontSize: 13 }}>
                  <IconShield size={13} /> Proposal #{p.id}: {p.action_type}
                </strong>
                <Badge tone={p.status === "proposed" ? "amber" : "emerald"}>{p.status}</Badge>
              </div>
              <div style={{ fontSize: 12.5, marginBottom: 6 }}>{p.summary}</div>
              <pre
                className="mono"
                style={{
                  fontSize: 11,
                  padding: 8,
                  borderRadius: 6,
                  background: "var(--surface)",
                  border: "1px solid var(--line)",
                  overflowX: "auto",
                  margin: "0 0 8px",
                }}
              >
                {JSON.stringify(p.payload || {}, null, 2)}
              </pre>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {p.status === "proposed" && (
                  <>
                    <button
                      type="button"
                      className="sd-btn emerald sm"
                      disabled={busy}
                      onClick={() => mutateProposal(p.id, "approve")}
                    >
                      <IconCheck size={13} /> Approve &amp; Apply
                    </button>
                    <button
                      type="button"
                      className="sd-btn sm"
                      disabled={busy}
                      onClick={() => mutateProposal(p.id, "reject")}
                    >
                      Reject
                    </button>
                  </>
                )}
                {(p.status === "approved" || p.status === "applied") && (
                  <button
                    type="button"
                    className="sd-btn danger sm"
                    disabled={busy}
                    onClick={() => mutateProposal(p.id, "rollback")}
                  >
                    <IconRefresh size={13} /> Rollback Applied Change
                  </button>
                )}
              </div>
            </div>
          ))}

          {msgs.map((m, idx) => (
            <div
              key={idx}
              style={{
                padding: 12,
                borderRadius: 10,
                background: m.role === "user" ? "var(--accent-soft)" : "var(--surface-2)",
                border: "1px solid var(--line)",
                justifySelf: m.role === "user" ? "end" : "stretch",
                maxWidth: m.role === "user" ? "88%" : "100%",
              }}
            >
              {m.data_mode && (
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                  <Badge tone={m.data_mode === "demo_fictional" ? "amber" : "emerald"}>
                    {m.data_mode === "demo_fictional" ? "Demo (Fictional Data)" : "Live Database"}
                  </Badge>
                  {m.refused && <Badge tone="red">Unverified / External Blocked</Badge>}
                </div>
              )}

              <div style={{ whiteSpace: "pre-line", fontSize: 13 }}>{renderRichText(m.text)}</div>

              {m.explanation && (
                <div style={{ marginTop: 8, paddingTop: 8, borderTop: "1px solid var(--line)", fontSize: 12 }}>
                  <strong>Method:</strong> {m.explanation}
                </div>
              )}

              {m.sql_citations && m.sql_citations.length > 0 && (
                <details style={{ marginTop: 6, fontSize: 12 }}>
                  <summary style={{ cursor: "pointer", fontWeight: 600, color: "var(--accent)" }}>
                    Data &amp; SQL Citations ({m.sql_citations.length}) · Records Used ({m.records_used?.length || 0})
                  </summary>
                  <div style={{ marginTop: 6, display: "grid", gap: 4 }}>
                    {m.sql_citations.map((sc: any, i: number) => (
                      <div key={i} className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>
                        [{sc.source}] WHERE {sc.filter} ({sc.rows_matched} rows)
                      </div>
                    ))}
                    {(m.records_used || []).slice(0, 6).map((ru: any, i: number) => (
                      <div key={i} style={{ fontSize: 11.5 }}>
                        • {ru.table} {ru.id ? `#${ru.id}` : ""}: <strong>{ru.label}</strong> ({ru.date || ""})
                      </div>
                    ))}
                  </div>
                </details>
              )}

              {m.data_gaps && m.data_gaps.length > 0 && (
                <div style={{ marginTop: 6, fontSize: 11.5, color: "var(--amber)" }}>
                  <strong>Data Gaps / Freshness:</strong> {m.data_gaps.join(" · ")}
                </div>
              )}

              {m.assumptions && m.assumptions.length > 0 && (
                <div style={{ marginTop: 4, fontSize: 11.5, color: "var(--muted)" }}>
                  <strong>Assumptions:</strong> {m.assumptions.join(" ")}
                </div>
              )}

              {((m.citations && m.citations.length > 0) || (m.actions && m.actions.length > 0)) && (
                <div className="sd-chip-row" style={{ marginTop: 8 }}>
                  {(m.citations || []).map((c, ci) => (
                    <button
                      key={ci}
                      type="button"
                      className="sd-chip"
                      onClick={() => onNavigate(ROUTE_MAP[c.view] || "dashboard")}
                    >
                      {c.label}
                    </button>
                  ))}
                  {(m.actions || []).filter((a) => a.type === "navigate").map((a, ai) => (
                    <button key={ai} type="button" className="sd-btn sm" onClick={() => handleViewAction(a)}>
                      {a.label}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            ask(input);
          }}
          style={{
            padding: 12,
            borderTop: "1px solid var(--line)",
            display: "flex",
            gap: 8,
            background: "var(--surface)",
          }}
        >
          <input
            className="sd-input"
            aria-label="Ask AI Copilot"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about profit, receivables, GST, or propose a draft..."
          />
          <button type="submit" className="sd-btn primary" disabled={busy}>
            {busy ? "Querying..." : "Ask"}
          </button>
        </form>
      </aside>
    </div>
  );
}
