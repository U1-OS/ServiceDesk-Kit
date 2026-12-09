# Product Roadmap — ServiceDesk Kit (V13 Accounting Operating System)

This roadmap tracks completed milestones with verified test evidence and remaining external/commercial release gates.

## Completed Milestones

### V13 — Full Accounting Operating System Rebuild (`v13-accounting-os-rebuild`)
- **Responsive Grouped Architecture & Design System (`frontend/`):** Replaced monolithic pages and topnav with a responsive grouped 6-section sidebar shell (`Overview`, `Money`, `Operations`, `People`, `Reports`, `Administration`), collapsible desktop rail, mobile slide-out drawer, keyboard arrow navigation, breadcrumbs, role-aware visibility, `tokens.css` & `app.css` palette, Light/Dark & Reduced Motion toggles, `ErrorBoundary`, and retryable error states (never falls back to `$0.00`).
- **Explainable Reconciliation & Forensic Evidence (`app/books/reconciliation.py`):** Added end-to-end Transaction Evidence Timeline (`booking -> quote/PO -> invoice -> payments/refunds -> fees -> bank statement line -> audit trail`), 9-category Exception Centre with owner/evidence/resolution workflows, and atomic split fee settlements (`POST /api/bank/lines/{id}/settlement`).
- **Evidence-Based AI Copilot w/ Approval & Rollback (`app/books/copilot.py`):** Added `data_mode` (`demo_fictional` vs `live_database`), SQL citations, `records_used`, assumptions, data gaps, external-data refusal guardrails, and persistent `copilot_actions` supporting Approve, Reject, and automated Rollback.
- **Deep Accounting Controls & Historical Payroll (`app/books/accounting.py`, `staffing.py`, `invoicing.py`):** Added Invoice duplication, Bill two-step approval workflow, Recurring supplier bills, Reversing journals, Opening balances, Effective-dated historical employee pay rates, Server-side pagination/filtering, Backup Integrity SHA-256 verification (`/api/backups/verify`), DB-backed `Idempotency-Key` enforcement, Trusted Proxy XFF validation, and CSV formula injection escaping.

### V12 — Complete Xero-Inspired UI Rebuild (`v12-xero-complete-rebuild`)
- Replaced legacy CSS layers with a unified React 19 + TypeScript + Vite SPA, `⌘K` Command Search, and Ask AI ledger queries while preserving `/classic`.

### V11.1 — Mobile and Copilot Polish ([PR #34](https://github.com/U1-OS/ServiceDesk-Kit/pull/34), `12286f6`)
- Improved 390px mobile layout, keyboard focus indicators, table numerals, Copilot Copy feedback, and refreshed screenshots.

### V11 — Intelligent Business OS & Performance ([PR #33](https://github.com/U1-OS/ServiceDesk-Kit/pull/33), `756b6fb`)
- Composite PostgreSQL/SQLite indexes, Financial Health Score, Cash-Flow Scenario Planner, Automation Execution History, and Booking -> Draft Invoice conversion.

### V8–V10 — Fintech OS, Universal Config & Governance ([PR #28](https://github.com/U1-OS/ServiceDesk-Kit/pull/28), [PR #29](https://github.com/U1-OS/ServiceDesk-Kit/pull/29), [PR #31](https://github.com/U1-OS/ServiceDesk-Kit/pull/31))
- 14 jurisdiction presets, Fixed Assets Depreciation, Period Lock Dates, Year-End Close, Quotes e-signature, Purchase Orders, ABA Batch export, and Accountant Read-Only Pack.

## Release & Accreditation Gates Remaining
1. **GitHub Actions Full Matrix Verification:** Confirm PostgreSQL 16 (`150+` tests), `pip-audit`, Node tests, and React Vitest + Vite CI jobs pass on the open PR before owner merge.
2. **Staging Operational Drill:** Run quote -> invoice -> split settlement -> exception resolution -> period lock -> backup restore rehearsal against staging PostgreSQL.
3. **Production Hosting & Offsite Restore:** Configure HTTPS (`scripts/go-live.sh`), S3/B2/R2 backup sync (`rclone`), and verified live Stripe/SMTP keys before customer onboarding.
4. **Accredited External Integrations (Scoped Honestly Until Accredited):**
   - Live CDR Open Banking feeds (requires official CDR/Basiq/Plaid accreditation).
   - Direct ATO STP Phase 2 & BAS SBR electronic lodgement (requires ATO DSP registration).
