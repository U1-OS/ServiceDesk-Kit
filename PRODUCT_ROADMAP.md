# Product Roadmap — ServiceDesk Kit (V12 Xero-Grade Business OS)

This roadmap tracks completed milestones with commit references, verified test evidence, and remaining external/commercial items.

## Completed Milestones

### V12 — Complete Xero-Inspired UI Rebuild & End-to-End Polish (`v12-xero-complete-rebuild`)
- **Frontend UI Rebuild (`frontend/`):** Replaced multi-layer legacy styling with a unified React 19 + TypeScript + Vite SPA built around Xero-grade workflows (`Dashboard`, `Business`, `Accounting`, `Payroll`, `Contacts`, `Settings`), single design-token stylesheet (`frontend/src/styles/xero.css`), Light & Dark modes, `⌘K` Command Palette (`/api/accounting/search`), and quiet `Ask AI` drawer.
- **Session, Invoice & Financial Workflow Alignment:** Switched session gating to `GET /api/session` (`session.mfa?.verified || session.next === 'ready'`), preserved explicit draft invoice `due_date` across approval (`app/invoicing.py`), aligned `Ask AI` open/overdue receivables math to full open ledger balances (`app/books/copilot.py`), enabled dynamic brand meta/icons on `/` (`app/main.py` & `app/hardening.py`), and verified `/api/clock` (`action: in|out`), bank-line expense coding, digital quote signatures, and client CRM notes end-to-end.
- **Responsive Mobile Layout (`390×844`):** Upgraded mobile header to a clean two-row bar with full-width navigation strip, `.x-table-wrap` overflow containment, and full-viewport mobile slide-over drawers.

### V8 — Architectural Fintech UI & Universal Configuration (`PR #28`, `7f48682`)
- Left Sidebar (default, 11 balanced links across 4 sections) ↔ Top Menu Bar 1-click toggle.
- Smart Bill/Receipt Auto-Scan, Smart Bank Auto-Rules, Stripe/Square Fee Splitter, Quotes → Invoices, Multi-Entity Switcher, AU 120-char ABA Batch Payment File Export.
- Universal Configuration Center: 14 global country/tax/payroll presets, 5 industry presets, portable non-secret JSON export.

### V9 — Master Fintech OS (`PR #29`, `d5bbbcb`) & GitHub Pages Upgrade (`PR #30`, `e781be9`)
- 10-department semantic colour system + 4 complete appearance modes (Premium Light, Graphite Dark, Futuristic Midnight, Adaptive System) + 6 custom accent palettes.
- Grounded AI Business Copilot (`app/books/copilot.py`) with clickable ledger citations and human-in-the-loop approval gate for draft invoices.
- Real interactive 6-Month Revenue vs Expenses bar chart & Expense Breakdown donut chart.
- Fixed Assets & Straight-Line Depreciation (`DR 6600 / CR 1590`), Accounting Period Lock Dates, Purchase Orders → Supplier Bills, Smart Automation Centre.
- Upgraded `site/` GitHub Pages showcase & `README.md` with interactive 4-tab hero preview and fresh WebP screenshots.

### V10 — Accounting Governance, Portability & Engagement (`PR #31`, `0435b4b`)
- Cash vs. Accrual toggle on Command Centre & analytics + 1-click CSV chart export (`GET /api/analytics/export.csv`).
- Drag-and-drop Command Centre widgets with persistent layout order & Reset Layout.
- Financial Year-End Closing Wizard (posts balanced closing journal to Retained Earnings `3100` + locks period).
- External Accountant Read-Only Access (`accountant_access` + revocable token-verified Accountant Pack).
- Customer Loyalty & Points Program + HTML5 Digital Signature Pad on Quotes.

### V11 — Intelligent Business OS, Performance & Connected Workflows ([PR #33](https://github.com/U1-OS/ServiceDesk-Kit/pull/33), `756b6fb`)
- **Database Performance Indexes:** Added composite indexes across `expenses`, `supplier_bills`, `bank_lines`, `journal_entries`, `loyalty_ledger`, and `automation_runs` (PostgreSQL-compatible SQL; zero SQLite-only `INSERT OR`).
- **Command Centre Intelligence:** Timestamped `as_of` header, deterministic **Financial Health Score (0–100)** with 4 sub-score bars, **Cash-Flow Scenario Planner** (`Conservative` / `Base Case` / `Growth` 30d & 90d projections), **Prioritised Action & Approval Queue**, and **Department Dashboard Focus Switcher** (`All`, `Finance`, `Sales & CRM`, `Operations`).
- **AI Business Copilot V11:** Added 4 new deterministic local SQL skills — Duplicate Transaction Detector, Unusual Expense / Anomaly Detector (>1.8× average), Bank Reconciliation Match Suggestions, and Cost-Saving & Actionable Insights.
- **Automation Execution History:** `automation_runs` audit table recording timestamp, status, duration (ms), and summary for every rule run (`GET /api/accounting/automations/history`).
- **Connected Cross-Department Workflow:** `POST /api/bookings/{booking_id}/invoice` converts confirmed/attended bookings directly into draft invoices with duplicate prevention (`HTTP 409`).
- **Measured Performance:** All core API endpoints (`/api/dashboard`, `/api/analytics/overview`, `/api/accounting/overview`, `/api/accounting/advanced`) verified under the **300ms** benchmark target in automated pytest runs.

### V11.1 — Mobile and Copilot Polish ([PR #34](https://github.com/U1-OS/ServiceDesk-Kit/pull/34), `12286f6`)
- Improved 390px mobile layout, keyboard focus indicators, table numerals and Copilot copy and keyboard shortcuts. Refreshed the marketing screenshots.
- Verified baseline: SQLite suite in a clean cloud workspace 128 passed, 1 skipped (no PostgreSQL test URL); branding and six-language catalogue checks passed. The restarted demo served available public booking slots in Antigravity. This does not verify production, PostgreSQL or live payment providers.

## Release checks still open
1. **PostgreSQL parity:** Run the full suite against a disposable PostgreSQL 16 database using `KIT_TEST_POSTGRES_URL`. The GitHub Actions sample in `docs/ci/quality.yml` is not active.
2. **Staging workflow:** Verify quote → invoice → partial/full payment → reconciliation → ledger and ageing totals. Include reversals and period locks. Use test-provider credentials only.
3. **Deployment rehearsal:** Verify backup and restore on staging and write down rollback steps before requesting approval for a live deployment.

## Outstanding Launch & External Priorities
1. **Commercial Licence & Store Listing (Owner Action):** Approve final `LICENSE`, replace placeholder Buy URL in `site/index.html` with Gumroad/Lemon Squeezy link, and package buyer `.zip`.
2. **Production Deployment:** Publish `site/` (GitHub Pages / Cloudflare Pages / Vercel) and run `./scripts/go-live.sh` with live Stripe & SMTP credentials.
3. **Accredited External Integrations (Disabled / Explicitly Labelled Until Accredited):**
   - Live CDR Open Banking bank feeds (requires official CDR/Basiq/Plaid accreditation).
   - Direct ATO Single Touch Payroll (STP Phase 2) & BAS electronic lodgement (requires ATO DSP registration & SBR gateway).
