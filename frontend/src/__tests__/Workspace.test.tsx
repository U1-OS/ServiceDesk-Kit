import React from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CopilotDrawer } from "../components/CopilotDrawer";
import { SidebarShell } from "../components/SidebarShell";
import { TransactionEvidenceDrawer } from "../components/TransactionEvidenceDrawer";
import { DashboardPage } from "../pages/DashboardPage";
import { BankRecView } from "../pages/MoneyPages";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function mockFetchJson(routes: Record<string, any>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL) => {
    const url = String(input);
    for (const [pattern, handler] of Object.entries(routes)) {
      if (url.includes(pattern)) {
        const res = typeof handler === "function" ? handler(url) : handler;
        if (res instanceof Error) {
          throw res;
        }
        const status = res?.__status || 200;
        const body = res?.__body ?? res;
        return new Response(JSON.stringify(body), {
          status,
          headers: { "Content-Type": "application/json" },
        });
      }
    }
    return new Response(JSON.stringify({ detail: `Unhandled ${url}` }), { status: 404 });
  });
}

describe("ServiceDesk Kit V13 Accounting OS UI", () => {
  it("never falls back to $0.00 when dashboard API fails and supports retry", async () => {
    let calls = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      calls += 1;
      if (calls <= 2) {
        return new Response(JSON.stringify({ detail: "Database temporarily unreachable" }), { status: 503 });
      }
      if (url.includes("/api/analytics/overview")) {
        return new Response(
          JSON.stringify({
            basis: "cash",
            statement_date: "2026-12-09",
            as_of: "2026-12-09T10:00:00Z",
            currency: "AUD",
            tax_name: "GST",
            months: [{ label: "Dec", month: "2026-12", revenue_cents: 450000, expense_cents: 120000, profit_cents: 330000 }],
            scenarios: [{ key: "base", label: "Base Case", net_cash_30d_cents: 210000 }],
            health: { score: 92, grade: "A" },
            feed_health: { stale: false, health_score: 95, match_rate_pct: 100, open_count: 0, latest_import_filename: "anz.csv" },
            overdue_invoices: [],
            bills_due_soon: [],
            recent_activity: [],
            action_queue: [],
            kpis: {
              cash_at_bank_cents: 1250000,
              open_ar_cents: 84000,
              open_ap_cents: 22000,
              net_profit_cents: 330000,
              revenue_cents: 450000,
              overdue_count: 0,
              active_clients: 4,
              est_tax_cents: 15000,
              payroll_accrued_cents: 42000,
              forecast_30d_net_cents: 210000,
            },
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ currency: "AUD", feed_health: { stale: false } }), { status: 200 });
    });

    render(
      <DashboardPage
        businessName="Northbridge Advisory"
        onNavigate={() => {}}
        onOpenModal={() => {}}
        onInspectEvidence={() => {}}
      />
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("Database temporarily unreachable");
    expect(screen.queryByText("$0.00")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Retry/i }));
    expect(await screen.findByText("$12,500.00")).toBeInTheDocument();
    expect(screen.getByText(/Statement Date 2026-12-09/i)).toBeInTheDocument();
  });

  it("renders grouped responsive sidebar with RBAC visibility and rail toggle", () => {
    const onToggleRail = vi.fn();
    const { rerender } = render(
      <SidebarShell
        businessName="Acme Services"
        role="owner"
        userEmail="owner@example.test"
        userName="Rowan Blake"
        isDemo={true}
        route="dashboard"
        exceptionCount={3}
        sidebarRail={false}
        onToggleRail={onToggleRail}
        mobileOpen={false}
        onSetMobileOpen={() => {}}
        dark={false}
        onToggleDark={() => {}}
        reducedMotion={false}
        onToggleMotion={() => {}}
        createOpen={false}
        onSetCreateOpen={() => {}}
        userMenuOpen={false}
        onSetUserMenuOpen={() => {}}
        onNavigate={() => {}}
        onOpenPalette={() => {}}
        onToggleCopilot={() => {}}
        onOpenQuickModal={() => {}}
        onSignOut={() => {}}
      >
        <div>Body Content</div>
      </SidebarShell>
    );

    expect(screen.getByText("Demo")).toBeInTheDocument();
    expect(screen.getByText(/Workspace/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Backups/i })).toBeInTheDocument();
    expect(screen.getByLabelText("3 exceptions")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Collapse sidebar/i }));
    expect(onToggleRail).toHaveBeenCalled();

    rerender(
      <SidebarShell
        businessName="Acme Services"
        role="staff"
        userEmail="staff@example.test"
        userName="Staff User"
        isDemo={false}
        route="payroll"
        sidebarRail={true}
        onToggleRail={onToggleRail}
        mobileOpen={false}
        onSetMobileOpen={() => {}}
        dark={true}
        onToggleDark={() => {}}
        reducedMotion={true}
        onToggleMotion={() => {}}
        createOpen={false}
        onSetCreateOpen={() => {}}
        userMenuOpen={false}
        onSetUserMenuOpen={() => {}}
        onNavigate={() => {}}
        onOpenPalette={() => {}}
        onToggleCopilot={() => {}}
        onOpenQuickModal={() => {}}
        onSignOut={() => {}}
      >
        <div>Staff Body</div>
      </SidebarShell>
    );

    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.getByText(/Production/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Backups/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Payroll/i })).toBeInTheDocument();
  });

  it("displays full transaction evidence timeline in slide-over drawer", async () => {
    mockFetchJson({
      "/api/accounting/evidence/invoice/42": {
        entity_type: "invoice",
        entity_id: 42,
        review_state: "reconciled",
        confidence: "verified_with_fees",
        approved_by_name: "Rowan Blake",
        source_record: { kind: "booking", id: 9, title: "Strategy Session", date: "2026-12-01" },
        customer_or_supplier: { first_name: "Ava", last_name: "Chen" },
        invoice: { number: "INV-0042", amount_cents: 22000, balance_cents: 0, issue_date: "2026-12-01", due_date: "2026-12-15", currency: "AUD" },
        payments: [{ id: 88, receipt_number: "PAY-0088", kind: "payment", amount_cents: 22000, method: "stripe", received_on: "2026-12-02" }],
        refunds: [],
        fees_cents: 450,
        fees: [{ journal_id: 12, entry_date: "2026-12-02", memo: "Stripe fee split", fee_cents: 450 }],
        bank_transactions: [
          {
            id: 501,
            statement_date: "2026-12-03",
            amount_cents: 21550,
            import_date: "2026-12-04T09:00:00Z",
            import_filename: "cba-dec.csv",
            transaction_identifier: "fp-xyz-501",
            matched_by_name: "Rowan Blake",
          },
        ],
        audit_history: [
          { id: 1, action: "approve_invoice", created_at: "2026-12-01T10:00:00Z", actor_name: "Rowan Blake", actor_role: "owner", detail: "Approved" },
        ],
      },
    });

    render(<TransactionEvidenceDrawer target={{ entityType: "invoice", entityId: 42, label: "INV-0042" }} onClose={() => {}} />);

    expect(await screen.findByText(/Booking #9 — Strategy Session/i)).toBeInTheDocument();
    expect(screen.getAllByText(/INV-0042/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/PAY-0088/)).toBeInTheDocument();
    expect(screen.getByText(/fp-xyz-501/)).toBeInTheDocument();
    expect(screen.getByText(/approve_invoice/)).toBeInTheDocument();
  });

  it("resolves exceptions in Bank Reconciliation Exception Centre without window.prompt", async () => {
    const resolvedNotes: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/bank/lines")) {
        return new Response(JSON.stringify({ lines: [], counts: { open: 0, matched: 1, ignored: 0 } }), { status: 200 });
      }
      if (url.includes("/resolve")) {
        const body = JSON.parse(String(init?.body || "{}"));
        resolvedNotes.push(body.resolution_note);
        return new Response(JSON.stringify({ status: "resolved" }), { status: 200 });
      }
      if (url.includes("/api/accounting/exceptions")) {
        return new Response(
          JSON.stringify({
            feed_health: { stale: false, health_score: 88, match_rate_pct: 95, open_count: 1, latest_import_filename: "nab.csv", latest_posted_on: "2026-12-08" },
            open_count: 1,
            total_count: 1,
            by_category: { fee_adjusted_settlement: 1 },
            exceptions: [
              {
                key: "fee_settle:99",
                category: "fee_adjusted_settlement",
                severity: "medium",
                status: "open",
                title: "Fee-adjusted settlement candidate (INV-0099)",
                reason: "Deposit is $3.50 below invoice balance.",
                owner_name: "Rowan Blake",
                recommended_action: "Record split settlement",
                entity_type: "bank_line",
                entity_id: 99,
                amount_cents: 19650,
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/api/accounting/overview")) return new Response(JSON.stringify({ bank_rules: [] }), { status: 200 });
      return new Response(JSON.stringify({ invoices: [] }), { status: 200 });
    });

    const onToast = vi.fn();
    render(<BankRecView onToast={onToast} onInspectEvidence={() => {}} />);

    const excTab = await screen.findByRole("tab", { name: /Exception Centre/i });
    fireEvent.click(excTab);

    expect(await screen.findByText(/Fee-adjusted settlement candidate/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Resolve$/i }));
    expect(await screen.findByRole("dialog", { name: /Resolve Exception/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Confirm resolved/i }));

    await waitFor(() => expect(resolvedNotes[0]).toBe("Verified and reconciled"));
  });

  it("renders Copilot evidence citations and executes approve & rollback proposals", async () => {
    let status = "proposed";
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/copilot/actions/7/approve")) {
        status = "approved";
        return new Response(JSON.stringify({ status: "approved", result: { entity_type: "invoice", entity_id: 101 } }), { status: 200 });
      }
      if (url.includes("/api/copilot/actions/7/rollback")) {
        status = "rolled_back";
        return new Response(JSON.stringify({ status: "rolled_back" }), { status: 200 });
      }
      if (url.includes("/api/copilot/actions")) {
        return new Response(
          JSON.stringify({
            actions: [
              { id: 7, action_type: "draft_invoice", status, summary: "Draft invoice $250", payload: { amount_cents: 25000 } },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/api/copilot/ask")) {
        return new Response(
          JSON.stringify({
            data_mode: "demo_fictional",
            answer: "Estimated GST payable is $1,200.00.",
            explanation: "Summed payments minus expenses.",
            sql_citations: [{ source: "payments", filter: "voided_at IS NULL", rows_matched: 4 }],
            records_used: [{ table: "payments", id: 1, label: "Receipt PAY-1", date: "2026-12-01" }],
            assumptions: ["GST inclusive pricing."],
            data_gaps: ["2 bank lines remain open."],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    const onToast = vi.fn();
    render(<CopilotDrawer open={true} onClose={() => {}} onNavigate={() => {}} onToast={onToast} />);

    expect(await screen.findByText(/Proposal #7/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Approve & Apply/i }));
    expect(await screen.findByRole("button", { name: /Rollback Applied Change/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Rollback Applied Change/i }));
    await waitFor(() => expect(onToast).toHaveBeenCalledWith("Approved change rolled back cleanly."));

    const input = screen.getByLabelText("Ask AI Copilot");
    fireEvent.change(input, { target: { value: "What is my GST liability?" } });
    fireEvent.submit(input.closest("form")!);

    expect(await screen.findByText("Estimated GST payable is $1,200.00.")).toBeInTheDocument();
    expect(screen.getByText(/Demo \(Fictional Data\)/i)).toBeInTheDocument();
    expect(screen.getByText(/2 bank lines remain open/i)).toBeInTheDocument();
  });

  it("duplicates invoices, opens partial payment modal, and closes modal on Escape", async () => {
    let duplicated = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/duplicate")) {
        duplicated = true;
        return new Response(JSON.stringify({ id: 55, number: "INV-0055" }), { status: 201 });
      }
      if (url.includes("/api/invoices")) {
        return new Response(
          JSON.stringify({
            invoices: [
              {
                id: 12,
                number: "INV-0012",
                description: "Advisory Retainer",
                status: "issued",
                payment_status: "awaiting",
                amount_cents: 50000,
                paid_cents: 0,
                balance_cents: 50000,
                issue_date: "2026-12-01",
                due_date: "2026-12-15",
                currency: "AUD",
                first_name: "Mia",
                last_name: "Nguyen",
              },
            ],
            total: 1,
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ recurring: [], clients: [] }), { status: 200 });
    });

    const { InvoicesView } = await import("../pages/MoneyPages");
    const onToast = vi.fn();
    render(
      <InvoicesView
        isOwner={true}
        onOpenModal={() => {}}
        onToast={onToast}
        onInspectEvidence={() => {}}
        refreshKey={0}
      />
    );

    expect(await screen.findByText("INV-0012")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Duplicate$/i }));
    await waitFor(() => expect(duplicated).toBe(true));

    fireEvent.click(screen.getByRole("button", { name: /^Pay$/i }));
    expect(await screen.findByRole("dialog", { name: /Record Payment/i })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("saves onboarding wizard business, tax basis, FY start month, and super defaults", async () => {
    const calls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      calls.push(url);
      if (url.includes("/api/onboarding") && !url.includes("/onboarding/")) {
        return new Response(
          JSON.stringify({
            done: 3,
            total: 7,
            steps: [{ id: "business", done: true }, { id: "payments", done: false }],
            business: { business_name: "Harbour Consulting", contact_email: "ops@example.test", contact_phone: "0400", contact_address: "Sydney" },
            payments: { bank_details: "BSB 000-111", payment_terms_days: 14 },
            brand: { accent: "#0284c7" },
          }),
          { status: 200 }
        );
      }
      if (url.includes("/api/universal-config")) {
        return new Response(
          JSON.stringify({
            active: { country: "AU", industry: "general", fy_start_month: 7, default_accounting_basis: "cash", payment_terms_days: 14, pay_cycle: "fortnightly", super_rate_pct: 11.5 },
            countries: [{ code: "AU", name: "Australia", currency: "AUD", tax_label: "GST", business_number_label: "ABN" }],
            industries: [{ code: "general", name: "General Business" }],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ ok: true, done: 7, total: 7, steps: [] }), { status: 200 });
    });

    const { OnboardingWizardView } = await import("../pages/OperationsPages");
    const onToast = vi.fn();
    render(<OnboardingWizardView isOwner={true} isDemo={false} onToast={onToast} />);

    const saveBtn = await screen.findByRole("button", { name: /Save Configuration & Finish Setup/i });
    fireEvent.click(saveBtn);

    await waitFor(() => {
      expect(calls).toContain("/api/onboarding/business");
      expect(calls).toContain("/api/universal-config");
      expect(calls).toContain("/api/payroll/settings");
      expect(calls).toContain("/api/onboarding/finish");
    });
  });

  it("displays effective-dated historical pay rate schedule in Payroll", async () => {
    mockFetchJson({
      "/api/staff/5/rates": {
        rates: [{ id: 1, effective_from: "2026-07-01", hourly_rate_cents: 5200, super_rate_pct: 11.5, note: "FY27 award increase" }],
      },
      "/api/staff": {
        can_view_pay: true,
        workers: [{ id: 5, first_name: "Quinn", last_name: "Adeyemi", email: "quinn@example.test", role: "staff", job_title: "Lead", employee_code: "EMP-005", hourly_rate_cents: 5200 }],
      },
      "/api/leave": { requests: [] },
      "/api/timesheets": { entries: [], summary: { hours: 0, gross_pay_cents: 0 }, open_entry: null },
    });

    const { PayrollPage } = await import("../pages/PayrollPage");
    render(<PayrollPage isOwner={true} canManage={true} onToast={() => {}} />);

    fireEvent.click(await screen.findByRole("button", { name: /Rate History/i }));
    expect(await screen.findByText(/FY27 award increase/i)).toBeInTheDocument();
  });
});
