# Development Checklist — ServiceDesk Kit Business Operating System

This checklist tracks live implementation status against the Business Operating System specification. Every `[x]` item has been implemented, wired to real database records, and verified by automated tests and live browser inspection. External regulatory or third-party bank APIs that require official accreditation or merchant credentials are explicitly listed under **External Integration Boundaries**.

## 1. Visual Identity, Colour System & Appearance Modes (V12 Xero Business OS)
- [x] **Unified Xero-inspired Business OS SPA (`frontend/`)**: Complete React 19 + TypeScript + Vite architecture served at `/` (`frontend/dist`), with legacy fallback preserved at `/classic`
- [x] **Single Design Token System (`frontend/src/styles/xero.css`)**: Consistent Light (`#f4f6f8` canvas / `#ffffff` cards) & Dark (`#0c1017`) themes, `#1261a0` topbar, `tabular-nums`, semantic status pills, clean modals, slide-over drawers, financial safeguard banners, and responsive breakpoints (`<=960px` & two-row mobile topbar at `<=640px`)
- [x] **Accessibility & Navigation**: `⌘K` global Command Palette (`/api/accounting/search`), keyboard-accessible tabs (`role="tablist"` / `role="tab"` / `aria-selected`), Escape-to-close modals/drawers, and reduced-motion friendly styling

## 2. Business Command Centre & Financial Visualisations
- [x] Role-aware top bar with `+` Quick-Create menu (Invoice, Bill, Expense), global Search (`⌘K`), quiet Ask AI drawer trigger, Light/Dark toggle, and Account menu
- [x] Dashboard (`DashboardPage.tsx`): 4-card priority KPI strip (`Cash at Bank (1000)` via `cash_at_bank_cents`, `Collected Revenue`, `Total Expenses`, `Net Profit`), `Cash` vs `Accrual` segmented toggle, hoverable 6-month Cash In vs Out SVG bar chart with live tooltip, `Account Watchlist`, `Needs Attention` queue, and 1-click Bank Reconciliation jump

## 3. Interactive AI Business Copilot
- [x] Dedicated backend engine (`app/books/copilot.py` + `POST /api/copilot/ask`) strictly grounded in authorised database records (never invents figures; cites invoice numbers, bills, balances, and dates)
- [x] Natural-language financial queries: monthly profit & revenue, overdue invoices, expense comparison, duplicate transaction detection, unusual expense anomaly detection (>1.8× average), bank reconciliation match suggestions, cost-saving & actionable insights, 30-day cash flow forecast, tax/GST estimate, payroll summary, and direct navigation commands
- [x] Human-in-the-loop approval flow for draft creation (e.g. preparing a draft invoice returns a reviewable `Approve & Create Draft` card without auto-posting)
- [x] Floating violet/electric-blue animated Copilot Orb (`#copilot-fab`) & slide-over chat drawer (`#copilot-drawer`) accessible from every page

## 4. Core Accounting Engine
- [x] Double-entry bookkeeping, Chart of Accounts, General Ledger & Manual Journals (`app/books/accounting.py`)
- [x] Cash vs. Accrual accounting basis toggle on Command Centre & analytics + 1-click CSV chart export (`GET /api/analytics/export.csv`)
- [x] Drag-and-drop Command Centre dashboard widgets with persistent layout order & Reset Layout
- [x] Accounts Receivable (Invoices, Quick Charge POS, Recurring Invoices, Credit Notes/Refunds, Batch Overdue Reminders)
- [x] Accounts Payable (Supplier Bills, Smart Bill/Receipt Auto-Scan, 1-click Pay from Bank, AU 120-char ABA Batch Payment File Export)
- [x] Quotes & Estimates with interactive Digital Signature Pad (`POST /api/accounting/quotes/{id}/sign`) & 1-click Convert to Invoice (`business_quotes`)
- [x] Multi-Location / Multi-Entity Switcher (`business_entities`)
- [x] Profit & Loss, Balance Sheet, AR/AP Ageing, 30-day Cash Flow Forecast, Trial Balance CSV
- [x] Inventory & Stock tracking + Projects Profitability + Auto Tax Vault
- [x] Smart Bank Auto-Rules & Stripe/Square Payout Fee Splitter
- [x] Fixed Assets Register & Straight-Line Depreciation (`fixed_assets` + 1-click balanced depreciation journal `DR 6600 / CR 1590`)
- [x] Locked Accounting Periods / Lock Date (`accounting_lock_date`) + Financial Year-End Closing Wizard (`POST /api/accounting/year-end-close`)
- [x] External Accountant Read-Only Access (`accountant_access` + revocable read-only `/api/accounting/accountant-pack?token=...`)
- [x] Customer Loyalty & Points Program (`loyalty_ledger` + award/redeem with overdraft protection)
- [x] Purchase Orders (`purchase_orders` + 1-click Convert PO to Supplier Bill)
- [x] Smart Automation Centre (`automation_rules` with configurable toggles, schedules, manual `Run Now`, and run history)

