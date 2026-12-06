import React, { useEffect, useState } from "react";
import { api, setCsrfToken, toCents } from "./api";
import { CopilotDrawer } from "./components/CopilotDrawer";
import { IconClose, IconMoon, IconPlus, IconSparkle, IconSun } from "./components/Icons";
import { AccountingPage } from "./pages/AccountingPage";
import { BusinessPage } from "./pages/BusinessPage";
import { ContactsPage } from "./pages/ContactsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LoginPage } from "./pages/LoginPage";
import { PayrollPage } from "./pages/PayrollPage";

export function App() {
  const [config, setConfig] = useState<any>(null);
  const [session, setSession] = useState<any>(null);
  const [booting, setBooting] = useState(true);
  const [tab, setTab] = useState("dashboard");
  const [subTab, setSubTab] = useState<string | undefined>(undefined);
  const [dark, setDark] = useState(() => {
    try {
      return localStorage.getItem("kit-xero-theme") === "dark";
    } catch {
      return false;
    }
  });
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [modal, setModal] = useState<"invoice" | "bill" | null>(null);
  const [clients, setClients] = useState<any[]>([]);
  const [toastMsg, setToastMsg] = useState<{ text: string; bad?: boolean } | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  // Modal form state
  const todayIso = new Date().toISOString().slice(0, 10);
  const [invClientId, setInvClientId] = useState("");
  const [invDesc, setInvDesc] = useState("");
  const [invAmt, setInvAmt] = useState("");
  const [invDue, setInvDue] = useState(todayIso);
  const [billSup, setBillSup] = useState("");
  const [billNum, setBillNum] = useState("");
  const [billAmt, setBillAmt] = useState("");
  const [billDue, setBillDue] = useState(todayIso);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    try {
      localStorage.setItem("kit-xero-theme", dark ? "dark" : "light");
    } catch {}
  }, [dark]);

  function showToast(text: string, bad = false) {
    setToastMsg({ text, bad });
    setTimeout(() => setToastMsg((cur) => (cur?.text === text ? null : cur)), 3200);
  }

  async function boot() {
    setBooting(true);
    try {
      const [cfg, me] = await Promise.all([
        api("/api/public-config").catch(() => ({ business_name: "ServiceDesk Kit" })),
        api("/api/me").catch(() => null),
      ]);
      setConfig(cfg);
      setSession(me?.user ? me : null);
      setCsrfToken(me?.csrf_token || "");
      if (me?.user && (me.user.role === "owner" || me.user.role === "manager")) {
        const ac = await api("/api/accounting/overview").catch(() => null);
        if (ac?.clients) setClients(ac.clients);
      }
    } finally {
      setBooting(false);
    }
  }

  useEffect(() => {
    boot();
  }, []);

  function navigate(nextTab: string, nextSub?: string) {
    setTab(nextTab);
    setSubTab(nextSub);
    setCreateOpen(false);
  }

  async function signOut() {
    await api("/api/logout", { method: "POST" }).catch(() => {});
    setCsrfToken("");
    setSession(null);
    setCopilotOpen(false);
  }

  async function submitInvoice(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const fid = Number(invClientId || clients[0]?.id || 0);
      await api("/api/invoices", {
        method: "POST",
        body: JSON.stringify({
          family_id: fid,
          description: invDesc || "Services rendered",
          amount_cents: toCents(invAmt),
          due_date: invDue,
          issue: true,
        }),
      });
      showToast("Invoice created and issued.");
      setModal(null);
      setInvDesc("");
      setInvAmt("");
      setRefreshKey((k) => k + 1);
    } catch (err: any) {
      showToast(err?.message || "Could not create invoice.", true);
    } finally {
      setSaving(false);
    }
  }

  async function submitBill(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await api("/api/accounting/bills", {
        method: "POST",
        body: JSON.stringify({
          supplier_name: billSup,
          bill_number: billNum,
          account_code: "6900",
          issue_date: todayIso,
          due_date: billDue,
          amount_cents: toCents(billAmt),
          note: "",
        }),
      });
      showToast("Supplier bill saved.");
      setModal(null);
      setBillSup("");
      setBillNum("");
      setBillAmt("");
      setRefreshKey((k) => k + 1);
    } catch (err: any) {
      showToast(err?.message || "Could not create bill.", true);
    } finally {
      setSaving(false);
    }
  }

  const businessName = config?.business_name || "ServiceDesk Kit";

  if (booting) {
    return (
      <div className="x-login-wrap">
        <div className="x-label">Loading {businessName}...</div>
      </div>
    );
  }

  if (!session?.user) {
    return <LoginPage businessName={businessName} isDemo={Boolean(config?.demo)} onLoggedIn={boot} />;
  }

  const user = session.user;
  const initials = `${(user.first_name || "U")[0]}${(user.last_name || "")[0] || ""}`.toUpperCase();

  return (
    <div>
      <header className="x-topbar">
        <div className="x-topbar-inner">
          <div style={{ display: "flex", alignItems: "center", gap: 12, height: "100%", minWidth: 0 }}>
            <button type="button" className="x-brand" onClick={() => navigate("dashboard")}>
              <span className="x-brand-mark">{businessName.slice(0, 1).toUpperCase()}</span>
              <span className="x-hide-sm">{businessName}</span>
            </button>
            <nav className="x-nav" aria-label="Main navigation">
              {[
                ["dashboard", "Dashboard"],
                ["business", "Business"],
                ["accounting", "Accounting"],
                ["payroll", "Payroll"],
                ["contacts", "Contacts"],
              ].map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  className={`x-nav-btn ${tab === id ? "active" : ""}`}
                  onClick={() => navigate(id)}
                >
                  {label}
                </button>
              ))}
            </nav>
          </div>

          <div className="x-top-actions">
            <div className="x-menu-wrap">
              <button
                type="button"
                className="x-icon-btn solid"
                onClick={() => setCreateOpen((o) => !o)}
                aria-label="Quick create"
                title="Create new"
              >
                <IconPlus size={16} />
              </button>
              {createOpen && (
                <div className="x-dropdown">
                  <button type="button" onClick={() => { setCreateOpen(false); setModal("invoice"); }}>
                    + New Invoice
                  </button>
                  <button type="button" onClick={() => { setCreateOpen(false); setModal("bill"); }}>
                    + New Supplier Bill
                  </button>
                  <button type="button" onClick={() => navigate("accounting", "controls")}>
                    Accounting Controls
                  </button>
                  <button type="button" onClick={() => { window.location.href = "/classic"; }}>
                    Classic Full Portal
                  </button>
                </div>
              )}
            </div>

            <button
              type="button"
              className="x-icon-btn"
              onClick={() => setCopilotOpen((o) => !o)}
              title="AI Business Assistant"
            >
              <IconSparkle size={15} />
              <span className="x-hide-sm">Ask AI</span>
            </button>

            <button
              type="button"
              className="x-icon-btn"
              onClick={() => setDark((d) => !d)}
              title={dark ? "Switch to light mode" : "Switch to dark mode"}
              aria-label="Toggle theme"
            >
              {dark ? <IconSun size={16} /> : <IconMoon size={16} />}
            </button>

            <button
              type="button"
              className="x-icon-btn"
              onClick={signOut}
              title={`Sign out (${user.email})`}
            >
              <span className="x-avatar">{initials}</span>
            </button>
          </div>
        </div>
      </header>

      <main className="x-main">
        {tab === "dashboard" && (
          <DashboardPage
            key={refreshKey}
            businessName={businessName}
            onNavigate={navigate}
            onOpenNewInvoice={() => setModal("invoice")}
            onOpenNewBill={() => setModal("bill")}
          />
        )}
        {tab === "business" && (
          <BusinessPage
            initialSub={subTab || "invoices"}
            onOpenNewInvoice={() => setModal("invoice")}
            onOpenNewBill={() => setModal("bill")}
            onToast={showToast}
            refreshKey={refreshKey}
          />
        )}
        {tab === "accounting" && <AccountingPage initialSub={subTab || "reports"} onToast={showToast} />}
        {tab === "payroll" && <PayrollPage />}
        {tab === "contacts" && <ContactsPage />}
      </main>

      <CopilotDrawer
        open={copilotOpen}
        onClose={() => setCopilotOpen(false)}
        onNavigate={(t) => navigate(t)}
        onToast={showToast}
      />

      {modal === "invoice" && (
        <div className="x-backdrop" onClick={() => setModal(null)}>
          <div className="x-modal" onClick={(e) => e.stopPropagation()}>
            <div className="x-modal-head">
              <h2>New Invoice</h2>
              <button type="button" className="x-btn sm" onClick={() => setModal(null)}><IconClose size={14} /></button>
            </div>
            <form onSubmit={submitInvoice}>
              <div className="x-modal-body">
                <div className="x-field">
                  <label>Client</label>
                  <select
                    className="x-select"
                    value={invClientId || String(clients[0]?.id || "")}
                    onChange={(e) => setInvClientId(e.target.value)}
                    required
                  >
                    {clients.map((c) => (
                      <option key={c.id} value={c.id}>
                        {`${c.first_name || ""} ${c.last_name || ""}`.trim() || c.email}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="x-field">
                  <label>Description</label>
                  <input className="x-input" required value={invDesc} onChange={(e) => setInvDesc(e.target.value)} placeholder="Consulting / Services" />
                </div>
                <div className="x-form-row">
                  <div className="x-field">
                    <label>Amount</label>
                    <input className="x-input" required inputMode="decimal" value={invAmt} onChange={(e) => setInvAmt(e.target.value)} placeholder="250.00" />
                  </div>
                  <div className="x-field">
                    <label>Due Date</label>
                    <input className="x-input" type="date" required value={invDue} onChange={(e) => setInvDue(e.target.value)} />
                  </div>
                </div>
              </div>
              <div className="x-modal-foot">
                <button type="button" className="x-btn" onClick={() => setModal(null)}>Cancel</button>
                <button type="submit" className="x-btn primary" disabled={saving}>{saving ? "Saving..." : "Create & Issue"}</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {modal === "bill" && (
        <div className="x-backdrop" onClick={() => setModal(null)}>
          <div className="x-modal" onClick={(e) => e.stopPropagation()}>
            <div className="x-modal-head">
              <h2>New Supplier Bill</h2>
              <button type="button" className="x-btn sm" onClick={() => setModal(null)}><IconClose size={14} /></button>
            </div>
            <form onSubmit={submitBill}>
              <div className="x-modal-body">
                <div className="x-form-row">
                  <div className="x-field">
                    <label>Supplier</label>
                    <input className="x-input" required value={billSup} onChange={(e) => setBillSup(e.target.value)} placeholder="Supplier name" />
                  </div>
                  <div className="x-field">
                    <label>Bill Number</label>
                    <input className="x-input" value={billNum} onChange={(e) => setBillNum(e.target.value)} placeholder="INV-1042" />
                  </div>
                </div>
                <div className="x-form-row">
                  <div className="x-field">
                    <label>Amount</label>
                    <input className="x-input" required inputMode="decimal" value={billAmt} onChange={(e) => setBillAmt(e.target.value)} placeholder="120.00" />
                  </div>
                  <div className="x-field">
                    <label>Due Date</label>
                    <input className="x-input" type="date" required value={billDue} onChange={(e) => setBillDue(e.target.value)} />
                  </div>
                </div>
              </div>
              <div className="x-modal-foot">
                <button type="button" className="x-btn" onClick={() => setModal(null)}>Cancel</button>
                <button type="submit" className="x-btn primary" disabled={saving}>{saving ? "Saving..." : "Save Bill"}</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {toastMsg && <div className={`x-toast ${toastMsg.bad ? "bad" : ""}`}>{toastMsg.text}</div>}
    </div>
  );
}
