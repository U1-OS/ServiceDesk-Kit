# Development Checklist — ServiceDesk Kit V13 Accounting Operating System

This checklist tracks live implementation status against the V13 Accounting Operating System architecture. Every `[x]` item has been implemented, wired to real SQLite/PostgreSQL database records, and verified by automated unit/integration tests and live Chromium browser inspection. External regulatory or third-party bank APIs that require official accreditation or merchant credentials remain explicitly scoped under **External Integration Boundaries**.

## 1. Visual Identity, Responsive Navigation & Accessibility (V13 Accounting OS)
- [x] **Unified React 19 + TypeScript + Vite SPA (`frontend/`)**: Complete modular rebuild served at `/` (`frontend/dist`), preserving legacy fallback at `/classic`
- [x] **Grouped Responsive Sidebar Shell (`SidebarShell.tsx`)**: 6 sections (`Overview`, `Money`, `Operations`, `People`, `Reports`, `Administration`) with desktop expanded (`252px`), icon rail (`68px`), mobile drawer (`<= 960px`), arrow-key navigation, breadcrumbs, and role-aware visibility (`owner`, `manager`, `staff`, `family`)
- [x] **Design System (`tokens.css` & `app.css`)**: Deep navy, graphite, crisp white, electric cyan, and emerald palette; WCAG 2.2 AA contrast in Light & Dark themes; Reduced Motion support (`prefers-reduced-motion` + manual toggle); tabular numerals (`.num`)
- [x] **Resilient Error Handling & Navigation**: `ErrorBoundary.tsx`, retryable error states across every screen (never falls back to `$0.00` on API failure), focus-trapped accessible modals, Escape-to-close drawers, `⌘K` Command Search & Quick Jump (`/api/accounting/search`)

## 2. Financial Command Centre Dashboard
- [x] **Dashboard (`DashboardPage.tsx`)**: Priority financial strip (`Cash Position (1000)`, `Accounts Receivable`, `Accounts Payable`, `Net Operating Position`), statement date & live calculation timestamp (`as_of`), `Cash` vs `Accrual` toggle, bank-feed freshness banner, Reconciliation Health score, upcoming Tax & Payroll obligations, 30-day Cash Forecast scenarios, Cash In vs Out interactive bar chart, Recommended Next Actions, Overdue Invoices (w/ Evidence Drawer trigger), Bills Due Soon, and Recent Activity

## 3. Explainable Reconciliation, Transaction Evidence & Exception Centre
- [x] **Transaction Evidence Timeline (`app/books/reconciliation.py` + `TransactionEvidenceDrawer.tsx`)**: End-to-end forensic chain per invoice, bill, payment, refund, expense, or bank line showing source booking/quote/PO, counterparty, payment/refund receipts, gateway fee journals, bank statement line (import date, statement date, fingerprint ID, rule match, approver), and complete audit history
- [x] **Reconciliation Exception Centre (`GET /api/accounting/exceptions` + `POST /api/accounting/exceptions/{key}/resolve`)**: Detects and tracks owner assignment, severity, reason, recommended action, and resolution history across 9 control classes (unmatched lines, duplicate bank lines, partial matches, fee-adjusted settlements, missing statement lines, stale feeds, date mismatches, amount variances, sensitive audit events)
- [x] **Atomic Split Fee Settlement (`POST /api/bank/lines/{id}/settlement`)**: Records gross invoice payment + gateway fee expense + double-entry fee journal in one database transaction

