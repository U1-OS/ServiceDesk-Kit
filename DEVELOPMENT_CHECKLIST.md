# Development Checklist — ServiceDesk Kit Business Operating System

This checklist tracks live implementation status against the Business Operating System specification. Every `[x]` item has been implemented, wired to real database records, and verified by automated tests and live browser inspection. External regulatory or third-party bank APIs that require official accreditation or merchant credentials are explicitly listed under **External Integration Boundaries**.

## 1. Visual Identity, Colour System & Appearance Modes
- [x] V8/V9 Architectural Fintech design language (left sidebar default + 1-click top menu toggle, spring transitions, interactive cursor spotlight)
- [x] Full 10-department semantic colour system (Accounting/Electric Blue, Revenue/Emerald, AI/Violet, Banking/Cyan, Expenses/Amber, CRM/Magenta, Payroll/Indigo, Inventory/Orange, Bookings/Turquoise, Overdue Risk/Crimson) applied across navigation icons, active indicators, KPI cards, and visualisations
- [x] Four complete appearance modes: **Premium Light**, **Graphite Dark**, **Futuristic Midnight**, and **Adaptive System** (`prefers-color-scheme`) + 6 custom accent colour swatches
- [x] Reduced-motion accessibility (`prefers-reduced-motion: reduce`)

## 2. Business Command Centre & Financial Visualisations
- [x] Personalised welcome header with business logo, name, greeting, timestamped `as_of` indicator, global search (`⌘K`), notifications, and entity/branch awareness
- [x] Command Centre upgrades: Quick-Create (`+`) action menu, Financial Year selector, Cash/Accrual basis toggle, Department Dashboard Focus switcher (`All`, `Finance`, `Sales & CRM`, `Operations`), and AI Copilot quick-launch button
- [x] Deterministic **Financial Health Score (0–100)** with 4 breakdown bars, **Cash-Flow Scenario Planner** (`Conservative` / `Base Case` / `Growth` 30d & 90d projections), and **Prioritised Action & Approval Queue**
- [x] Real-data clickable KPI overview cards (Total Revenue, Net Profit, Bank Balance & 30d Estimate, Receivables/Overdue, Est. Tax & Unpaid Bills, Active Clients & Bookings) — zero fabricated sparklines
- [x] Real interactive visualisations: 6-Month Historical Revenue vs Expenses SVG bar chart with hover tooltips, 1-click CSV export (`GET /api/analytics/export.csv`), and Expense Category Breakdown donut chart (`GET /api/analytics/overview`)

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
- [x] `scripts/check_unbranded.py` — PASSED (0 niche/forbidden identifiers)
- [x] `scripts/check_i18n.py` — PASSED (1,955 keys matched across all 6 locales: `en`, `es`, `fr`, `de`, `pt`, `zh-Hans`)
- [x] Cloud rerun of the SQLite suite on V11.1 (`12286f6`): 128 passed, 1 skipped (no PostgreSQL test URL); one upstream Starlette TestClient deprecation warning.
- [x] Live headless browser verification at `1280×800` across Premium Light, Futuristic Midnight, Department-Coloured Left Sidebar, Business Command Centre charts, AI Copilot (`Monthly profit` + `Draft invoice` approval gate), and Accounting → Assets, POs & Automations — PASSED (0 console errors, 0 failed network requests)
- [x] Local V11.1 demo restarted with a fresh fictional database; Antigravity loaded the public booking screen and displayed available times.
- [x] Copilot Copy success feedback and unavailable clipboard handling: `node --test tests/copilot_copy.test.cjs` (2 passed).
- [x] PostgreSQL 16 is active in CI. Main at `7c66534` has one accounting-search failure. [PR #42 passed both hosted jobs](https://github.com/U1-OS/ServiceDesk-Kit/actions/runs/47102931527).
- [x] Synthetic quote, invoice, payment, reconciliation and undo drill on the proposed changes. One 20,000-cent payment settled the 20,000-cent invoice. See [the release handoff](HANDOFF.md).
- [ ] Andrew to merge the reviewed changes, then run the staging deployment and offsite recovery drills using the intended host and provider.