## 5. Banking, Treasury, Workforce & Universal Config
- [x] Owner Money & Treasury (`app/books/treasury.py`), Linked Business Bank Account, Direct Staff/Bill/Refund Payouts, PayID/Stripe/Apple Pay/Google Pay
- [x] Worker Profiles (`app/books/staffing.py`), editable Staff IDs, hire tenure, Resume/CV uploads, strict coworker privacy & Owner-only pay-rate visibility
- [x] Shift Time Clock (Start/Finish Shift), Weekly/Fortnightly/Monthly auto-payslips with Annual/Sick/Unpaid leave tracking
- [x] Document Template Studio (6 layouts, Return/Restock Slip, 25+ currencies)
- [x] Universal Configuration Center (14 global country/tax/payroll presets, 5 industry presets, portable non-secret JSON export)
- [x] Security Center (radial score ring, active devices, all-users 2FA check, audit log)

## 6. External Integration Boundaries (Not Simulated)
- **Live Bank Feeds (CDR Open Banking / Basiq / Plaid / Yodlee):** Requires official provider accreditation and merchant API credentials. Currently supported via CSV/OFX bank statement import + Smart Bank Auto-Rules + Stripe webhook sync.
- **Direct ATO Single Touch Payroll (STP Phase 2) & BAS Electronic Lodgement:** Requires ATO DSP registration and accredited SBR gateway. Currently supported via structured BAS/GST summary exports and payroll summary exports ready for registered BAS agents/accountants.
- **External LLM API Keys:** The built-in AI Business Copilot runs deterministically over real SQL queries on the user's authorised database without leaking financial data to external third-party AI APIs.

## 7. Verification Status
- [x] `cd frontend && npx tsc --noEmit && npm run build` — PASSED (clean TypeScript + Vite production bundle built to `frontend/dist`)
- [x] `scripts/check_unbranded.py` — PASSED (0 niche/forbidden identifiers)
- [x] `scripts/check_i18n.py` — PASSED (1,955 keys matched across all 6 locales: `en`, `es`, `fr`, `de`, `pt`, `zh-Hans`)
- [x] Live browser QA across Desktop (`1280×800`) and Mobile (`390×844`) on V12 Business OS UI: verified Auth/MFA gating (`GET /api/session`), Dashboard, Business (Invoices, Quotes + Signature Pad, Bills, Expenses, POs, Inventory), Accounting (Bank Rec + Rules, Treasury, Reports & GST/BAS, COA/Journals, Fixed Assets, Lock Dates, Automations), Payroll (`Start Shift` / `Finish Shift` time clock, Leave, Owner Payslips), Contacts/Bookings/Loyalty, Settings, `⌘K` Command Palette, Ask AI receivables matching ledger totals, and Light/Dark toggle — PASSED (0 console errors, 0 failed 4xx/5xx requests).
- [x] Full Python & Node verification suite on SQLite (`tsc`, Vite build, `scripts/check_unbranded.py`, `scripts/check_i18n.py`, `node --test tests/copilot_copy.test.cjs` 2 passed, `pytest tests -q` 139 passed / 2 skipped without `KIT_TEST_POSTGRES_URL`)
- [ ] Owner to review and merge PR, then run staging deployment and offsite recovery drills on the target infrastructure.
