import React, { useCallback, useEffect, useRef, useState } from "react";
import { api, setCsrfToken, toCents } from "./api";
import { CommandPalette } from "./components/CommandPalette";
import { CopilotDrawer } from "./components/CopilotDrawer";
import { Modal } from "./components/Modal";
import { RouteId } from "./components/nav";
import { SidebarShell } from "./components/SidebarShell";
import { TransactionEvidenceDrawer, EvidenceTarget } from "./components/TransactionEvidenceDrawer";
import {
  AuditLogView,
  BackupsView,
  IntegrationsView,
  SettingsView,
  UsersRolesView,
} from "./pages/AdminPages";
import { ContactsPage } from "./pages/ContactsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LoginPage } from "./pages/LoginPage";
import {
  BankRecView,
  BillsView,
  ExpensesView,
  InvoicesView,
  PaymentsView,
  VALID_EXPENSE_CATEGORIES,
} from "./pages/MoneyPages";
import {
  FixedAssetsView,
  OnboardingWizardView,
  PurchaseOrdersView,
  QuotesView,
} from "./pages/OperationsPages";
import { PayrollPage } from "./pages/PayrollPage";
import {
  BalanceSheetView,
  CashFlowView,
  ProfitLossView,
  TaxSummaryView,
} from "./pages/ReportsPages";

