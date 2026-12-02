# Product Roadmap — ServiceDesk Kit (V11 Intelligent Business OS)

This roadmap tracks completed milestones with commit references, verified test evidence, and remaining external/commercial items.

## Completed Milestones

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

### V11 — Intelligent Business OS, Performance & Connected Workflows (`v11-intelligent-business-os`)
- **Database Performance Indexes:** Added composite indexes across `expenses`, `supplier_bills`, `bank_lines`, `journal_entries`, `loyalty_ledger`, and `automation_runs` (PostgreSQL-compatible SQL; zero SQLite-only `INSERT OR`).
- **Command Centre Intelligence:** Timestamped `as_of` header, deterministic **Financial Health Score (0–100)** with 4 sub-score bars, **Cash-Flow Scenario Planner** (`Conservative` / `Base Case` / `Growth` 30d & 90d projections), **Prioritised Action & Approval Queue**, and **Department Dashboard Focus Switcher** (`All`, `Finance`, `Sales & CRM`, `Operations`).
- **AI Business Copilot V11:** Added 4 new deterministic local SQL skills — Duplicate Transaction Detector, Unusual Expense / Anomaly Detector (>1.8× average), Bank Reconciliation Match Suggestions, and Cost-Saving & Actionable Insights.
- **Automation Execution History:** `automation_runs` audit table recording timestamp, status, duration (ms), and summary for every rule run (`GET /api/accounting/automations/history`).
- **Connected Cross-Department Workflow:** `POST /api/bookings/{booking_id}/invoice` converts confirmed/attended bookings directly into draft invoices with duplicate prevention (`HTTP 409`).
- **Measured Performance:** All core API endpoints (`/api/dashboard`, `/api/analytics/overview`, `/api/accounting/overview`, `/api/accounting/advanced`) verified under the **300ms** benchmark target in automated pytest runs.

## Outstanding Launch & External Priorities
1. **Commercial Licence & Store Listing (Owner Action):** Approve final `LICENSE`, replace placeholder Buy URL in `site/index.html` with Gumroad/Lemon Squeezy link, and package buyer `.zip`.
2. **Production Deployment:** Publish `site/` (GitHub Pages / Cloudflare Pages / Vercel) and run `./scripts/go-live.sh` with live Stripe & SMTP credentials.
3. **Accredited External Integrations (Disabled / Explicitly Labelled Until Accredited):**
   - Live CDR Open Banking bank feeds (requires official CDR/Basiq/Plaid accreditation).
   - Direct ATO Single Touch Payroll (STP Phase 2) & BAS electronic lodgement (requires ATO DSP registration & SBR gateway).