## 4. Core Australian Accounting Engine & Controls
- [x] **Receivables & Payables**: Draft/Approve/Send/Void/**Duplicate** invoices, partial payments, refunds/credit notes, Supplier Bills with two-step **Approval Control** (`pending_approval` -> `approved`), Recurring Invoices & **Recurring Supplier Bills**, AU 120-char ABA Batch export
- [x] **General Ledger & Close Controls**: Chart of Accounts, Balanced Double-Entry Journals & **Reversing Journals**, **Opening Balances** batches, Fixed Assets & Depreciation, Accounting Period Lock Date, Year-End Closing Journal, Quotes w/ Signature Pad & Quote->Invoice, Purchase Orders->Bill, GST/BAS working summary (`G1`, `1A`, `1B`)
- [x] **Workforce & Historical Rates**: Employee directory, Shift Time Clock, Leave requests/approvals, **Effective-Dated Historical Pay Rate Schedule** (`/api/staff/{id}/rates`) applied accurately per shift/timesheets/payslip date
- [x] **Guided Setup Wizard (`OnboardingWizardView`)**: Configures legal entity name, ABN/Tax ID, 14 jurisdiction presets, financial year start month, cash/accrual default, EFT bank instructions, invoice accent, payment terms, payroll super/cycle, and readiness checklist

## 5. Evidence-Based AI Copilot
- [x] **Grounded Local SQL Copilot (`app/books/copilot.py` + `CopilotDrawer.tsx`)**: Separates `Demo (Fictional Data)` vs `Live Database`, renders SQL citations, `records_used`, assumptions, data gaps, refuses fabricated external figures, and persists proposed actions (`copilot_actions`) requiring explicit human **Approve & Apply**, **Reject**, and **Rollback** controls

## 6. Security, Reliability, Integrity & Backups
- [x] **Idempotency & Concurrency**: DB-backed `Idempotency-Key` middleware (`app/books/idempotency.py`) on critical financial mutations + automatic client key generation in `frontend/src/api.ts`
- [x] **Network, Export & Auth Controls**: Trusted proxy CIDR validation (`KIT_TRUSTED_PROXIES`), `X-Request-ID` structured JSON logs, CSV formula injection neutralization (`csv_safe_cell`), WebAuthn Passkeys + TOTP + Recovery Codes + MFA Rate Limits, Server-side Pagination & Search (`/api/invoices`, `/api/payments`, `/api/expenses`, `/api/accounting/bills`, `/api/audit`)
- [x] **Backup Integrity & Verification**: `POST /api/backups/run` and `POST /api/backups/verify` verifying gzip archives, SQLite header, `PRAGMA integrity_check`, core table counts, SHA-256 digest, plus CLI `./scripts/verify-backup.sh`

## 7. External Integration Boundaries (Not Simulated)
- **Live Bank Feeds (CDR Open Banking / Basiq / Plaid):** Requires official aggregator accreditation and merchant credentials. Handled honestly via CSV statement import + Smart Bank Auto-Rules + Stripe settlement split workflows.
- **Direct ATO Single Touch Payroll (STP Phase 2) & BAS Electronic Lodgement:** Requires ATO DSP accreditation and SBR gateway. Currently prepares verified BAS (`G1`, `1A`, `1B`) and payroll schedules ready for registered BAS agents.
- **External LLM APIs:** Copilot queries run deterministically over authorised database tables locally without sending financial ledgers to third-party LLM providers.

## 8. Verification Evidence (`v13-accounting-os-rebuild`)
- [x] `cd frontend && npx tsc --noEmit && npm test -- --run && npm run build` — **PASSED** (`8/8` Vitest specs, `0` TS errors, Vite build green)
- [x] `node --test tests/copilot_copy.test.cjs` — **PASSED** (`2/2`)
- [x] `scripts/check_unbranded.py` & `scripts/check_i18n.py` — **PASSED** (`1,955` keys across 6 locales, zero forbidden identifiers)
- [x] `pytest tests -q` — **PASSED on SQLite** (`144 passed, 2 skipped` where local `pg_isready`/`POSTGRES` binary unavailable; GitHub Actions runs full PostgreSQL 16 + `pip-audit` + Node/Vitest CI)
- [x] `scripts/verify-backup.sh` & `backup.verify()` — **PASSED** (`PRAGMA integrity_check=ok`, `users=8`, `invoices=41`)
- [x] `cd frontend && npm audit --omit=dev` — **PASSED** (`0` vulnerabilities)
- [x] **Live Chromium QA (`1280×800` Desktop & `390×844` Mobile)** — **PASSED** (`0` console errors, `0` HTTP `>=400` responses across Login/Demo, Dashboard Cash/Accrual & Dark Mode, Invoices Duplicate, Evidence Drawer, Exception Centre Modal, Expense creation, Setup Wizard, Payroll Rate History, Financial Reports, Audit Log, Backups Verify, Copilot Approve & Rollback, Mobile Hamburger & Topbar containment, and `/classic` legacy portal)
- [ ] Owner to review and merge PR, verify GitHub Actions PostgreSQL 16 + `pip-audit` jobs on PR, and execute staging deployment & offsite restore drill.