export function App() {
  const [config, setConfig] = useState<any>(null);
  const [session, setSession] = useState<any>(null);
  const [booting, setBooting] = useState(true);
  const [bootError, setBootError] = useState("");
  const [route, setRoute] = useState<RouteId>("dashboard");
  const [subTab, setSubTab] = useState<string | undefined>(undefined);

  const [dark, setDark] = useState(() => {
    try {
      return localStorage.getItem("sd-theme") === "dark";
    } catch {
      return false;
    }
  });
  const [reducedMotion, setReducedMotion] = useState(() => {
    try {
      return localStorage.getItem("sd-motion") === "reduced";
    } catch {
      return false;
    }
  });
  const [sidebarRail, setSidebarRail] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [evidenceTarget, setEvidenceTarget] = useState<EvidenceTarget>(null);
  const [exceptionCount, setExceptionCount] = useState(0);

  const [modal, setModal] = useState<"invoice" | "bill" | "expense" | null>(null);
  const [clients, setClients] = useState<any[]>([]);
  const [toastMsg, setToastMsg] = useState<{ text: string; bad?: boolean } | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const prevUidRef = useRef<number | null>(null);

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
  const [expCat, setExpCat] = useState("other");
  const [expDesc, setExpDesc] = useState("");
  const [expAmt, setExpAmt] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    try {
      localStorage.setItem("sd-theme", dark ? "dark" : "light");
    } catch {}
  }, [dark]);

  useEffect(() => {
    document.documentElement.dataset.motion = reducedMotion ? "reduced" : "normal";
    try {
      localStorage.setItem("sd-motion", reducedMotion ? "reduced" : "normal");
    } catch {}
  }, [reducedMotion]);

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
    setTimeout(() => setToastMsg((cur) => (cur?.text === text ? null : cur)), 3600);
  }

  const boot = useCallback(async () => {
    setBooting(true);
    setBootError("");
    try {
      const [cfg, sess] = await Promise.all([api("/api/public-config"), api("/api/session")]);
      setConfig(cfg);
      if (sess?.signed_in && sess?.user) {
        setSession(sess);
        setCsrfToken(sess.csrf_token || "");
        const role = sess.user.role;
        const ready = Boolean(sess.mfa?.verified || sess.next === "ready");
        if (prevUidRef.current !== sess.user.id) {
          prevUidRef.current = sess.user.id;
          setSubTab(undefined);
          if (role === "staff") setRoute("payroll");
          else if (role === "family") setRoute("invoices");
          else setRoute("dashboard");
        }
        if ((role === "owner" || role === "manager") && ready) {
          const [ac, ex] = await Promise.all([
            api("/api/accounting/overview").catch(() => null),
            api("/api/accounting/exceptions").catch(() => null),
          ]);
          if (ac?.clients) {
            setClients(ac.clients);
            if (ac.clients.length > 0) {
              setInvClientId((cur) => cur || String(ac.clients[0].id));
            }
          }
          if (ex && typeof ex.open_count === "number") setExceptionCount(ex.open_count);
        }
      } else {
        setSession(null);
        setCsrfToken("");
      }
    } catch (err: any) {
      setBootError(err?.message || "Unable to connect to ServiceDesk Kit API.");
    } finally {
      setBooting(false);
    }
  }, []);

  useEffect(() => {
    boot();
  }, [boot]);

  function navigate(nextRoute: RouteId, nextSub?: string) {
    setRoute(nextRoute);
    setSubTab(nextSub);
    setCreateOpen(false);
    setUserMenuOpen(false);
    setMobileOpen(false);
  }

  async function signOut() {
    await api("/api/logout", { method: "POST", skipIdempotency: true }).catch(() => {});
    prevUidRef.current = null;
    setCsrfToken("");
    setSession(null);
    setCopilotOpen(false);
    setEvidenceTarget(null);
    setUserMenuOpen(false);
    setRoute("dashboard");
  }

  async function submitInvoice(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await api("/api/invoices", {
        method: "POST",
        body: JSON.stringify({
          family_id: Number(invClientId || clients[0]?.id || 0),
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
      showToast("Supplier bill recorded.");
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
          description: expDesc || expSup,
          amount_cents: toCents(expAmt),
          includes_tax: true,
          method: "card",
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

  if (booting) {
    return (
      <div className="sd-login-wrap">
        <div className="sd-login-card" style={{ textAlign: "center" }}>
          <strong style={{ display: "block", fontSize: 16, marginBottom: 8 }}>Loading workspace...</strong>
          <div className="sd-skeleton" />
        </div>
      </div>
    );
  }

  if (bootError) {
    return (
      <div className="sd-login-wrap">
        <div className="sd-login-card">
          <h1 style={{ margin: "0 0 8px", fontSize: 18 }}>Connection Error</h1>
          <div className="sd-alert error">{bootError}</div>
          <button type="button" className="sd-btn primary" style={{ width: "100%" }} onClick={boot}>
            Retry Connection
          </button>
        </div>
      </div>
    );
  }

  const businessName = config?.business_name || "ServiceDesk Kit";
  const isDemo = Boolean(config?.demo);
  const mfaReady = Boolean(session?.mfa?.verified || session?.next === "ready");

  if (!session?.user || !mfaReady) {
    return (
      <LoginPage
        businessName={businessName}
        isDemo={isDemo}
        session={session}
        onLoggedIn={boot}
        onSignOut={session?.user ? signOut : undefined}
      />
    );
  }

  const user = session.user;
  const role: string = user.role || "staff";
  const isOwner = role === "owner";
  const canManage = role === "owner" || role === "manager";
  const isClientRole = role === "family";
  const fullName = `${user.first_name || ""} ${user.last_name || ""}`.trim();

  function renderActiveRoute() {
    switch (route) {
      case "dashboard":
        return (
          <DashboardPage
            businessName={businessName}
            onNavigate={navigate}
            onOpenModal={(k) => setModal(k)}
            onInspectEvidence={setEvidenceTarget}
            refreshKey={refreshKey}
          />
        );
      case "invoices":
        return (
          <InvoicesView
            isOwner={isOwner}
            isClientRole={isClientRole}
            onOpenModal={(k) => setModal(k)}
            onToast={showToast}
            onInspectEvidence={setEvidenceTarget}
            refreshKey={refreshKey}
          />
        );
      case "bills":
        return (
          <BillsView
            isOwner={isOwner}
            onOpenModal={(k) => setModal(k)}
            onToast={showToast}
            onInspectEvidence={setEvidenceTarget}
            refreshKey={refreshKey}
          />
        );
      case "payments":
        return <PaymentsView onToast={showToast} onInspectEvidence={setEvidenceTarget} />;
      case "bank_rec":
        return (
          <BankRecView
            onToast={showToast}
            onInspectEvidence={setEvidenceTarget}
            onExceptionsUpdated={setExceptionCount}
          />
        );
      case "expenses":
        return (
          <ExpensesView
            onOpenModal={(k) => setModal(k)}
            onToast={showToast}
            onInspectEvidence={setEvidenceTarget}
            refreshKey={refreshKey}
          />
        );
      case "quotes":
        return <QuotesView onToast={showToast} onNavigate={navigate} />;
      case "purchase_orders":
        return <PurchaseOrdersView onToast={showToast} onNavigate={navigate} />;
      case "fixed_assets":
        return <FixedAssetsView onToast={showToast} />;
      case "onboarding":
        return <OnboardingWizardView isOwner={isOwner} isDemo={isDemo} onToast={showToast} onFinished={boot} />;
      case "contacts":
        return (
          <ContactsPage
            isClientRole={isClientRole}
            onToast={showToast}
            onNavigate={navigate}
            onInspectEvidence={setEvidenceTarget}
          />
        );
      case "payroll":
        return <PayrollPage isOwner={isOwner} canManage={canManage} onToast={showToast} />;
      case "pnl":
        return <ProfitLossView onToast={showToast} />;
      case "balance_sheet":
        return <BalanceSheetView isOwner={isOwner} onToast={showToast} />;
      case "cash_flow":
        return <CashFlowView isOwner={isOwner} onToast={showToast} />;
      case "tax_summary":
        return <TaxSummaryView isOwner={isOwner} onToast={showToast} />;
      case "settings":
        return <SettingsView isOwner={isOwner} onToast={showToast} onNavigate={navigate} />;
      case "users_roles":
        return <UsersRolesView isOwner={isOwner} role={role} onToast={showToast} />;
      case "audit_log":
        return <AuditLogView onInspectEvidence={setEvidenceTarget} />;
      case "integrations":
        return <IntegrationsView isOwner={isOwner} onToast={showToast} />;
      case "backups":
        return <BackupsView onToast={showToast} />;
      default:
        return (
          <DashboardPage
            businessName={businessName}
            onNavigate={navigate}
            onOpenModal={(k) => setModal(k)}
            onInspectEvidence={setEvidenceTarget}
            refreshKey={refreshKey}
          />
        );
    }
  }

  return (
    <>
      <SidebarShell
        businessName={businessName}
        role={role}
        userEmail={user.email || ""}
        userName={fullName}
        isDemo={isDemo}
        route={route}
        subTab={subTab}
        exceptionCount={exceptionCount}
        sidebarRail={sidebarRail}
        onToggleRail={() => setSidebarRail((r) => !r)}
        mobileOpen={mobileOpen}
        onSetMobileOpen={setMobileOpen}
        dark={dark}
        onToggleDark={() => setDark((d) => !d)}
        reducedMotion={reducedMotion}
        onToggleMotion={() => setReducedMotion((m) => !m)}
        createOpen={createOpen}
        onSetCreateOpen={setCreateOpen}
        userMenuOpen={userMenuOpen}
        onSetUserMenuOpen={setUserMenuOpen}
        onNavigate={navigate}
        onOpenPalette={() => setPaletteOpen(true)}
        onToggleCopilot={() => setCopilotOpen((o) => !o)}
        onOpenQuickModal={(k) => {
          setCreateOpen(false);
          setModal(k);
        }}
        onSignOut={signOut}
      >
        {renderActiveRoute()}
      </SidebarShell>

      <CommandPalette
        open={paletteOpen}
        role={role}
        onClose={() => setPaletteOpen(false)}
        onNavigate={navigate}
        onQuickAction={(a) => {
          if (a === "copilot") setCopilotOpen(true);
          else setModal(a);
        }}
      />

      <CopilotDrawer
        open={copilotOpen}
        onClose={() => setCopilotOpen(false)}
        onNavigate={navigate}
        onToast={showToast}
        onLedgerChanged={() => setRefreshKey((k) => k + 1)}
      />

      <TransactionEvidenceDrawer
        target={evidenceTarget}
        onClose={() => setEvidenceTarget(null)}
      />

      {modal === "invoice" && (
        <Modal title="New Draft Sales Invoice" onClose={() => setModal(null)}>
          <form onSubmit={submitInvoice}>
            <div className="sd-modal-body">
              <div className="sd-field">
                <label htmlFor="modal-inv-client">Client</label>
                <select id="modal-inv-client" className="sd-select" value={invClientId || String(clients[0]?.id || "")} onChange={(e) => setInvClientId(e.target.value)} required>
                  <option value="">Select a client...</option>
                  {clients.map((c) => <option key={c.id} value={c.id}>{c.first_name} {c.last_name}</option>)}
                </select>
              </div>
              <div className="sd-field">
                <label htmlFor="modal-inv-desc">Line Description</label>
                <input id="modal-inv-desc" className="sd-input" required value={invDesc} onChange={(e) => setInvDesc(e.target.value)} placeholder="Consulting or service engagement" />
              </div>
              <div className="sd-form-grid">
                <div className="sd-field"><label htmlFor="modal-inv-amt">Amount</label><input id="modal-inv-amt" className="sd-input num" type="number" step="0.01" min="0.01" required value={invAmt} onChange={(e) => setInvAmt(e.target.value)} /></div>
                <div className="sd-field"><label htmlFor="modal-inv-due">Due Date</label><input id="modal-inv-due" className="sd-input" type="date" required value={invDue} onChange={(e) => setInvDue(e.target.value)} /></div>
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setModal(null)}>Cancel</button>
              <button type="submit" className="sd-btn primary" disabled={saving}>{saving ? "Saving..." : "Create Draft Invoice"}</button>
            </div>
          </form>
        </Modal>
      )}

      {modal === "bill" && (
        <Modal title="Record Supplier Bill" onClose={() => setModal(null)}>
          <form onSubmit={submitBill}>
            <div className="sd-modal-body">
              <div className="sd-form-grid">
                <div className="sd-field"><label htmlFor="modal-bill-sup">Supplier Name</label><input id="modal-bill-sup" className="sd-input" required value={billSup} onChange={(e) => setBillSup(e.target.value)} /></div>
                <div className="sd-field"><label htmlFor="modal-bill-num">Bill / Reference #</label><input id="modal-bill-num" className="sd-input mono" value={billNum} onChange={(e) => setBillNum(e.target.value)} /></div>
              </div>
              <div className="sd-form-grid">
                <div className="sd-field"><label htmlFor="modal-bill-amt">Amount</label><input id="modal-bill-amt" className="sd-input num" type="number" step="0.01" min="0.01" required value={billAmt} onChange={(e) => setBillAmt(e.target.value)} /></div>
                <div className="sd-field"><label htmlFor="modal-bill-due">Due Date</label><input id="modal-bill-due" className="sd-input" type="date" required value={billDue} onChange={(e) => setBillDue(e.target.value)} /></div>
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setModal(null)}>Cancel</button>
              <button type="submit" className="sd-btn primary" disabled={saving}>{saving ? "Saving..." : "Save Supplier Bill"}</button>
            </div>
          </form>
        </Modal>
      )}

      {modal === "expense" && (
        <Modal title="Record Business Expense" onClose={() => setModal(null)}>
          <form onSubmit={submitExpense}>
            <div className="sd-modal-body">
              <div className="sd-form-grid">
                <div className="sd-field"><label htmlFor="modal-exp-sup">Supplier / Merchant</label><input id="modal-exp-sup" className="sd-input" required value={expSup} onChange={(e) => setExpSup(e.target.value)} /></div>
                <div className="sd-field">
                  <label htmlFor="modal-exp-cat">Category</label>
                  <select id="modal-exp-cat" className="sd-select" value={expCat} onChange={(e) => setExpCat(e.target.value)}>
                    {VALID_EXPENSE_CATEGORIES.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                  </select>
                </div>
              </div>
              <div className="sd-form-grid">
                <div className="sd-field"><label htmlFor="modal-exp-desc">Description</label><input id="modal-exp-desc" className="sd-input" value={expDesc} onChange={(e) => setExpDesc(e.target.value)} /></div>
                <div className="sd-field"><label htmlFor="modal-exp-amt">Amount (Incl. GST)</label><input id="modal-exp-amt" className="sd-input num" type="number" step="0.01" min="0.01" required value={expAmt} onChange={(e) => setExpAmt(e.target.value)} /></div>
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setModal(null)}>Cancel</button>
              <button type="submit" className="sd-btn primary" disabled={saving}>{saving ? "Saving..." : "Save Expense"}</button>
            </div>
          </form>
        </Modal>
      )}

      {toastMsg && (
        <div className={`sd-toast ${toastMsg.bad ? "bad" : ""}`} role="status" aria-live="polite">
          {toastMsg.text}
        </div>
      )}
    </>
  );
}
