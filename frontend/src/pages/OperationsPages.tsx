import React, { useCallback, useEffect, useRef, useState } from "react";
import { api, fmtDate, fmtMoney, toCents } from "../api";
import { IconCheck, IconPlus, IconRocket } from "../components/Icons";
import { Modal } from "../components/Modal";
import { RouteId } from "../components/nav";
import { Badge, EmptyState, ErrorBanner, LoadingCard } from "../components/StateNotice";

/* ============================================================================
   QUOTES VIEW (with Canvas Signature & One-Click Convert to Invoice)
   ============================================================================ */
export function QuotesView({
  onToast,
  onNavigate,
}: {
  onToast: (msg: string, bad?: boolean) => void;
  onNavigate: (r: RouteId) => void;
}) {
  const [quotes, setQuotes] = useState<any[]>([]);
  const [clients, setClients] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const [createModal, setCreateModal] = useState(false);
  const [clientId, setClientId] = useState("");
  const [title, setTitle] = useState("");
  const [amt, setAmt] = useState("");

  const [signTarget, setSignTarget] = useState<any>(null);
  const [signerName, setSignerName] = useState("");
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const drawingRef = useRef(false);
  const lastRef = useRef<[number, number]>([0, 0]);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const ac = await api("/api/accounting/overview");
      setQuotes(ac?.quotes || []);
      setClients(ac?.clients || []);
    } catch (err: any) {
      setError(err?.message || "Failed to load quotes.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function pointerCoords(e: React.PointerEvent<HTMLCanvasElement>): [number, number] {
    const rect = e.currentTarget.getBoundingClientRect();
    return [e.clientX - rect.left, e.clientY - rect.top];
  }

  function drawDotSegment(a: [number, number], b: [number, number]) {
    const ctx = canvasRef.current?.getContext("2d");
    if (!ctx) return;
    ctx.fillStyle = "#0b1628";
    const dx = b[0] - a[0];
    const dy = b[1] - a[1];
    const steps = Math.max(1, Math.ceil(Math.hypot(dx, dy) / 2));
    for (let i = 0; i <= steps; i++) {
      const px = a[0] + (dx * i) / steps;
      const py = a[1] + (dy * i) / steps;
      ctx.beginPath();
      ctx.arc(px, py, 1.6, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  async function submitQuote(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api("/api/accounting/quotes", {
        method: "POST",
        body: JSON.stringify({
          family_id: Number(clientId || clients[0]?.id || 0),
          title,
          amount_cents: toCents(amt),
          expiry_date: new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 10),
        }),
      });
      onToast("Quote created.");
      setCreateModal(false);
      setTitle("");
      setAmt("");
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not create quote.", true);
    } finally {
      setBusy(false);
    }
  }

  async function submitSign(e: React.FormEvent) {
    e.preventDefault();
    if (!signTarget || !canvasRef.current) return;
    setBusy(true);
    try {
      await api(`/api/accounting/quotes/${signTarget.id}/sign`, {
        method: "POST",
        body: JSON.stringify({
          signer_name: signerName,
          signature_data: canvasRef.current.toDataURL("image/png"),
        }),
      });
      onToast(`Quote ${signTarget.quote_number} accepted & signed.`);
      setSignTarget(null);
      setSignerName("");
      load();
    } catch (err: any) {
      onToast(err?.message || "Signature failed.", true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Quotes &amp; Client Proposals</h1>
          <p className="sd-page-sub">Prepare estimates, capture client e-signatures, and convert approved quotes to draft invoices</p>
        </div>
        <div className="sd-head-actions">
          <button type="button" className="sd-btn primary" onClick={() => setCreateModal(true)}>
            <IconPlus size={14} /> New Quote
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && quotes.length === 0 && <LoadingCard lines={4} />}

      {!error && !loading && (
        <section className="sd-card">
          {quotes.length === 0 ? (
            <EmptyState title="No quotes issued yet" detail="Create a quote to send for signature and convert directly into an invoice." />
          ) : (
            <div className="sd-table-wrap">
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Quote #</th>
                    <th>Proposal Title</th>
                    <th>Expires</th>
                    <th>Status</th>
                    <th className="num">Amount</th>
                    <th style={{ textAlign: "right" }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {quotes.map((q) => (
                    <tr key={q.id}>
                      <td className="mono"><strong>{q.quote_number}</strong></td>
                      <td>
                        <strong>{q.title}</strong>
                        {q.signer_name && <div style={{ fontSize: 12, color: "var(--muted)" }}>Signed by {q.signer_name}</div>}
                      </td>
                      <td>{fmtDate(q.expiry_date)}</td>
                      <td>
                        <Badge tone={q.status === "converted" || q.status === "accepted" ? "emerald" : "accent"}>{q.status}</Badge>
                      </td>
                      <td className="num"><strong>{fmtMoney(q.amount_cents)}</strong></td>
                      <td style={{ textAlign: "right" }}>
                        <div className="sd-chip-row" style={{ justifyContent: "flex-end" }}>
                          {q.status === "open" && (
                            <button type="button" className="sd-btn sm" onClick={() => { setSignTarget(q); setSignerName(""); }}>
                              Sign Quote
                            </button>
                          )}
                          {q.status !== "converted" && (
                            <button
                              type="button"
                              className="sd-btn emerald sm"
                              disabled={busy}
                              onClick={async () => {
                                setBusy(true);
                                try {
                                  const res = await api(`/api/accounting/quotes/${q.id}/convert`, { method: "POST" });
                                  onToast(`Converted to invoice ${res.number || ""}.`);
                                  load();
                                  onNavigate("invoices");
                                } catch (err: any) {
                                  onToast(err?.message || "Conversion failed.", true);
                                } finally {
                                  setBusy(false);
                                }
                              }}
                            >
                              Convert to Invoice
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {createModal && (
        <Modal title="Create Customer Quote" onClose={() => setCreateModal(false)}>
          <form onSubmit={submitQuote}>
            <div className="sd-modal-body">
              <div className="sd-field">
                <label>Client</label>
                <select className="sd-select" value={clientId} onChange={(e) => setClientId(e.target.value)} required>
                  <option value="">Select client...</option>
                  {clients.map((c) => <option key={c.id} value={c.id}>{c.first_name} {c.last_name}</option>)}
                </select>
              </div>
              <div className="sd-field">
                <label>Proposal Summary</label>
                <input className="sd-input" required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Q2 Advisory Retainer" />
              </div>
              <div className="sd-field">
                <label>Amount (AUD)</label>
                <input className="sd-input num" type="number" step="0.01" min="0.01" required value={amt} onChange={(e) => setAmt(e.target.value)} />
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setCreateModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary" disabled={busy}>Save Quote</button>
            </div>
          </form>
        </Modal>
      )}

      {signTarget && (
        <Modal title={`Sign Quote ${signTarget.quote_number}`} onClose={() => setSignTarget(null)}>
          <form onSubmit={submitSign}>
            <div className="sd-modal-body">
              <div className="sd-field">
                <label>Signer Full Name</label>
                <input className="sd-input" required value={signerName} onChange={(e) => setSignerName(e.target.value)} placeholder="Client Name" />
              </div>
              <div className="sd-field">
                <label>Signature Pad</label>
                <canvas
                  ref={canvasRef}
                  width={440}
                  height={120}
                  style={{ width: "100%", height: 120, background: "#ffffff", border: "1px solid var(--line-strong)", borderRadius: 8, touchAction: "none" }}
                  onPointerDown={(e) => {
                    drawingRef.current = true;
                    const pos = pointerCoords(e);
                    lastRef.current = pos;
                    drawDotSegment(pos, pos);
                  }}
                  onPointerMove={(e) => {
                    if (!drawingRef.current) return;
                    const pos = pointerCoords(e);
                    drawDotSegment(lastRef.current, pos);
                    lastRef.current = pos;
                  }}
                  onPointerUp={() => { drawingRef.current = false; }}
                />
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setSignTarget(null)}>Cancel</button>
              <button type="submit" className="sd-btn emerald" disabled={busy}>Accept &amp; Sign</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}

/* ============================================================================
   PURCHASE ORDERS & INVENTORY VIEW
   ============================================================================ */
export function PurchaseOrdersView({
  onToast,
  onNavigate,
}: {
  onToast: (msg: string, bad?: boolean) => void;
  onNavigate: (r: RouteId) => void;
}) {
  const [pos, setPos] = useState<any[]>([]);
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [poModal, setPoModal] = useState(false);
  const [sup, setSup] = useState("");
  const [amt, setAmt] = useState("");
  const [notes, setNotes] = useState("");
  const [skuModal, setSkuModal] = useState(false);
  const [skuCode, setSkuCode] = useState("");
  const [skuName, setSkuName] = useState("");
  const [skuSell, setSkuSell] = useState("");
  const [skuQty, setSkuQty] = useState("10");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [ad, ac] = await Promise.all([api("/api/accounting/advanced"), api("/api/accounting/overview")]);
      setPos(ad?.purchase_orders || []);
      setItems(ac?.inventory || []);
    } catch (err: any) {
      setError(err?.message || "Failed to load purchase orders.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Purchase Orders &amp; Inventory</h1>
          <p className="sd-page-sub">Authorize supplier orders, convert approved POs to Bills, and track stock reorder thresholds</p>
        </div>
        <div className="sd-head-actions">
          <button type="button" className="sd-btn" onClick={() => setSkuModal(true)}>
            <IconPlus size={14} /> Add Stock SKU
          </button>
          <button type="button" className="sd-btn primary" onClick={() => setPoModal(true)}>
            <IconPlus size={14} /> New Purchase Order
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && pos.length === 0 && <LoadingCard lines={4} />}

      {!error && !loading && (
        <div className="sd-grid-2">
          <section className="sd-card">
            <div className="sd-card-head">
              <h2 className="sd-card-title">Purchase Orders ({pos.length})</h2>
            </div>
            {pos.length === 0 ? (
              <EmptyState title="No purchase orders" detail="Issue a PO before committing supplier expenditure." />
            ) : (
              <div className="sd-table-wrap">
                <table className="sd-table">
                  <thead>
                    <tr>
                      <th>PO # / Supplier</th>
                      <th>Status</th>
                      <th className="num">Amount</th>
                      <th style={{ textAlign: "right" }}>Convert</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pos.map((p) => (
                      <tr key={p.id}>
                        <td>
                          <strong className="mono">{p.po_number}</strong>
                          <div style={{ fontSize: 12, color: "var(--muted)" }}>{p.supplier} · {p.notes}</div>
                        </td>
                        <td><Badge tone={p.status === "converted" ? "emerald" : "accent"}>{p.status}</Badge></td>
                        <td className="num"><strong>{fmtMoney(p.amount_cents)}</strong></td>
                        <td style={{ textAlign: "right" }}>
                          {p.status !== "converted" && (
                            <button
                              type="button"
                              className="sd-btn emerald sm"
                              onClick={async () => {
                                await api(`/api/accounting/purchase-orders/${p.id}/convert`, { method: "POST" });
                                onToast(`PO ${p.po_number} converted into Supplier Bill.`);
                                load();
                                onNavigate("bills");
                              }}
                            >
                              Convert to Bill
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="sd-card">
            <div className="sd-card-head">
              <h2 className="sd-card-title">Inventory &amp; Services ({items.length})</h2>
            </div>
            {items.length === 0 ? (
              <EmptyState title="No stock SKUs" detail="Track stocked items and reorder alerts here." />
            ) : (
              <div className="sd-table-wrap">
                <table className="sd-table">
                  <thead>
                    <tr>
                      <th>SKU / Item</th>
                      <th className="num">On Hand</th>
                      <th className="num">Sell Price</th>
                      <th style={{ textAlign: "right" }}>Adjust</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((it) => (
                      <tr key={it.id}>
                        <td>
                          <strong className="mono">{it.sku}</strong> — {it.name}
                          {it.qty_on_hand <= it.reorder_level && (
                            <div style={{ fontSize: 11.5, color: "var(--amber)" }}>Low stock (reorder &le; {it.reorder_level})</div>
                          )}
                        </td>
                        <td className="num">{it.qty_on_hand}</td>
                        <td className="num">{fmtMoney(it.sell_price_cents)}</td>
                        <td style={{ textAlign: "right" }}>
                          <div className="sd-chip-row" style={{ justifyContent: "flex-end" }}>
                            <button
                              type="button"
                              className="sd-btn sm"
                              onClick={async () => {
                                await api(`/api/accounting/inventory/${it.id}/adjust`, {
                                  method: "POST",
                                  body: JSON.stringify({ delta: 1 }),
                                });
                                load();
                              }}
                            >
                              +1
                            </button>
                            <button
                              type="button"
                              className="sd-btn sm"
                              onClick={async () => {
                                await api(`/api/accounting/inventory/${it.id}/adjust`, {
                                  method: "POST",
                                  body: JSON.stringify({ delta: -1 }),
                                });
                                load();
                              }}
                            >
                              -1
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}

      {poModal && (
        <Modal title="Create Purchase Order" onClose={() => setPoModal(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await api("/api/accounting/purchase-orders", {
                method: "POST",
                body: JSON.stringify({ supplier: sup, amount_cents: toCents(amt), notes }),
              });
              onToast("Purchase order issued.");
              setPoModal(false);
              load();
            }}
          >
            <div className="sd-modal-body">
              <div className="sd-field"><label>Supplier</label><input className="sd-input" required value={sup} onChange={(e) => setSup(e.target.value)} /></div>
              <div className="sd-field"><label>Order Amount (AUD)</label><input className="sd-input num" type="number" step="0.01" required value={amt} onChange={(e) => setAmt(e.target.value)} /></div>
              <div className="sd-field"><label>Notes</label><input className="sd-input" value={notes} onChange={(e) => setNotes(e.target.value)} /></div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setPoModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary">Create PO</button>
            </div>
          </form>
        </Modal>
      )}

      {skuModal && (
        <Modal title="Add Stock SKU" onClose={() => setSkuModal(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await api("/api/accounting/inventory", {
                method: "POST",
                body: JSON.stringify({ sku: skuCode, name: skuName, sell_price_cents: toCents(skuSell), qty_on_hand: Number(skuQty || 0) }),
              });
              onToast("Inventory SKU saved.");
              setSkuModal(false);
              load();
            }}
          >
            <div className="sd-modal-body">
              <div className="sd-form-grid">
                <div className="sd-field"><label>SKU Code</label><input className="sd-input mono" required value={skuCode} onChange={(e) => setSkuCode(e.target.value)} /></div>
                <div className="sd-field"><label>Item Name</label><input className="sd-input" required value={skuName} onChange={(e) => setSkuName(e.target.value)} /></div>
              </div>
              <div className="sd-form-grid">
                <div className="sd-field"><label>Sell Price</label><input className="sd-input num" type="number" step="0.01" required value={skuSell} onChange={(e) => setSkuSell(e.target.value)} /></div>
                <div className="sd-field"><label>Opening Qty</label><input className="sd-input num" type="number" value={skuQty} onChange={(e) => setSkuQty(e.target.value)} /></div>
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setSkuModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary">Save SKU</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}

/* ============================================================================
   FIXED ASSETS & DEPRECIATION REGISTER
   ============================================================================ */
export function FixedAssetsView({ onToast }: { onToast: (msg: string, bad?: boolean) => void }) {
  const [assets, setAssets] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [modal, setModal] = useState(false);
  const [name, setName] = useState("");
  const [cost, setCost] = useState("");
  const [months, setMonths] = useState("36");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const ad = await api("/api/accounting/advanced");
      setAssets(ad?.fixed_assets || []);
    } catch (err: any) {
      setError(err?.message || "Failed to load fixed assets.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Fixed Asset Register &amp; Depreciation</h1>
          <p className="sd-page-sub">Track equipment purchases, written-down book value, and post straight-line monthly depreciation journals</p>
        </div>
        <div className="sd-head-actions">
          <button type="button" className="sd-btn primary" onClick={() => setModal(true)}>
            <IconPlus size={14} /> Register Asset
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && assets.length === 0 && <LoadingCard lines={4} />}

      {!error && !loading && (
        <section className="sd-card">
          {assets.length === 0 ? (
            <EmptyState title="No fixed assets registered" detail="Register capital equipment above to automate monthly depreciation entries." />
          ) : (
            <div className="sd-table-wrap">
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Asset Name</th>
                    <th>Acquired / Life</th>
                    <th className="num">Original Cost</th>
                    <th className="num">Accum. Depr</th>
                    <th className="num">Book Value</th>
                    <th style={{ textAlign: "right" }}>Run Journal</th>
                  </tr>
                </thead>
                <tbody>
                  {assets.map((a) => {
                    const nbv = Math.max(0, Number(a.cost_cents || 0) - Number(a.accumulated_depr_cents || 0));
                    return (
                      <tr key={a.id}>
                        <td><strong>{a.name}</strong></td>
                        <td>{fmtDate(a.purchase_date)} · {a.useful_life_months}m</td>
                        <td className="num">{fmtMoney(a.cost_cents)}</td>
                        <td className="num">{fmtMoney(a.accumulated_depr_cents)}</td>
                        <td className="num"><strong>{fmtMoney(nbv)}</strong></td>
                        <td style={{ textAlign: "right" }}>
                          <button
                            type="button"
                            className="sd-btn sm"
                            onClick={async () => {
                              try {
                                const res = await api(`/api/accounting/fixed-assets/${a.id}/depreciate`, { method: "POST" });
                                onToast(`Posted monthly depreciation (${fmtMoney(res.amount_cents)}).`);
                                load();
                              } catch (err: any) {
                                onToast(err?.message || "Depreciation journal failed.", true);
                              }
                            }}
                          >
                            Post Monthly Depreciation
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {modal && (
        <Modal title="Register Capital Fixed Asset" onClose={() => setModal(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await api("/api/accounting/fixed-assets", {
                method: "POST",
                body: JSON.stringify({
                  name,
                  asset_code: "1500",
                  purchase_date: new Date().toISOString().slice(0, 10),
                  cost_cents: toCents(cost),
                  useful_life_months: Number(months || 36),
                }),
              });
              onToast("Fixed asset registered.");
              setModal(false);
              load();
            }}
          >
            <div className="sd-modal-body">
              <div className="sd-field"><label>Asset Description</label><input className="sd-input" required value={name} onChange={(e) => setName(e.target.value)} placeholder="MacBook Pro Workstation" /></div>
              <div className="sd-form-grid">
                <div className="sd-field"><label>Purchase Cost</label><input className="sd-input num" type="number" step="0.01" required value={cost} onChange={(e) => setCost(e.target.value)} /></div>
                <div className="sd-field"><label>Useful Life (Months)</label><input className="sd-input num" type="number" min="1" required value={months} onChange={(e) => setMonths(e.target.value)} /></div>
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary">Register Asset</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}

/* ============================================================================
   GUIDED SETUP & ONBOARDING WIZARD (Complete Business & Tax Configuration)
   ============================================================================ */
export function OnboardingWizardView({
  isOwner,
  isDemo,
  onToast,
  onFinished,
}: {
  isOwner: boolean;
  isDemo: boolean;
  onToast: (msg: string, bad?: boolean) => void;
  onFinished?: () => void;
}) {
  const [onb, setOnb] = useState<any>(null);
  const [ucfg, setUcfg] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Business identity
  const [bName, setBName] = useState("");
  const [bLegal, setBLegal] = useState("");
  const [bAbn, setBAbn] = useState("");
  const [bEmail, setBEmail] = useState("");
  const [bPhone, setBPhone] = useState("");
  const [bAddr, setBAddr] = useState("");

  // Jurisdiction, Tax & Payroll
  const [country, setCountry] = useState("AU");
  const [industry, setIndustry] = useState("general");
  const [fyMonth, setFyMonth] = useState("7");
  const [basis, setBasis] = useState("cash");
  const [terms, setTerms] = useState("14");
  const [payCycle, setPayCycle] = useState("fortnightly");
  const [superPct, setSuperPct] = useState("11.5");

  // Payments & Brand
  const [bankDetails, setBankDetails] = useState("");
  const [accent, setAccent] = useState("#0284c7");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [ob, uc] = await Promise.all([api("/api/onboarding"), api("/api/universal-config")]);
      setOnb(ob);
      setUcfg(uc);
      setBName(ob.business?.business_name || "");
      setBEmail(ob.business?.contact_email || "");
      setBPhone(ob.business?.contact_phone || "");
      setBAddr(ob.business?.contact_address || "");
      setBankDetails(ob.payments?.bank_details || "");
      setTerms(String(uc.active?.payment_terms_days ?? ob.payments?.payment_terms_days ?? 7));
      setAccent(ob.brand?.accent || "#0284c7");
      setCountry(uc.active?.country || "AU");
      setIndustry(uc.active?.industry || "general");
      setFyMonth(String(uc.active?.fy_start_month || 7));
      setBasis(uc.active?.default_accounting_basis || "cash");
      setPayCycle(uc.active?.pay_cycle || "fortnightly");
      setSuperPct(String(uc.active?.super_rate_pct ?? 11.5));
      setBLegal(uc.active?.legal_name || "");
      setBAbn(uc.active?.business_number || "");
    } catch (err: any) {
      setError(err?.message || "Failed to load setup wizard.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function saveAll(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api("/api/onboarding/business", {
        method: "PUT",
        body: JSON.stringify({
          business_name: bName,
          tagline: "Accounting & Service Operations",
          contact_email: bEmail,
          contact_phone: bPhone,
          contact_address: bAddr,
          website: "",
        }),
      });
      await api("/api/onboarding/payments", {
        method: "PUT",
        body: JSON.stringify({
          bank_details: bankDetails,
          payment_terms_days: Number(terms || 7),
        }),
      });
      await api("/api/onboarding/brand", {
        method: "PUT",
        body: JSON.stringify({ accent }),
      });
      if (isOwner) {
        await api("/api/universal-config", {
          method: "PUT",
          body: JSON.stringify({
            country,
            industry,
            fy_start_month: Number(fyMonth || 7),
            default_accounting_basis: basis,
            payment_terms_days: Number(terms || 7),
            legal_name: bLegal,
            business_number: bAbn,
          }),
        });
        await api("/api/payroll/settings", {
          method: "PUT",
          body: JSON.stringify({
            pay_cycle: payCycle,
            super_rate_pct: Number(superPct || 11.5),
            auto_generate: true,
          }),
        });
      }
      await api("/api/onboarding/finish", { method: "POST" });
      onToast("Workspace configuration saved and onboarding marked complete.");
      load();
      onFinished?.();
    } catch (err: any) {
      onToast(err?.message || "Could not save onboarding settings.", true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Business Setup &amp; Accounting Wizard</h1>
          <p className="sd-page-sub">
            Configure Australian business identity, ABN, financial year, GST basis, payroll super, bank instructions, and branding
          </p>
        </div>
        <Badge tone={isDemo ? "amber" : "emerald"}>
          <IconRocket size={13} /> {onb ? `${onb.done}/${onb.total} steps complete` : "Wizard"}
        </Badge>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && !onb && <LoadingCard lines={6} />}

      {!error && onb && (
        <form onSubmit={saveAll}>
          <div className="sd-grid-2">
            <section className="sd-card">
              <div className="sd-card-head"><h2 className="sd-card-title">1. Business Identity &amp; Compliance</h2></div>
              <div className="sd-card-body">
                <div className="sd-field"><label>Trading Name</label><input className="sd-input" required value={bName} onChange={(e) => setBName(e.target.value)} /></div>
                <div className="sd-form-grid">
                  <div className="sd-field"><label>Legal Entity Name</label><input className="sd-input" value={bLegal} onChange={(e) => setBLegal(e.target.value)} /></div>
                  <div className="sd-field"><label>{ucfg?.active?.business_number_label || "ABN"} / Tax ID</label><input className="sd-input mono" value={bAbn} onChange={(e) => setBAbn(e.target.value)} placeholder="53 004 085 616" /></div>
                </div>
                <div className="sd-form-grid">
                  <div className="sd-field"><label>Accounts Email</label><input className="sd-input" type="email" value={bEmail} onChange={(e) => setBEmail(e.target.value)} /></div>
                  <div className="sd-field"><label>Phone</label><input className="sd-input" value={bPhone} onChange={(e) => setBPhone(e.target.value)} /></div>
                </div>
                <div className="sd-field"><label>Business Address</label><input className="sd-input" value={bAddr} onChange={(e) => setBAddr(e.target.value)} /></div>
              </div>
            </section>

            <section className="sd-card">
              <div className="sd-card-head"><h2 className="sd-card-title">2. Tax, Currency &amp; Financial Year</h2></div>
              <div className="sd-card-body">
                <div className="sd-form-grid">
                  <div className="sd-field">
                    <label>Jurisdiction Preset</label>
                    <select className="sd-select" value={country} onChange={(e) => setCountry(e.target.value)} disabled={!isOwner}>
                      {(ucfg?.countries || [{ code: "AU", name: "Australia" }]).map((c: any) => (
                        <option key={c.code} value={c.code}>{c.name} ({c.currency} · {c.tax_label})</option>
                      ))}
                    </select>
                  </div>
                  <div className="sd-field">
                    <label>Business Sector</label>
                    <select className="sd-select" value={industry} onChange={(e) => setIndustry(e.target.value)} disabled={!isOwner}>
                      {(ucfg?.industries || [{ code: "general", name: "General Business" }]).map((ind: any) => (
                        <option key={ind.code} value={ind.code}>{ind.name}</option>
                      ))}
                    </select>
                  </div>
                </div>
                <div className="sd-form-grid">
                  <div className="sd-field">
                    <label>Default Accounting Basis</label>
                    <select className="sd-select" value={basis} onChange={(e) => setBasis(e.target.value)}>
                      <option value="cash">Cash Basis (AU Small Business default)</option>
                      <option value="accrual">Accrual Basis</option>
                    </select>
                  </div>
                  <div className="sd-field">
                    <label>Financial Year Start Month</label>
                    <select className="sd-select" value={fyMonth} onChange={(e) => setFyMonth(e.target.value)}>
                      <option value="7">July (Australian FY Jul–Jun)</option>
                      <option value="4">April (UK / NZ / JP)</option>
                      <option value="1">January (Calendar Year)</option>
                    </select>
                  </div>
                </div>
                <div className="sd-form-grid">
                  <div className="sd-field"><label>Default Invoice Terms (days)</label><input className="sd-input num" type="number" min="0" max="365" value={terms} onChange={(e) => setTerms(e.target.value)} /></div>
                  <div className="sd-field"><label>Invoice Accent Hex</label><input className="sd-input mono" value={accent} onChange={(e) => setAccent(e.target.value)} /></div>
                </div>
              </div>
            </section>

            <section className="sd-card">
              <div className="sd-card-head"><h2 className="sd-card-title">3. Bank Details &amp; Payroll Defaults</h2></div>
              <div className="sd-card-body">
                <div className="sd-field">
                  <label>EFT / BSB &amp; Account Instructions (shown on invoices)</label>
                  <textarea className="sd-textarea" rows={3} value={bankDetails} onChange={(e) => setBankDetails(e.target.value)} placeholder="Account Name · BSB 000-000 · Acc 12345678 · PayID ..." />
                </div>
                <div className="sd-form-grid">
                  <div className="sd-field">
                    <label>Default Pay Cycle</label>
                    <select className="sd-select" value={payCycle} onChange={(e) => setPayCycle(e.target.value)}>
                      <option value="weekly">Weekly</option>
                      <option value="fortnightly">Fortnightly</option>
                      <option value="monthly">Monthly</option>
                    </select>
                  </div>
                  <div className="sd-field"><label>Super Guarantee Rate (%)</label><input className="sd-input num" type="number" step="0.1" value={superPct} onChange={(e) => setSuperPct(e.target.value)} /></div>
                </div>
              </div>
            </section>

            <section className="sd-card">
              <div className="sd-card-head"><h2 className="sd-card-title">4. Readiness Checklist</h2></div>
              <div className="sd-card-body">
                <div style={{ display: "grid", gap: 6, marginBottom: 14 }}>
                  {(onb.steps || []).map((st: any) => (
                    <div key={st.id} style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
                      <span style={{ textTransform: "capitalize" }}>{st.id}</span>
                      <Badge tone={st.done ? "emerald" : "amber"}>{st.done ? "Complete" : "Pending"}</Badge>
                    </div>
                  ))}
                </div>
                <button type="submit" className="sd-btn emerald" style={{ width: "100%" }} disabled={busy}>
                  <IconCheck size={15} /> {busy ? "Saving Setup..." : "Save Configuration & Finish Setup"}
                </button>
              </div>
            </section>
          </div>
        </form>
      )}
    </div>
  );
}
