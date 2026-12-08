import React, { useEffect, useState } from "react";
import { api, fmtMoney, toCents } from "../api";
import { IconPlus } from "../components/Icons";
import { Modal } from "../components/Modal";

export function AccountingPage({
  initialSub = "bank",
  isOwner = false,
  onToast,
}: {
  initialSub?: string;
  isOwner?: boolean;
  onToast: (msg: string, bad?: boolean) => void;
}) {
  const [sub, setSub] = useState(initialSub);
  const [acct, setAcct] = useState<any>(null);
  const [adv, setAdv] = useState<any>(null);
  const [bankData, setBankData] = useState<any>(null);
  const [bankFilter, setBankFilter] = useState("open");
  const [treasury, setTreasury] = useState<any>(null);
  const [taxRep, setTaxRep] = useState<any>(null);
  const [taxBasis, setTaxBasis] = useState<"cash" | "accrual">("cash");
  const [lockDate, setLockDate] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  // Modals
  const [assetModal, setAssetModal] = useState(false);
  const [coaModal, setCoaModal] = useState(false);
  const [journalModal, setJournalModal] = useState(false);
  const [yeModal, setYeModal] = useState(false);
  const [acctInviteModal, setAcctInviteModal] = useState(false);
  const [ruleModal, setRuleModal] = useState(false);
  const [txModal, setTxModal] = useState(false);

  const todayIso = new Date().toISOString().slice(0, 10);
  const [assetName, setAssetName] = useState("");
  const [assetCost, setAssetCost] = useState("");
  const [assetMonths, setAssetMonths] = useState("36");

  const [coaCode, setCoaCode] = useState("");
  const [coaName, setCoaName] = useState("");
  const [coaType, setCoaType] = useState("expense");

  const [jMemo, setJMemo] = useState("");
  const [jDrCode, setJDrCode] = useState("6900");
  const [jCrCode, setJCrCode] = useState("1000");
  const [jAmt, setJAmt] = useState("");

  const [yeLabel, setYeLabel] = useState("FY 2025-26");
  const [yeDate, setYeDate] = useState("2026-06-30");

  const [invName, setInvName] = useState("");
  const [invFirm, setInvFirm] = useState("");
  const [invEmail, setInvEmail] = useState("");
  const [createdPackUrl, setCreatedPackUrl] = useState("");

  const [ruleText, setRuleText] = useState("");
  const [ruleCode, setRuleCode] = useState("6900");

  const [txKind, setTxKind] = useState("deposit");
  const [txAmt, setTxAmt] = useState("");
  const [txRef, setTxRef] = useState("");

  useEffect(() => {
    setSub(initialSub);
  }, [initialSub]);

  async function load() {
    setLoading(true);
    try {
      const [ac, ad, bk, tr, tx] = await Promise.all([
        api("/api/accounting/overview").catch(() => null),
        api("/api/accounting/advanced").catch(() => null),
        api(`/api/bank/lines?status=${bankFilter}`).catch(() => null),
        api("/api/treasury").catch(() => null),
        api(`/api/books/tax?basis=${taxBasis}`).catch(() => null),
      ]);
      setAcct(ac);
      setAdv(ad);
      setBankData(bk);
      setTreasury(tr);
      setTaxRep(tx);
      setLockDate(ad?.lock_date || "");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [bankFilter, taxBasis]);

  async function uploadBankCsv(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    try {
      const raw = await file.text();
      const res = await api(`/api/bank/import?filename=${encodeURIComponent(file.name)}`, {
        method: "POST",
        headers: { "Content-Type": "text/csv" },
        body: raw,
      });
      onToast(`Imported ${res.added} bank line(s) (${res.skipped} duplicate skipped).`);
      load();
    } catch (err: any) {
      onToast(err?.message || "CSV import failed.", true);
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  }

  async function matchBankLine(lineId: number, kind: string, targetId: number) {
    setBusy(true);
    try {
      await api(`/api/bank/lines/${lineId}/match`, {
        method: "POST",
        body: JSON.stringify({ kind, id: targetId }),
      });
      onToast("Bank line matched.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Match failed.", true);
    } finally {
      setBusy(false);
    }
  }

  async function expenseBankLine(line: any) {
    setBusy(true);
    try {
      await api(`/api/bank/lines/${line.id}/expense`, {
        method: "POST",
        body: JSON.stringify({
          category: "general",
          supplier: line.supplier_guess || (line.description || "").slice(0, 40) || "Bank Spend",
          includes_tax: true,
        }),
      });
      onToast("Recorded as expense and reconciled.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not record expense.", true);
    } finally {
      setBusy(false);
    }
  }

  async function applyBankRules() {
    setBusy(true);
    try {
      const res = await api("/api/accounting/bank-rules/apply", { method: "POST" });
      onToast(`Applied rules: ${res.matched || 0} line(s) auto-categorised.`);
      load();
    } catch (err: any) {
      onToast(err?.message || "Failed to apply rules.", true);
    } finally {
      setBusy(false);
    }
  }

  async function saveLock(val: string) {
    setBusy(true);
    try {
      await api("/api/accounting/lock-date", {
        method: "PUT",
        body: JSON.stringify({ lock_date: val }),
      });
      onToast(val ? `Period locked through ${val}.` : "Period unlocked.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Lock date update failed.", true);
    } finally {
      setBusy(false);
    }
  }

  async function depreciateAsset(id: number) {
    setBusy(true);
    try {
      const res = await api(`/api/accounting/fixed-assets/${id}/depreciate`, { method: "POST" });
      onToast(`Posted depreciation journal #${res.journal_id} (${fmtMoney(res.depreciated_cents)}).`);
      load();
    } catch (err: any) {
      onToast(err?.message || "Depreciation failed.", true);
    } finally {
      setBusy(false);
    }
  }

  async function runAutomation(id: number) {
    setBusy(true);
    try {
      const res = await api(`/api/accounting/automations/${id}/run`, { method: "POST" });
      onToast(res.summary || "Automation executed.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Automation failed.", true);
    } finally {
      setBusy(false);
    }
  }

  async function toggleAutomation(r: any) {
    try {
      await api(`/api/accounting/automations/${r.id}`, {
        method: "PUT",
        body: JSON.stringify({ enabled: !r.enabled }),
      });
      load();
    } catch (err: any) {
      onToast(err?.message || "Toggle failed.", true);
    }
  }

  async function submitAsset(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api("/api/accounting/fixed-assets", {
        method: "POST",
        body: JSON.stringify({
          name: assetName,
          category: "Equipment",
          purchase_date: todayIso,
          cost_cents: toCents(assetCost),
          salvage_cents: 0,
          useful_life_months: Number(assetMonths || 36),
        }),
      });
      onToast("Fixed asset registered.");
      setAssetModal(false);
      setAssetName("");
      setAssetCost("");
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not add asset.", true);
    } finally {
      setBusy(false);
    }
  }

  async function submitCoa(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api("/api/accounting/coa", {
        method: "POST",
        body: JSON.stringify({ code: coaCode, name: coaName, acct_type: coaType, tax_default: "Taxable" }),
      });
      onToast(`Added account ${coaCode}.`);
      setCoaModal(false);
      setCoaCode("");
      setCoaName("");
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not add account.", true);
    } finally {
      setBusy(false);
    }
  }

  async function submitJournal(e: React.FormEvent) {
    e.preventDefault();
    const cents = toCents(jAmt);
    if (cents <= 0) return;
    setBusy(true);
    try {
      await api("/api/accounting/journals", {
        method: "POST",
        body: JSON.stringify({
          entry_date: todayIso,
          reference: "MAN",
          memo: jMemo,
          lines: [
            { account_code: jDrCode, debit_cents: cents, credit_cents: 0, description: jMemo },
            { account_code: jCrCode, debit_cents: 0, credit_cents: cents, description: jMemo },
          ],
        }),
      });
      onToast("Balanced journal posted.");
      setJournalModal(false);
      setJMemo("");
      setJAmt("");
      load();
    } catch (err: any) {
      onToast(err?.message || "Journal failed.", true);
    } finally {
      setBusy(false);
    }
  }

  async function submitYearEnd(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await api("/api/accounting/year-end-close", {
        method: "POST",
        body: JSON.stringify({ close_date: yeDate, fy_label: yeLabel }),
      });
      onToast(`Closed ${res.fy_label} (Net ${fmtMoney(res.net_profit_cents)}) & locked through ${res.lock_date}.`);
      setYeModal(false);
      load();
    } catch (err: any) {
      onToast(err?.message || "Year-end close failed.", true);
    } finally {
      setBusy(false);
    }
  }

  async function submitInviteAccountant(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await api("/api/accounting/accountant-access", {
        method: "POST",
        body: JSON.stringify({ accountant_name: invName, firm_name: invFirm, email: invEmail, expires_days: 30 }),
      });
      const url = `${window.location.origin}/api/accounting/accountant-pack?token=${encodeURIComponent(res.access_token)}`;
      setCreatedPackUrl(url);
      onToast("Read-only accountant access granted.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Invite failed.", true);
    } finally {
      setBusy(false);
    }
  }

  async function revokeAccountant(id: number) {
    try {
      await api(`/api/accounting/accountant-access/${id}`, { method: "DELETE" });
      onToast("Accountant access revoked.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Revoke failed.", true);
    }
  }

  async function submitBankRule(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api("/api/accounting/bank-rules", {
        method: "POST",
        body: JSON.stringify({ match_text: ruleText, account_code: ruleCode, category: "general", tax_default: "Taxable" }),
      });
      onToast("Bank auto-rule saved.");
      setRuleModal(false);
      setRuleText("");
      load();
    } catch (err: any) {
      onToast(err?.message || "Rule creation failed.", true);
    } finally {
      setBusy(false);
    }
  }

  async function submitTreasuryTx(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api("/api/treasury", {
        method: "POST",
        body: JSON.stringify({
          occurred_on: todayIso,
          kind: txKind,
          amount_cents: toCents(txAmt),
          account_name: "Business Operating",
          method: "bank",
          reference: txRef,
          note: "",
        }),
      });
      onToast("Treasury transaction recorded.");
      setTxModal(false);
      setTxAmt("");
      setTxRef("");
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not record transaction.", true);
    } finally {
      setBusy(false);
    }
  }

  const bs = acct?.balance_sheet || {};
  const ar = bs.ageing?.receivables || {};
  const ap = bs.ageing?.payables || {};
  const coa: any[] = acct?.coa || [];
  const journals: any[] = acct?.journals || [];
  const bankRules: any[] = acct?.bank_rules || [];
  const lines: any[] = bankData?.lines || [];
  const counts = bankData?.counts || { open: 0, matched: 0, ignored: 0 };
  const assets: any[] = adv?.fixed_assets || [];
  const automations: any[] = adv?.automations || [];
  const autoRuns: any[] = adv?.automation_runs || [];
  const accountants: any[] = adv?.accountant_access || [];
  const treasuryTx: any[] = treasury?.transactions || [];

  return (
    <div>
      <div className="x-page-head">
        <div>
          <h1>Accounting</h1>
          <p className="x-page-sub">Bank reconciliation, owner treasury, financial statements, general ledger, fixed assets &amp; controls</p>
        </div>
        <div className="x-head-actions">
          <a className="x-btn" href="/api/accounting/statements/print" target="_blank" rel="noopener">Print Statements</a>
          <a className="x-btn primary" href="/api/accounting/trial-balance.csv" download>Trial Balance CSV</a>
        </div>
      </div>

      <div className="x-notice">
        <strong>Bookkeeping &amp; tax-helper workspace:</strong> Calculations are deterministic from your recorded ledger. Accredited live CDR Open Banking feeds and direct ATO STP Phase 2 electronic lodgement require official DSP/CDR registration and are not simulated here.
      </div>

      <div className="x-tabs" role="tablist">
        {[
          ["bank", `Bank Reconciliation (${counts.open})`],
          ["treasury", "Owner Treasury"],
          ["reports", "Reports & GST/BAS"],
          ["coa", `COA & Journals (${coa.length})`],
          ["assets", `Fixed Assets (${assets.length})`],
          ["controls", "Lock Dates & Year-End"],
          ["automations", `Automations (${automations.length})`],
        ].map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={sub === id} className={`x-tab ${sub === id ? "active" : ""}`} onClick={() => setSub(id)}>
            {label}
          </button>
        ))}
      </div>

      {loading && !acct ? (
        <div className="x-card"><div className="x-card-body"><div className="x-skel" style={{ height: 150 }} /></div></div>
      ) : sub === "bank" ? (
        <div className="x-col">
          <section className="x-card">
            <div className="x-card-head">
              <div className="x-seg">
                {["open", "matched", "ignored", "all"].map((st) => (
                  <button key={st} type="button" className={bankFilter === st ? "active" : ""} onClick={() => setBankFilter(st)}>
                    {st[0].toUpperCase() + st.slice(1)}
                  </button>
                ))}
              </div>
              <div className="x-row-actions">
                <button type="button" className="x-btn sm" onClick={applyBankRules} disabled={busy}>Apply Auto-Rules</button>
                <label className="x-btn primary sm" style={{ cursor: "pointer" }}>
                  Import Bank CSV
                  <input type="file" accept=".csv,.txt" style={{ display: "none" }} onChange={uploadBankCsv} />
                </label>
              </div>
            </div>
            <div className="x-table-wrap">
              <table className="x-table">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Statement Line</th>
                    <th>Status</th>
                    <th className="num">Amount</th>
                    <th className="num">Reconcile</th>
                  </tr>
                </thead>
                <tbody>
                  {lines.length === 0 ? (
                    <tr>
                      <td colSpan={5}>
                        <div className="x-empty">
                          <strong>No {bankFilter} bank statement lines</strong>
                          <p className="x-label">Upload a bank CSV export to reconcile deposits against invoices and spending against expenses.</p>
                        </div>
                      </td>
                    </tr>
                  ) : (
                    lines.map((l) => (
                      <tr key={l.id}>
                        <td>{l.posted_on}</td>
                        <td>
                          <strong>{l.description}</strong>
                          {l.reference && <div className="x-label">{l.reference}</div>}
                        </td>
                        <td><span className={`x-pill ${l.status === "matched" ? "good" : l.status === "ignored" ? "" : "warn"}`}>{l.status}</span></td>
                        <td className="num">
                          <strong style={{ color: l.amount_cents >= 0 ? "var(--green)" : "var(--ink)" }}>{fmtMoney(l.amount_cents)}</strong>
                        </td>
                        <td className="num">
                          {l.status === "open" && (
                            <div className="x-row-actions">
                              {l.suggestions?.[0] && (
                                <button type="button" className="x-btn sm primary" onClick={() => matchBankLine(l.id, "invoice", l.suggestions[0].invoice_id)}>
                                  Match {l.suggestions[0].number}
                                </button>
                              )}
                              {l.amount_cents < 0 && (
                                <button type="button" className="x-btn sm" onClick={() => expenseBankLine(l)}>
                                  Record Expense
                                </button>
                              )}
                              <button type="button" className="x-btn sm" onClick={() => api(`/api/bank/lines/${l.id}/ignore`, { method: "POST" }).then(load)}>
                                Ignore
                              </button>
                            </div>
                          )}
                          {l.status !== "open" && (
                            <button type="button" className="x-btn sm" onClick={() => api(`/api/bank/lines/${l.id}/undo`, { method: "POST" }).then(load)}>
                              Undo
                            </button>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>

          <section className="x-card">
            <div className="x-card-head">
              <h2 className="x-card-title plain">Bank Auto-Categorisation Rules ({bankRules.length})</h2>
              <button type="button" className="x-btn sm" onClick={() => setRuleModal(true)}><IconPlus size={14} /> New Rule</button>
            </div>
            <div className="x-table-wrap">
              <table className="x-table">
                <thead><tr><th>Keyword</th><th>Account</th><th className="num">Action</th></tr></thead>
                <tbody>
                  {bankRules.length === 0 ? (
                    <tr><td colSpan={3} style={{ textAlign: "center", color: "var(--muted)", padding: 20 }}>No bank rules yet.</td></tr>
                  ) : (
                    bankRules.map((r) => (
                      <tr key={r.id}>
                        <td><strong>{r.match_text}</strong></td>
                        <td className="mono">{r.account_code} {r.account_name || ""}</td>
                        <td className="num">
                          <button type="button" className="x-btn sm danger" onClick={() => api(`/api/accounting/bank-rules/${r.id}`, { method: "DELETE" }).then(load)}>Remove</button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      ) : sub === "treasury" ? (
        <div className="x-col">
          <section className="x-card">
            <div className="x-card-head">
              <div>
                <h2 className="x-card-title plain">Owner Money &amp; Treasury Ledger</h2>
                <span className="x-label">{treasury?.bank_account ? `${treasury.bank_account.bank_name} (${treasury.bank_account.account_number_masked})` : "Operating Capital, Drawings & Tax Reserve"}</span>
              </div>
              <div className="x-row-actions">
                <a className="x-btn sm" href="/reports/accountant-pack/print" target="_blank" rel="noopener">Accountant Pack</a>
                <button type="button" className="x-btn primary sm" onClick={() => setTxModal(true)}><IconPlus size={14} /> Record Entry</button>
              </div>
            </div>
            <div className="x-table-wrap">
              <table className="x-table">
                <thead><tr><th>Date</th><th>Type</th><th>Reference</th><th className="num">Amount</th></tr></thead>
                <tbody>
                  {treasuryTx.length === 0 ? (
                    <tr><td colSpan={4}><div className="x-empty"><strong>No owner treasury movements yet</strong></div></td></tr>
                  ) : (
                    treasuryTx.map((t) => (
                      <tr key={t.id}>
                        <td>{t.occurred_on}</td>
                        <td><span className={`x-pill ${t.kind === "deposit" ? "good" : t.kind === "tax_reserve" ? "blue" : "warn"}`}>{t.kind.replace("_", " ")}</span></td>
                        <td>{t.reference || t.account_name}</td>
                        <td className="num"><strong>{fmtMoney(t.amount_cents)}</strong></td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      ) : sub === "reports" ? (
        <div className="x-col">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
            <div className="x-seg">
              <button type="button" className={taxBasis === "cash" ? "active" : ""} onClick={() => setTaxBasis("cash")}>Cash Basis</button>
              <button type="button" className={taxBasis === "accrual" ? "active" : ""} onClick={() => setTaxBasis("accrual")}>Accrual Basis</button>
            </div>
            <a className="x-btn sm" href={`/api/books/tax/csv?basis=${taxBasis}`} download>Export GST / BAS CSV</a>
          </div>
          <div className="x-grid-2">
            <section className="x-card">
              <div className="x-card-head"><h2 className="x-card-title plain">Balance Sheet Summary</h2></div>
              <div className="x-table-wrap">
                <table className="x-table">
                  <tbody>
                    <tr><td>Cash at Bank</td><td className="num">{fmtMoney(bs.assets?.cash_at_bank_cents)}</td></tr>
                    <tr><td>Accounts Receivable</td><td className="num">{fmtMoney(bs.assets?.accounts_receivable_cents)}</td></tr>
                    <tr><td><strong>Total Assets</strong></td><td className="num"><strong>{fmtMoney(bs.assets?.total_cents)}</strong></td></tr>
                    <tr><td>Accounts Payable</td><td className="num">{fmtMoney(bs.liabilities?.accounts_payable_cents)}</td></tr>
                    <tr><td>Estimated Tax Payable</td><td className="num">{fmtMoney(bs.liabilities?.tax_payable_cents)}</td></tr>
                    <tr><td><strong>Total Liabilities</strong></td><td className="num"><strong>{fmtMoney(bs.liabilities?.total_cents)}</strong></td></tr>
                    <tr><td><strong>Net Equity</strong></td><td className="num"><strong>{fmtMoney(bs.equity?.total_cents)}</strong></td></tr>
                  </tbody>
                </table>
              </div>
            </section>

            <section className="x-card">
              <div className="x-card-head"><h2 className="x-card-title plain">GST / BAS &amp; P&amp;L ({taxBasis})</h2></div>
              <div className="x-table-wrap">
                <table className="x-table">
                  <tbody>
                    <tr><td>G1 Total Sales</td><td className="num">{fmtMoney(taxRep?.bas?.G1)}</td></tr>
                    <tr><td>1A Tax on Sales</td><td className="num">{fmtMoney(taxRep?.bas?.["1A"])}</td></tr>
                    <tr><td>1B Tax on Purchases</td><td className="num">{fmtMoney(taxRep?.bas?.["1B"])}</td></tr>
                    <tr><td><strong>Net Tax Position</strong></td><td className="num"><strong>{fmtMoney(taxRep?.bas?.net)}</strong></td></tr>
                    <tr><td>Period Income (ex-tax)</td><td className="num">{fmtMoney(taxRep?.pnl?.income_cents)}</td></tr>
                    <tr><td><strong>Period Net Profit</strong></td><td className="num"><strong>{fmtMoney(taxRep?.pnl?.profit_cents)}</strong></td></tr>
                  </tbody>
                </table>
              </div>
            </section>
          </div>

          <section className="x-card">
            <div className="x-card-head"><h2 className="x-card-title plain">Aged Receivables &amp; Payables</h2></div>
            <div className="x-table-wrap">
              <table className="x-table">
                <thead><tr><th>Category</th><th className="num">Current</th><th className="num">1–30d</th><th className="num">31–60d</th><th className="num">60+d</th></tr></thead>
                <tbody>
                  <tr><td><strong>Receivables (AR)</strong></td><td className="num">{fmtMoney(ar.current)}</td><td className="num">{fmtMoney(ar.d1_30)}</td><td className="num">{fmtMoney(ar.d31_60)}</td><td className="num">{fmtMoney(ar.d60_plus)}</td></tr>
                  <tr><td><strong>Payables (AP)</strong></td><td className="num">{fmtMoney(ap.current)}</td><td className="num">{fmtMoney(ap.d1_30)}</td><td className="num">{fmtMoney(ap.d31_60)}</td><td className="num">{fmtMoney(ap.d60_plus)}</td></tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>
      ) : sub === "coa" ? (
        <div className="x-grid-2">
          <section className="x-card">
            <div className="x-card-head">
              <h2 className="x-card-title plain">Chart of Accounts ({coa.length})</h2>
              <button type="button" className="x-btn sm" onClick={() => setCoaModal(true)}><IconPlus size={14} /> Add Account</button>
            </div>
            <div className="x-table-wrap">
              <table className="x-table">
                <thead><tr><th>Code</th><th>Name</th><th>Type</th></tr></thead>
                <tbody>
                  {coa.map((c) => (
                    <tr key={c.code}>
                      <td className="mono" style={{ fontWeight: 700 }}>{c.code}</td>
                      <td>{c.name}</td>
                      <td><span className="x-pill">{c.acct_type}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="x-card">
            <div className="x-card-head">
              <h2 className="x-card-title plain">Manual Journals ({journals.length})</h2>
              <button type="button" className="x-btn primary sm" onClick={() => setJournalModal(true)}><IconPlus size={14} /> New Journal</button>
            </div>
            <div className="x-table-wrap">
              <table className="x-table">
                <thead><tr><th>Date</th><th>Memo</th><th className="num">Total</th></tr></thead>
                <tbody>
                  {journals.length === 0 ? (
                    <tr><td colSpan={3}><div className="x-empty"><strong>No manual journals posted</strong></div></td></tr>
                  ) : (
                    journals.map((j) => (
                      <tr key={j.id}>
                        <td>{j.entry_date}</td>
                        <td><strong>{j.memo}</strong><div className="x-label">{(j.lines || []).map((l: any) => `${l.account_code}`).join(" ↔ ")}</div></td>
                        <td className="num"><strong>{fmtMoney(j.total_cents)}</strong></td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      ) : sub === "assets" ? (
        <section className="x-card">
          <div className="x-card-head">
            <h2 className="x-card-title plain">Fixed Assets &amp; Straight-Line Depreciation</h2>
            <button type="button" className="x-btn primary sm" onClick={() => setAssetModal(true)}><IconPlus size={14} /> Add Fixed Asset</button>
          </div>
          <div className="x-table-wrap">
            <table className="x-table">
              <thead><tr><th>Asset</th><th className="num">Cost</th><th className="num">Accum. Dep.</th><th className="num">Net Book Value</th><th className="num">Action</th></tr></thead>
              <tbody>
                {assets.length === 0 ? (
                  <tr>
                    <td colSpan={5}>
                      <div className="x-empty">
                        <strong>No fixed assets registered yet</strong>
                        <button type="button" className="x-btn primary sm" onClick={() => setAssetModal(true)}>+ Add Fixed Asset</button>
                      </div>
                    </td>
                  </tr>
                ) : (
                  assets.map((a) => (
                    <tr key={a.id}>
                      <td><strong>{a.asset_code}</strong> · {a.name}<div className="x-label">{a.purchase_date} · {a.useful_life_months}m</div></td>
                      <td className="num">{fmtMoney(a.cost_cents)}</td>
                      <td className="num">{fmtMoney(a.accumulated_depreciation_cents)}</td>
                      <td className="num"><strong>{fmtMoney(a.net_book_value_cents)}</strong></td>
                      <td className="num">
                        {a.status === "active" ? (
                          <button type="button" className="x-btn sm primary" disabled={busy} onClick={() => depreciateAsset(a.id)}>
                            Post Dep ({fmtMoney(a.monthly_depreciation_cents)})
                          </button>
                        ) : (
                          <span className="x-pill good">{a.status}</span>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : sub === "controls" ? (
        <div className="x-col">
          <section className="x-card">
            <div className="x-card-head">
              <div>
                <h2 className="x-card-title plain">Accounting Period Lock &amp; Year-End Closing</h2>
                <span className="x-label">Protects closed periods from accidental backdated edits across journals, bills &amp; assets</span>
              </div>
              <div className="x-row-actions">
                <input type="date" className="x-input" style={{ width: 160 }} value={lockDate} onChange={(e) => setLockDate(e.target.value)} />
                <button type="button" className="x-btn primary sm" disabled={busy || !isOwner} onClick={() => saveLock(lockDate)}>Save Lock</button>
                {lockDate && isOwner && <button type="button" className="x-btn sm" disabled={busy} onClick={() => saveLock("")}>Unlock</button>}
                {isOwner && <button type="button" className="x-btn green sm" onClick={() => setYeModal(true)}>Year-End Wizard</button>}
              </div>
            </div>
          </section>

          {isOwner && (
            <section className="x-card">
              <div className="x-card-head">
                <div>
                  <h2 className="x-card-title plain">External Accountant Read-Only Access ({accountants.length})</h2>
                  <span className="x-label">Expiring, 1-click revocable read-only financial pack tokens (zero write access)</span>
                </div>
                <button type="button" className="x-btn primary sm" onClick={() => { setCreatedPackUrl(""); setAcctInviteModal(true); }}>+ Invite Accountant</button>
              </div>
              <div className="x-table-wrap">
                <table className="x-table">
                  <thead><tr><th>Accountant / Firm</th><th>Email &amp; Token</th><th>Expires</th><th>Status</th><th className="num">Action</th></tr></thead>
                  <tbody>
                    {accountants.length === 0 ? (
                      <tr><td colSpan={5}><div className="x-empty"><strong>No external accountants invited yet</strong></div></td></tr>
                    ) : (
                      accountants.map((a) => (
                        <tr key={a.id}>
                          <td><strong>{a.accountant_name}</strong>{a.firm_name ? ` · ${a.firm_name}` : ""}</td>
                          <td>{a.email}<div className="x-label mono">{a.token_prefix}</div></td>
                          <td>{a.expires_at}</td>
                          <td><span className={`x-pill ${a.status === "active" ? "good" : ""}`}>{a.status}</span></td>
                          <td className="num">
                            {a.status === "active" && <button type="button" className="x-btn sm danger" onClick={() => revokeAccountant(a.id)}>Revoke</button>}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      ) : (
        <div className="x-col">
          <section className="x-card">
            <div className="x-card-head"><h2 className="x-card-title plain">Smart Automation Centre</h2></div>
            <div className="x-table-wrap">
              <table className="x-table">
                <thead><tr><th>Rule</th><th>Cadence</th><th>Last Run</th><th className="num">Actions</th></tr></thead>
                <tbody>
                  {automations.map((r) => (
                    <tr key={r.id}>
                      <td><strong>{r.title}</strong><div className="x-label">{r.description}</div></td>
                      <td><span className="x-pill">{r.trigger_type}</span></td>
                      <td>{r.last_run_at ? `${r.last_run_at.slice(0, 16).replace("T", " ")} (${r.run_count}×)` : "Never"}</td>
                      <td className="num">
                        <div className="x-row-actions">
                          <button type="button" className="x-btn sm" onClick={() => toggleAutomation(r)}>{r.enabled ? "Enabled" : "Paused"}</button>
                          <button type="button" className="x-btn sm primary" disabled={busy} onClick={() => runAutomation(r.id)}>Run Now</button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {autoRuns.length > 0 && (
            <section className="x-card">
              <div className="x-card-head"><h2 className="x-card-title plain">Recent Execution History</h2></div>
              <div className="x-table-wrap">
                <table className="x-table">
                  <thead><tr><th>Rule</th><th>Summary</th><th>Status</th><th className="num">Duration</th></tr></thead>
                  <tbody>
                    {autoRuns.map((run) => (
                      <tr key={run.id}>
                        <td><strong>{run.rule_title}</strong></td>
                        <td>{run.summary}</td>
                        <td><span className="x-pill good">{run.status}</span></td>
                        <td className="num">{run.duration_ms}ms</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      )}

      {/* Modals */}
      {assetModal && (
        <Modal title="Register Fixed Asset" onClose={() => setAssetModal(false)}>
          <form onSubmit={submitAsset}>
            <div className="x-modal-body">
              <div className="x-field"><label>Asset Name</label><input className="x-input" required value={assetName} onChange={(e) => setAssetName(e.target.value)} placeholder="MacBook Pro 16" /></div>
              <div className="x-form-row">
                <div className="x-field"><label>Cost</label><input className="x-input" required inputMode="decimal" value={assetCost} onChange={(e) => setAssetCost(e.target.value)} placeholder="3600.00" /></div>
                <div className="x-field"><label>Useful Life (Months)</label><input className="x-input" type="number" min="1" required value={assetMonths} onChange={(e) => setAssetMonths(e.target.value)} /></div>
              </div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setAssetModal(false)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={busy}>Register Asset</button>
            </div>
          </form>
        </Modal>
      )}

      {coaModal && (
        <Modal title="Add Chart of Accounts Entry" onClose={() => setCoaModal(false)}>
          <form onSubmit={submitCoa}>
            <div className="x-modal-body">
              <div className="x-form-row">
                <div className="x-field"><label>Account Code</label><input className="x-input mono" required value={coaCode} onChange={(e) => setCoaCode(e.target.value)} placeholder="6450" /></div>
                <div className="x-field"><label>Type</label><select className="x-select" value={coaType} onChange={(e) => setCoaType(e.target.value)}><option value="asset">Asset</option><option value="liability">Liability</option><option value="equity">Equity</option><option value="revenue">Revenue</option><option value="expense">Expense</option></select></div>
              </div>
              <div className="x-field"><label>Account Name</label><input className="x-input" required value={coaName} onChange={(e) => setCoaName(e.target.value)} placeholder="Marketing & Advertising" /></div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setCoaModal(false)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={busy}>Add Account</button>
            </div>
          </form>
        </Modal>
      )}

      {journalModal && (
        <Modal title="New Double-Entry Manual Journal" onClose={() => setJournalModal(false)}>
          <form onSubmit={submitJournal}>
            <div className="x-modal-body">
              <div className="x-field"><label>Memo</label><input className="x-input" required value={jMemo} onChange={(e) => setJMemo(e.target.value)} placeholder="Adjustment or accrual" /></div>
              <div className="x-form-row">
                <div className="x-field"><label>Debit Account</label><select className="x-select" value={jDrCode} onChange={(e) => setJDrCode(e.target.value)}>{coa.map((c) => <option key={c.code} value={c.code}>{c.code} · {c.name}</option>)}</select></div>
                <div className="x-field"><label>Credit Account</label><select className="x-select" value={jCrCode} onChange={(e) => setJCrCode(e.target.value)}>{coa.map((c) => <option key={c.code} value={c.code}>{c.code} · {c.name}</option>)}</select></div>
              </div>
              <div className="x-field"><label>Amount (Balanced Dr = Cr)</label><input className="x-input" required inputMode="decimal" value={jAmt} onChange={(e) => setJAmt(e.target.value)} placeholder="250.00" /></div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setJournalModal(false)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={busy}>Post Journal</button>
            </div>
          </form>
        </Modal>
      )}

      {yeModal && (
        <Modal title="Financial Year-End Closing Wizard" onClose={() => setYeModal(false)}>
          <form onSubmit={submitYearEnd}>
            <div className="x-modal-body">
              <div className="x-safeguard">
                <strong>Review before closing financial year:</strong><br />
                1. Calculates net profit up to the closing date.<br />
                2. Posts a balanced closing journal transferring profit to <strong>Retained Earnings</strong>.<br />
                3. Locks the accounting period through the closing date and logs the event in the audit trail.
              </div>
              <div className="x-form-row">
                <div className="x-field"><label>Financial Year Label</label><input className="x-input" required value={yeLabel} onChange={(e) => setYeLabel(e.target.value)} /></div>
                <div className="x-field"><label>Closing Date</label><input className="x-input" type="date" required value={yeDate} onChange={(e) => setYeDate(e.target.value)} /></div>
              </div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setYeModal(false)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={busy}>Close Financial Year</button>
            </div>
          </form>
        </Modal>
      )}

      {acctInviteModal && (
        <Modal title="Invite External Accountant (Read-Only)" onClose={() => setAcctInviteModal(false)}>
          {createdPackUrl ? (
            <div className="x-modal-body">
              <div className="x-notice"><strong>Read-only link created!</strong> Share this secure URL with your accountant (30-day expiry, revocable anytime):</div>
              <input className="x-input mono" readOnly value={createdPackUrl} onFocus={(e) => e.currentTarget.select()} />
            </div>
          ) : (
            <form onSubmit={submitInviteAccountant}>
              <div className="x-modal-body">
                <div className="x-form-row">
                  <div className="x-field"><label>Name</label><input className="x-input" required value={invName} onChange={(e) => setInvName(e.target.value)} /></div>
                  <div className="x-field"><label>Firm</label><input className="x-input" value={invFirm} onChange={(e) => setInvFirm(e.target.value)} /></div>
                </div>
                <div className="x-field"><label>Email</label><input className="x-input" type="email" required value={invEmail} onChange={(e) => setInvEmail(e.target.value)} /></div>
              </div>
              <div className="x-modal-foot">
                <button type="button" className="x-btn" onClick={() => setAcctInviteModal(false)}>Cancel</button>
                <button type="submit" className="x-btn primary" disabled={busy}>Create Read-Only Token</button>
              </div>
            </form>
          )}
        </Modal>
      )}

      {ruleModal && (
        <Modal title="New Bank Auto-Categorisation Rule" onClose={() => setRuleModal(false)}>
          <form onSubmit={submitBankRule}>
            <div className="x-modal-body">
              <div className="x-field"><label>Bank Description Keyword</label><input className="x-input" required value={ruleText} onChange={(e) => setRuleText(e.target.value)} placeholder="e.g. XERO, STRIPE, BUNNINGS" /></div>
              <div className="x-field"><label>Map to Account</label><select className="x-select" value={ruleCode} onChange={(e) => setRuleCode(e.target.value)}>{coa.map((c) => <option key={c.code} value={c.code}>{c.code} · {c.name}</option>)}</select></div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setRuleModal(false)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={busy}>Save Rule</button>
            </div>
          </form>
        </Modal>
      )}

      {txModal && (
        <Modal title="Record Owner Treasury Movement" onClose={() => setTxModal(false)}>
          <form onSubmit={submitTreasuryTx}>
            <div className="x-modal-body">
              <div className="x-form-row">
                <div className="x-field"><label>Type</label><select className="x-select" value={txKind} onChange={(e) => setTxKind(e.target.value)}><option value="deposit">Owner Capital Deposit</option><option value="withdrawal">Owner Drawings</option><option value="tax_reserve">Tax / GST Reserve</option><option value="transfer">Internal Transfer</option></select></div>
                <div className="x-field"><label>Amount</label><input className="x-input" required inputMode="decimal" value={txAmt} onChange={(e) => setTxAmt(e.target.value)} placeholder="500.00" /></div>
              </div>
              <div className="x-field"><label>Reference</label><input className="x-input" value={txRef} onChange={(e) => setTxRef(e.target.value)} placeholder="Capital injection / BAS transfer" /></div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setTxModal(false)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={busy}>Save Entry</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
