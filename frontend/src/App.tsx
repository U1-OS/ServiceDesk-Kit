import React, { useEffect, useRef, useState } from "react";
import { api, setCsrfToken, toCents } from "./api";
import { CommandPalette } from "./components/CommandPalette";
import { CopilotDrawer } from "./components/CopilotDrawer";
import { IconMoon, IconPlus, IconSearch, IconSparkle, IconSun } from "./components/Icons";
import { Modal } from "./components/Modal";
import { AccountingPage } from "./pages/AccountingPage";
import { BusinessPage } from "./pages/BusinessPage";
import { ContactsPage } from "./pages/ContactsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LoginPage } from "./pages/LoginPage";
import { PayrollPage } from "./pages/PayrollPage";
import { SettingsPage } from "./pages/SettingsPage";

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
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [modal, setModal] = useState<"invoice" | "bill" | "expense" | null>(null);
  const [clients, setClients] = useState<any[]>([]);
  const [toastMsg, setToastMsg] = useState<{ text: string; bad?: boolean } | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const prevUidRef = useRef<number | null>(null);

  // Global Quick-Create form state
  const todayIso = new Date().toISOString().slice(0, 10);
  const [invClientId, setInvClientId] = useState("");
  const [invDesc, setInvDesc] = useState("");
  const [invAmt, setInvAmt] = useState("");
  const [invDue, setInvDue] = useState(todayIso);

  const [billSup, setBillSup] = useState("");
  const [billNum, setBillNum] = useState("");
  const [billAmt, setBillAmt] = useState("");
  const [billDue, setBillDue] = useState(todayIso);

  const [expSup, setExpSup] = useState("");
  const [expCat, setExpCat] = useState("general");
  const [expDesc, setExpDesc] = useState("");
  const [expAmt, setExpAmt] = useState("");

  const [saving, setSaving] = useState(false);

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    try {
      localStorage.setItem("kit-xero-theme", dark ? "dark" : "light");
    } catch {}
  }, [dark]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function showToast(text: string, bad = false) {
    setToastMsg({ text, bad });
    setTimeout(() => setToastMsg((cur) => (cur?.text === text ? null : cur)), 3400);
  }

  async function boot() {
    setBooting(true);
    try {
      // /api/session returns HTTP 200 { signed_in: false } calmly with zero 401 console spam
      const [cfg, sess] = await Promise.all([
        api("/api/public-config").catch(() => ({ business_name: "ServiceDesk Kit" })),
        api("/api/session").catch(() => ({ signed_in: false })),
      ]);
      setConfig(cfg);
      if (sess?.signed_in && sess?.user) {
        setSession(sess);
        setCsrfToken(sess.csrf_token || "");
        const role = sess.user.role;
        const ready = Boolean(sess.mfa?.verified || sess.next === "ready");
        if (prevUidRef.current !== sess.user.id) {
          prevUidRef.current = sess.user.id;
          setSubTab(undefined);
          if (role === "staff") setTab("payroll");
          else if (role === "family") setTab("business");
          else setTab("dashboard");
        }
        if (role !== "staff" && role !== "family" && ready) {
          const ac = await api("/api/accounting/overview").catch(() => null);
          if (ac?.clients) setClients(ac.clients);
        }
      } else {
        setSession(null);
        setCsrfToken("");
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
    setUserMenuOpen(false);
  }

  async function signOut() {
    await api("/api/logout", { method: "POST" }).catch(() => {});
    prevUidRef.current = null;
    setCsrfToken("");
    setSession(null);
    setCopilotOpen(false);
    setUserMenuOpen(false);
    setTab("dashboard");
    setSubTab(undefined);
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
        }),
      });
      showToast("Draft invoice created.");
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

  async function submitExpense(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await api("/api/expenses", {
        method: "POST",
        body: JSON.stringify({
          spent_on: todayIso,
          supplier: expSup,
          category: expCat,
          description: expDesc,
          amount_cents: toCents(expAmt),
          includes_tax: true,
        }),
      });
      showToast("Expense recorded.");
      setModal(null);
      setExpSup("");
      setExpDesc("");
      setExpAmt("");
      setRefreshKey((k) => k + 1);
    } catch (err: any) {
      showToast(err?.message || "Could not record expense.", true);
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

  // Require full MFA verification before entering workspace
  const mfaReady = Boolean(session?.mfa?.verified || session?.next === "ready");
  if (!session?.user || !mfaReady) {
    return <LoginPage businessName={businessName} isDemo={Boolean(config?.demo)} onLoggedIn={boot} onSignOut={signOut} session={session} />;
  }

  const user = session.user;
  const isOwner = user.role === "owner";
  const isManager = user.role === "owner" || user.role === "manager";
  const initials = `${(user.first_name || "U")[0]}${(user.last_name || "")[0] || ""}`.toUpperCase();

  const navTabs: [string, string][] = isManager
    ? [
        ["dashboard", "Dashboard"],
        ["business", "Business"],
        ["accounting", "Accounting"],
        ["payroll", "Payroll"],
        ["contacts", "Contacts"],
      ]
    : user.role === "staff"
      ? [
          ["payroll", "Team & Shifts"],
          ["contacts", "Bookings"],
        ]
      : [
          ["business", "My Invoices"],
          ["contacts", "Bookings"],
        ];

  return (
    <div>
      <header className="x-topbar">
        <div className="x-topbar-inner">
          <div className="x-topbar-left">
            <button type="button" className="x-brand" onClick={() => navigate(isManager ? "dashboard" : navTabs[0][0])}>
              <span className="x-brand-mark">{businessName.slice(0, 1).toUpperCase()}</span>
              <span className="x-hide-sm">{businessName}</span>
            </button>
            <nav className="x-nav" aria-label="Main navigation">
              {navTabs.map(([id, label]) => (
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
            {isManager && (
              <button
                type="button"
                className="x-icon-btn solid"
                onClick={() => setPaletteOpen(true)}
                aria-label="Search and jump"
                title="Search ledger (⌘K)"
              >
                <IconSearch size={15} />
                <span className="x-hide-md">Search</span>
                <span className="x-kbd x-hide-md">⌘K</span>
              </button>
            )}

            {isManager && (
              <div className="x-menu-wrap">
                <button
                  type="button"
                  className="x-icon-btn solid"
                  onClick={() => { setCreateOpen((o) => !o); setUserMenuOpen(false); }}
                  aria-label="Quick create"
                  title="Create new"
                >
                  <IconPlus size={16} />
                </button>
                {createOpen && (
                  <div className="x-dropdown">
                    <button type="button" onClick={() => { setCreateOpen(false); setModal("invoice"); }}>+ New Invoice</button>
                    <button type="button" onClick={() => { setCreateOpen(false); setModal("bill"); }}>+ New Supplier Bill</button>
                    <button type="button" onClick={() => { setCreateOpen(false); setModal("expense"); }}>+ Record Expense</button>
                    <hr />
                    <button type="button" onClick={() => navigate("settings", "universal")}>Settings &amp; Presets</button>
                    <button type="button" onClick={() => { window.location.href = "/classic"; }}>Classic Full Portal</button>
                  </div>
                )}
              </div>
            )}

            {isManager && (
              <button
                type="button"
                className="x-icon-btn"
                onClick={() => setCopilotOpen((o) => !o)}
                title="AI Business Assistant"
              >
                <IconSparkle size={15} />
                <span className="x-hide-sm">Ask AI</span>
              </button>
            )}

            <button
              type="button"
              className="x-icon-btn"
              onClick={() => setDark((d) => !d)}
              title={dark ? "Switch to light mode" : "Switch to dark mode"}
              aria-label="Toggle theme"
            >
              {dark ? <IconSun size={16} /> : <IconMoon size={16} />}
            </button>

            <div className="x-menu-wrap">
              <button
                type="button"
                className="x-icon-btn"
                onClick={() => { setUserMenuOpen((o) => !o); setCreateOpen(false); }}
                aria-label="Account menu"
              >
                <span className="x-avatar">{initials}</span>
              </button>
              {userMenuOpen && (
                <div className="x-dropdown">
                  <div style={{ padding: "6px 10px" }}>
                    <strong style={{ display: "block", fontSize: 13 }}>{user.first_name} {user.last_name}</strong>
                    <span className="x-label">{user.email} · {user.role}</span>
                  </div>
                  <hr />
                  {isManager && <button type="button" onClick={() => navigate("settings", "universal")}>Settings &amp; Security</button>}
                  <button type="button" onClick={() => { window.location.href = "/classic"; }}>Open Classic Portal</button>
                  <button type="button" style={{ color: "var(--red)" }} onClick={signOut}>Sign out</button>
                </div>
              )}
            </div>
          </div>
        </div>
      </header>

      <main className="x-main">
        {tab === "dashboard" && isManager && (
          <DashboardPage
            key={refreshKey}
            businessName={businessName}
            onNavigate={navigate}
            onOpenModal={(k) => setModal(k)}
          />
        )}
        {tab === "business" && (
          <BusinessPage
            initialSub={subTab || "invoices"}
            isOwner={isOwner}
            onOpenModal={(k) => setModal(k)}
            onToast={showToast}
            refreshKey={refreshKey}
          />
        )}
        {tab === "accounting" && isManager && (
          <AccountingPage initialSub={subTab || "bank"} isOwner={isOwner} onToast={showToast} />
        )}
        {tab === "payroll" && (
          <PayrollPage isOwner={isOwner} canManage={isManager} onToast={showToast} />
        )}
        {tab === "contacts" && (
          <ContactsPage initialSub={subTab || "clients"} onToast={showToast} onNavigate={navigate} />
        )}
        {tab === "settings" && isManager && (
          <SettingsPage isOwner={isOwner} onToast={showToast} />
        )}
      </main>

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onNavigate={navigate}
        onQuickAction={(act) => {
          if (act === "copilot") setCopilotOpen(true);
          else setModal(act);
        }}
      />

      {isManager && (
        <CopilotDrawer
          open={copilotOpen}
          onClose={() => setCopilotOpen(false)}
          onNavigate={navigate}
          onToast={showToast}
        />
      )}

      {modal === "invoice" && (
        <Modal title="New Invoice" onClose={() => setModal(null)}>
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
              <button type="submit" className="x-btn primary" disabled={saving}>{saving ? "Saving..." : "Create Draft Invoice"}</button>
            </div>
          </form>
        </Modal>
      )}

      {modal === "bill" && (
        <Modal title="New Supplier Bill" onClose={() => setModal(null)}>
          <form onSubmit={submitBill}>
            <div className="x-modal-body">
              <div className="x-form-row">
                <div className="x-field">
                  <label>Supplier</label>
                  <input className="x-input" required value={billSup} onChange={(e) => setBillSup(e.target.value)} placeholder="Supplier name" />
                </div>
                <div className="x-field">
                  <label>Bill Number</label>
                  <input className="x-input" value={billNum} onChange={(e) => setBillNum(e.target.value)} placeholder="SUP-1042" />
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
        </Modal>
      )}

      {modal === "expense" && (
        <Modal title="Record Business Expense" onClose={() => setModal(null)}>
          <form onSubmit={submitExpense}>
            <div className="x-modal-body">
              <div className="x-form-row">
                <div className="x-field">
                  <label>Supplier</label>
                  <input className="x-input" required value={expSup} onChange={(e) => setExpSup(e.target.value)} placeholder="Officeworks / AWS" />
                </div>
                <div className="x-field">
                  <label>Category</label>
                  <select className="x-select" value={expCat} onChange={(e) => setExpCat(e.target.value)}>
                    <option value="general">General</option>
                    <option value="supplies">Supplies</option>
                    <option value="software">Software</option>
                    <option value="rent">Rent &amp; Utilities</option>
                    <option value="travel">Travel</option>
                  </select>
                </div>
              </div>
              <div className="x-form-row">
                <div className="x-field">
                  <label>Description</label>
                  <input className="x-input" value={expDesc} onChange={(e) => setExpDesc(e.target.value)} placeholder="What was purchased?" />
                </div>
                <div className="x-field">
                  <label>Amount (incl. tax)</label>
                  <input className="x-input" required inputMode="decimal" value={expAmt} onChange={(e) => setExpAmt(e.target.value)} placeholder="85.00" />
                </div>
              </div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setModal(null)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={saving}>{saving ? "Saving..." : "Save Expense"}</button>
            </div>
          </form>
        </Modal>
      )}

      {toastMsg && <div className={`x-toast ${toastMsg.bad ? "bad" : ""}`} role="status">{toastMsg.text}</div>}
    </div>
  );
}
