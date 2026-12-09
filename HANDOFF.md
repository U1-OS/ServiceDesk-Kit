# ServiceDesk Kit handoff

Living status for the next agent (Codex, Antigravity, or anyone else). Read [AGENTS.md](AGENTS.md) first. **Update this file at the end of every session**, including a new row in the [session log](#session-log).

## Rebuild verification, 4 December 2026 AEDT

**Review #42 first.** Main is `7c66534`. PRs #37, #38 and #39 have merged. The [main CI run](https://github.com/U1-OS/ServiceDesk-Kit/actions/runs/47094442844) passed SQLite. PostgreSQL passed 144 tests and failed on an untyped search parameter. The #38 staff schema fix passed its payroll and roster paths. The owner backup indicator regression covers an empty directory, a listed archive and archive removal. The #37 restore regression checks that rejecting a bad archive preserves the current database.

| PR | Tested change |
| --- | --- |
| [#42](https://github.com/U1-OS/ServiceDesk-Kit/pull/42) | Isolated financial search and fixed amount matching. The individual PR passed both hosted jobs. |
| [#40](https://github.com/U1-OS/ServiceDesk-Kit/pull/40) | Publish completed snapshots atomically and verify compressed SQLite archives. A PostgreSQL 16.2 dump restored two synthetic rows totalling 4,600 cents into a second database. |
| [#41](https://github.com/U1-OS/ServiceDesk-Kit/pull/41) | Preflight validates resolved settings for both services. Compose 2.39.4 accepted the synthetic configuration and the checker rejected a missing encryption key. |
| [#43](https://github.com/U1-OS/ServiceDesk-Kit/pull/43) | A signed 20,000-cent quote produced one invoice. One bank payment settled it. Reusing that receipt on a second statement line returned 409. Undo and rematch preserved a zero balance and one receipt. |
| [#44](https://github.com/U1-OS/ServiceDesk-Kit/pull/44) | Chromium checked the accessible dialog name, Escape, focus return, duplicate submission, error feedback and retry. Two Node clipboard tests also passed. |
| [#45](https://github.com/U1-OS/ServiceDesk-Kit/pull/45) | Verified an offsite copy with rclone's local backend, including identical retries and refusal to replace different contents. |

The feature PRs were based independently on the same main commit. The PostgreSQL failure on #40, #41 and #43–45 is the same search failure fixed in #42. After #42 lands, refresh the remaining branches against main and rerun both hosted jobs. The combined changes passed 140 SQLite tests with one PostgreSQL-only skip. The final combined PostgreSQL 16.2 suite passed all 150 tests, including offsite copy and the owner backup indicator. Branding and 1,955 translation keys across six languages passed.

**Release gates for Andrew.** Merge the reviewed PRs. Run the VPS deployment and HTTPS check on the intended host. Configure the backup destination, credentials and retention, retrieve an archive from that provider, and practise an offline restore using a separately held encryption key. The hosted staging financial drill, licence approval, external provisioning and any live transaction remain open.

## Historical V11.1 handoff (3 December 2026 AEDT)

- The verified baseline is `main` at `12286f6` ([PR #34](https://github.com/U1-OS/ServiceDesk-Kit/pull/34)); [PR #33](https://github.com/U1-OS/ServiceDesk-Kit/pull/33) shipped the V11 Command Centre, Copilot skills, automation history and booking-to-draft-invoice workflow. PR #34 added mobile and keyboard polish. Do not rebuild either milestone.
- Antigravity's checkout matched GitHub. A separate Documents checkout was on an older feature branch and was left untouched. If continuing locally, confirm the checkout's SHA before running or editing it.
- Branding and translation checks passed (1,955 keys in six locales); SQLite suite in the clean cloud workspace: 128 passed, 1 skipped (no PostgreSQL test URL). The loopback demo was restarted with a fresh fictional SQLite database and the public booking screen displayed available sessions. This is smoke-test evidence only.
- Next engineering step: run the full suite against a disposable PostgreSQL 16 database, then exercise quote → invoice → payment → reconciliation on staging and record ledger totals. No production deployment, commercial approval, or accreditation is implied.
- The historical summary and branch table below describe November work. Use current GitHub status instead of treating those entries as an open work queue.

## How to resume in 5 minutes

1. Clone `https://github.com/U1-OS/ServiceDesk-Kit.git` and check out `main`.
2. Read [AGENTS.md](AGENTS.md) (rules) and this file (state).
3. `git fetch --all --prune`. Check [open pull requests](https://github.com/U1-OS/ServiceDesk-Kit/pulls) and the [in-flight branches](#in-flight-branches) below. If one of those branches is mid-flight, finish or rebase it rather than starting a conflicting duplicate.
4. Install and verify:

   ```sh
   python -m pip install -r requirements-dev.txt
   python scripts/check_unbranded.py
   python scripts/check_i18n.py
   python -m pytest tests -q
   ```

5. Pick work: finish an in-flight branch (rebase onto latest `main`, then open or update its PR) **or** start the next [backlog](#ranked-next-steps) item on a new feature branch. Push to GitHub, open a PR into `main`, and append a session-log row. **Do not merge. Do not force push. Do not push to `main`.**

Starter prompts you can paste are in [docs/PROMPTS.md](docs/PROMPTS.md).

## Current state

Pull requests **#11 through #17, #19 and #20 are merged into `main`** (PR #18 was a duplicate of #17 and was closed). Andrew merges; do not merge anything yourself. No listing, public Pages site or paid deploy is live.

### What is on `main`

- **UI (PRs #10, #11, #12):** Dark-first glass theme with full light mode, landing hero, frosted sign-in, 3-step booking, bento owner home, grouped sidebar, bell and account menu, polished tables, invoices, settings, emails and error pages.
- **Money (PRs #8, #12, #14):** Australian tax invoices (ABN, GST, gapless numbers), payments, refunds and returns with numbered credit notes, client refund requests, receipts with a QR pay code, A4 and Letter print. Optional deposits and payment links. Own-Stripe checkout (buyer’s Stripe account, no platform cut) with webhook marking invoices paid. Reports: revenue, no-shows, retention and who owes.
- **Booking and demand (PRs #14, #15):** Invoice a visit (one or a batch). Weekly or monthly memberships and session packs. Standing weekly bookings. Close a day and email every client. Quotes with optional extras, accepted by e-signature. Signed waivers with a printable certificate. Gift vouchers and promo codes. Guests can move or cancel from a signed email link, no login. Self-filling waitlist with a timed claim link. Closed days stay closed.
- **Sign-in (PR #13):** Google and Apple (OIDC; Apple `.p8`, private relay, name on first sign-in only) plus email and password. Details prefilled from the provider. Automatic linking by verified email. Two-factor required for everyone (authenticator or passkey; recovery codes; optional email codes for clients). Providers stay off until keys are set. See `docs/SETUP.md` section 8.
- **Hardening and go-live (PR #15):** First-run 7-step setup guide ending with the booking link and a QR code. Accessibility pass (axe issues on the audited screens brought to 0). Mobile performance improved. Strict security headers and CSP, rate limits, installable app with an offline shell, nightly backups and restore, `scripts/go-live.sh` for one-command HTTPS deploy. Full test suite on SQLite and PostgreSQL. Sample CI in `docs/ci/quality.yml`.
- **Brand kit, profile photos and lightweight books (PR #17):** One brand kit (`app/brandkit/core.py`: light/dark SVG or PNG logos, optional app icon, brand colours with automatic readable contrast, legal footer, email signature, three invoice layouts, live preview) applied automatically across invoices, receipts, credit notes, statements, quotes, waivers, vouchers, emails, portal, favicon, PWA icon and share card. Profile photos for clients, staff and owners (in-browser crop/zoom, EXIF stripped, initials fallback, one-time Google photo copy). Lightweight books: scheduled payment reminders (up to five stages), customer statements, expenses with receipt photos and GST credits, GST/BAS helper (G1, 1A, 1B) with profit and loss, and bank CSV import with matching and undo.
- **Agent handoff (PR #16):** `AGENTS.md`, `GEMINI.md`, `.agent/rules/project.md`, `HANDOFF.md` and `docs/PROMPTS.md`.
- **GitHub showcase & launch pack (PR #19):** Rebuilt `README.md`, static product site in `site/`, manual Pages workflow template in `docs/ci/pages.yml`, `SECURITY.md`, `docs/README.md`, issue templates, `launch/` pack (no zip), and compressed WebP screenshots in `docs/assets/screenshots/`.
- **Stripe deposits (PR #20):** Own-Stripe Checkout + webhook for booking deposits (`POST /api/bookings/{id}/deposit/checkout`, `POST /api/public/bookings/deposit-checkout`, signed email links `GET /pay/deposit/{id}?k=...`), `deposit_paid_cents`/`deposit_due_cents` status, reschedule-following webhook, auto-crediting visit/fee invoices, deposit receipt emails, UI buttons/badges, and all 6 i18n catalogs.
- **Also already on `main`:** SMTP email and Twilio or webhook texts, optional Xero draft invoice sync, CSV/SQLite export, read-only ICS calendar feeds, review requests, six languages, encrypted private notes and intake answers, audit trail, rosters and clock-in.

### Tests on `main`

114 passing on SQLite (1 skipped, PostgreSQL-only), with `check_i18n` and `check_unbranded` clean. Re-run the suite after every change.

## Business context

Andrew is selling **both** a one-off template and, alongside it, a hosted monthly subscription (businesses sign up on his site and pay through Stripe, the way Xero does).

**Template (now):**

- Launch price **$129 USD** for the first 20 buyers, then **$179 USD** Solo, one-time.
- **Studio $299** and **Agency $449** come later.
- Intended listing: Lemon Squeezy, with Gumroad as backup. The listing copy, screenshots and a zip exist as a launch pack **outside** this repo. **Never commit the product zip.**
- Buyers get the source and, as currently drafted, 12 months of updates.

**Hosted subscription (being built on `hosted-saas`):** businesses sign up, start a trial, then pay monthly. Andrew gets a seller console (every business, revenue, trials, failed payments, suspend, health). Each business owner sees their own dashboard; clients see their portal. Prices in that work are placeholders until Andrew sets them.

**Andrew must explicitly OK** any listing, deploy, payment going live, or licence wording. `LICENSE` is a **DRAFT** single-business licence, not in force, and has not had a lawyer’s review. Hosted terms, privacy and refund pages in the SaaS work are also drafts.

## Owner preferences

- Owner: **Andrew**, also called **U1**.
- He often works from an iPhone. Keep status updates **short and plain**.
- He wants this to be the best of its kind, ahead of Xero, Square and similar tools. Research gaps, then build them well — including polish on invoices, emails and the portal.
- He merges pull requests himself. Do not merge, and do not publish.
- Do not put passwords or codes in chat.
- Keep the product generic. Do not add identifiers or stories from any earlier private client.

## In-flight branches

These were running when this handoff was written. Check GitHub first — a branch may have been pushed or a PR opened since.

| Branch | What it does | GitHub status as of this handoff |
| --- | --- | --- |
| `safety-forms-themes-catalog` | Workplace Incident Reports & First Aid / Injury Reports (`app/books/safety.py`) with detailed white-label printable A4 PDF forms (both filled reports & blank clipboard templates pulling logo, ABN, address, brand color), Saved Service & Product Catalog (`/api/catalog`) for 1-click invoice line insertion, 5 Executive Theme Color Presets (`Indigo`, `Obsidian`, `Emerald`, `Sapphire`, `Amber`) in the account menu, removed Xero UI card from Settings for a 100% standalone native platform, 1,759 keys across 6 i18n catalogs, and tests (`tests/test_safety_catalog.py`). | Branched from `main` (`323256e`), `check_unbranded` clean, `check_i18n` (1,759 keys) clean, `pytest` 119 passed (1 skipped). Open PR #24 into `main`; waiting on Andrew to merge. |
| `staff-profiles-and-roster-calendar` | Worker Profiles Directory with auto-assigned Employee IDs (`EMP-0001`, `EMP-0002`, ...), DOB, email, phone, job title, emergency contact & 1-click worker photo upload (`app/books/staffing.py`), Staff Time-Off / Sick Leave requests & manager approvals (`/api/leave`), and a visual Weekly Staff Roster Calendar matrix showing every worker's photo, `EMP-XXXX` code, shift times, draft/published pills, sick/time-off overlays, and 1-click cell scheduling. 1,789 keys across 6 i18n catalogs + `tests/test_staff_roster.py`. | Branched off `safety-forms-themes-catalog`, `check_unbranded` clean, `check_i18n` (1,789 keys) clean, `pytest` passing. Open PR #25; waiting on Andrew to merge. |
| `clients-schedule-bookings-templates` | Streamlined executive sidebar (clean 4-group nav), clickable Client Profiles (`GET/PUT /api/participants/{id}` with bookings/invoices/notes & inline edit), interactive 7-day Schedule Board (`+ Add session` per day), Bookings Customer Profile dropdown + status filter chips, automatic Time Clock & Payroll (`POST /api/clock` with GPS/location stamp + hours + gross pay, `/api/timesheets`, `/api/timesheets/csv`, printable white-label Employee Payslip PDF `/api/payroll/payslip/{id}/print`), Business Emails inbox/outbox + compose (`/api/business-emails`), 1-click Auto-Adapt Country/Currency/Tax in Settings, bold executive corporate Invoice/Receipt/Return styling (`app/documents.py`), white-label Terms/Privacy/Security pages (`/legal/{doc}` + footer links), 1-click topbar logo/name brand-edit shortcut, 1,818 keys across 6 i18n catalogs, and `tests/test_clients_payroll_emails.py`. | Branched off `staff-profiles-and-roster-calendar`, `check_unbranded` clean, `check_i18n` (1,818 keys) clean, `pytest` passing. Open PR #26; waiting on Andrew to merge. |
| `hosted-saas` | Hosted monthly subscription: marketing, pricing, security and legal pages with click-to-accept at sign-up; seller console; tenancy; Stripe billing (placeholder prices); platform database. Draft legal text includes terms, privacy, refunds, a data processing addendum, cookies, acceptable use and subprocessors. | Substantial local work under `app/saas/`, `static/saas/` and `tests/test_saas.py`. **Not on GitHub yet.** Also started from `20c9a12`; rebase onto `main`. A lawyer should review the drafts, and Andrew must OK them, before any go-live. |
| `security-hardening` | Deeper security on top of PR #15: review pages and actions for break-ins and leaks; a list of signed-in devices with sign-out-everywhere; new-sign-in alerts; leaked-password checks; two-factor again before risky actions; tighter secret and backup handling; a stronger audit log; scans on every change. | Branched from `9f7fedd`. Early local work includes `app/sec/` (password hashing upgrade and a breached-password check using the Have I Been Pwned range API, with a local common-password fallback). **Not on GitHub yet.** Rebase onto latest `main`. |

If you take one of these over, rebase onto `main`, push the branch (no force), open the PR, and update this section.

Older branches such as `futuristic-ui`, `polish-pass`, `social-sign-in`, `customer-demand`, `perfection-pass`, `agent-handoff` (PR #16), `brand-kit-v2` (PR #17; `brand-kit` PR #18 closed as duplicate), `github-showcase` (PR #19) and `stripe-deposits` (PR #20) are already merged. Leave them alone unless you need to read history. Do not revive them for new work.

## Waiting on Andrew

- **Licence:** approve or rewrite the DRAFT text in `LICENSE`. Do not treat it as final.
- **One real VPS test** of `scripts/go-live.sh` before the template is listed, to prove the go-live script on a cheap server.
- **Google and Apple sign-in keys** for any live or demo host (Google OAuth client; Apple paid developer account and a `.p8` key). Setup is in `docs/SETUP.md` section 8. Never put keys in chat or in the repo.
- **Stripe:** buyer-owned Stripe for template payments, and platform Stripe for the hosted subscription, when he is ready.
- **GitHub Pages or Vercel** for the marketing site, when `github-showcase` is ready. The repo is private and Pages is currently off.
- **Any listing, public demo, paid deploy, or taking payment.**
- **Lawyer review** of the licence and of the hosted terms, privacy and refund drafts before sale or go-live.

Useful later, also needing his OK: a live demo site so buyers can click around; a short demo video for the listing; two or three beta businesses for reviews.

## Ranked next steps

Skip anything already shipped on `main` or already being built on an in-flight branch (do not duplicate the brand kit, hosted SaaS, security hardening, or the GitHub showcase). Prefer finishing an in-flight branch first.

| # | Item | Why | Notes |
| --- | --- | --- | --- |
| 1 | ~~**Stripe deposits**~~ *(merged in PR #20)* | Closed the loop on deposits via own-Stripe Checkout + webhook. | Shipped on `main` (PR #20). Next up is #2 below. |
| 2 | **Embeddable booking widget** | Businesses want the booker on their own website. | CSP already has an embed opt-in. Keep it small, branded from the kit, and safe to host off-site. |
| 3 | **Offsite backups to S3, B2 or R2** | Local nightly backups are not enough if the server is lost. | `python -m app.backup` already does local snapshots. Add an opt-in offsite push; keep secrets out of git. |
| 4 | **Native-speaker translation review** | Non-English catalogs are machine translated. | Review `es`, `fr`, `de`, `pt` and `zh-Hans` before a sale. Flip `"review"` when a catalog has been checked. |
| 5 | **PDF reports for accountants** | Reports and CSV exist; accountants often want a printable pack. | Revenue, tax, who owes, and a period pack they can file. |
| 6 | **Icon compression** | Smaller installable-app icons, faster first load. | Follow the existing image pipeline; do not commit huge binaries. |
| 7 | **Sentry and uptime alerts** | Owners and Andrew need to know when a host is down or erroring. | Opt-in, no secrets in the repo, careful with personal data in error reports. |
| 8 | **Shared rate limits** | Per-IP limits exist in-process; more than one app worker (and the hosted product) need a shared store. | Keep the public POST limits, and make them correct across processes. |
| 9 | **Two-way calendar sync** | Stops double-booking with personal life. A common setup ask. | Read-only ICS feeds already exist. Google / Outlook: busy times block booking; bookings appear in the owner’s calendar. |
| 10 | **No-show fees** | Deposits already count toward no-show and late-cancel fee invoices. | Tighten issuing and collecting the fee itself, inside the cancel policy, without surprising clients. |

Lower priority (researched, deferred): products and inventory on invoices, live bank feeds, payroll, multi-currency, late fees, a mileage log, receipt OCR, purchase orders. Live bank feeds and payroll have extra legal and accreditation cost; do not start them unless Andrew asks.

## Accounting workspace rebuild, 6 December 2026

The rebuild targets main after PR #48. It adds a responsive navigation rail, timestamped ledger refresh, bank matching with import provenance, interactive monthly totals, invoice and bill workflows, quote and asset entry, owner configuration, and a Chromium CI journey. The classic portal handles account setup and MFA. Review period-close boundaries and check PostgreSQL, fresh-install dependencies and a production-like restore before release.

## Session log

Append a row at the end of every session. Times are Australia/Melbourne (AEDT, UTC+11).

| When (AEDT) | Who | Branch / PR | What happened |
| --- | --- | --- | --- |
| 6 Dec 2026 | Codex | `rebuild/portal-audit` / PR #50 | Rebuilt the accounting workspace and reviewed access, reporting and financial workflow contracts (merged into `main` at `ca84fdc`). |
| 29 Nov 2026, evening | Handoff for Codex and Antigravity (requested in t64u) | `agent-handoff` / PR #16 | Added `AGENTS.md`, `GEMINI.md`, `.agent/rules/project.md`, `HANDOFF.md` and `docs/PROMPTS.md`. Merged into `main`. |
| 29 Nov 2026, 23:23 | Antigravity (continuing Grok Bot's `github-showcase`, t63u/t66u) | `github-showcase` / PR #19 | Imported `github-showcase` from local transfer bundle, rebased onto latest `main` (`af8e27a`), updated README/site/launch/screenshot docs for merged PR #17 (`brand-kit-v2`), fixed 6 broken relative footer links in screenshot READMEs, moved `pages.yml` to `docs/ci/pages.yml` (matching `docs/ci/quality.yml` since the CLI token omits `workflow` scope), verified `check_unbranded`, `check_i18n` (1,608 keys) and `pytest` (112 passed, 1 skipped), pushed branch and opened PR #19 into `main` (merged by Andrew). |
| 29 Nov 2026, 23:39 | Antigravity | `stripe-deposits` / PR #20 | Built Backlog #1 (Stripe deposits): schema upgrade for `stripe_checkouts`, `deposit_paid_cents`/`deposit_due_cents`, signed `/pay/deposit/{id}?k=...` links, Checkout + webhook, UI buttons/badges, 6 i18n catalogs, docs and tests (`pytest` 114 passed, 1 skipped). Merged by Andrew. |
| 29 Nov 2026, 23:59 | Antigravity | `ui-v4-rebuild` / PR #21 | Friendly, animated & interactive UI v4 rebuild: warm Light-first default (refined Dark mode 1 click away), unified 1-click demo bar, hero trust pills + live "Next open time" quick-book pill, friendlier sign-in card, fixed language selector double-arrow, time-of-day dashboard greeting, clickable KPI tiles with animated count-up, interactive hover crosshair + tooltip on Revenue Area Chart, session capacity bars in Up Next, staggered card animations & cursor spotlight sheen, 8 new keys across all 6 i18n catalogs. Merged by Andrew. |
| 30 Nov 2026, 00:20 | Antigravity | `document-template-studio` / PR #22 | Built Document Template Studio: 6 pre-made document layouts (`modern`, `classic`, `bold`, `minimal`, `editorial`, `compact` 80mm POS), live `?layout=` picker + Light/Dark viewer backdrop toggle on printable documents, dedicated Return & Restock Slip (`GET /returns/{id}/print`) with sign-off lines, 25+ currency symbols, 6-layout visual thumbnail gallery in Brand Kit, 10 new keys across all 6 i18n catalogs, and tests. Merged latest `main` (`691c79c`) cleanly; ready for Andrew to merge. |
| 30 Nov 2026, 00:38 | Antigravity | `ui-v4-rebuild` / PR #21 | Complete V5 Executive Business Rebuild: full-height docked collapsible sidebar rail (no native scrollbar), 56px topbar with Web Audio UI sound engine (`static/sound.js`) & mute toggle, crisp Stripe/Mercury/Linear light & dark design system, fixed 2-column side-by-side Dashboard (`Revenue` + `Up Next`), rebuilt Roster & Live Time Clock suite (enriched `/api/roster`, grouped shift board, `+ Add shift` modal, `Publish all`), rebuilt Invoices suite (status filter chips with counts, search, compact actions, scrollable table wrap), 18 new keys across all 6 i18n catalogs (1,648 keys). Merged by Andrew. |
| 30 Nov 2026, 00:55 | Antigravity | `owner-money-and-security` / PR #23 | Built Owner Money (Treasury: owner deposits, withdrawals/drawings, tax reserve, transfers, live Safe-to-Take-Home calculation, printable receipts, CSV export, white-label Accountant Financial Pack) and Security Center (0–100 health score, plain-English checklist, active signed-in devices with UA/IP tracking, 1-click sign-out-others, security & money activity feed). Added 64 keys across all 6 i18n catalogs (1,712 keys) and `tests/test_treasury_security.py`. Merged by Andrew. |
| 30 Nov 2026, 01:09 | Antigravity | `safety-forms-themes-catalog` / PR #24 | Built Workplace Incident Reports & First Aid / Injury Reports with detailed white-label printable A4 templates (filled + blank clipboard forms pulling customer logo, ABN & business details), Saved Service & Product Catalog for 1-click invoice line insertion, 5 Executive Theme Color Presets (`Indigo`, `Obsidian`, `Emerald`, `Sapphire`, `Amber`), removed Xero UI card from Settings (100% native standalone books), updated all 6 i18n catalogs (1,759 keys), and added `tests/test_safety_catalog.py`. Verified `check_unbranded`, `check_i18n`, and `pytest` (119 passed, 1 skipped). Pushed and opened PR #24; did not merge. |
| 30 Nov 2026, 01:17 | Antigravity | `staff-profiles-and-roster-calendar` / PR #25 | Built Worker Profiles Directory (`Workers & IDs`) with auto-assigned unique Employee IDs (`EMP-0001`, `EMP-0002`, ...), DOB, email, phone, job title, emergency contact & 1-click worker photo upload (`app/books/staffing.py`), Staff Time-Off / Sick Leave requests & manager approvals (`/api/leave`), and rebuilt the Roster into a visual Weekly Staff Calendar Matrix (worker photos, `EMP-XXXX` badges, shift cards, sick/time-off overlays, 1-click cell shift creation). Updated 6 i18n catalogs (1,789 keys), added `tests/test_staff_roster.py`, verified `check_unbranded`, `check_i18n`, `pytest`, and live browser check. Pushed and opened PR #25; did not merge. |
| 30 Nov 2026, 01:30 | Antigravity | `clients-schedule-bookings-templates` / PR #26 | Streamlined executive sidebar, built clickable Client Profiles (`GET/PUT /api/participants/{id}`), interactive 7-day Schedule Board, Bookings Customer Profile dropdown + filters, automatic Location-Stamped Time Clock & Payroll with printable white-label Employee Payslips & CSV export, Business Emails inbox/outbox + compose, 1-click Auto-Adapt Country/Currency/Tax, bold executive corporate Invoice/Receipt/Return template styling (`app/documents.py`), white-label draft Terms/Privacy/Security pages (`/legal/{doc}`), 1-click header brand-edit shortcut, 1,818 keys across 6 i18n catalogs, and `tests/test_clients_payroll_emails.py`. Verified `check_unbranded`, `check_i18n`, and `pytest`. Pushed and opened PR #26; did not merge. |
| 30 Nov 2026, 11:57 | Antigravity | `clients-schedule-bookings-templates` / PR #26 | Completed V7 Luxury Fintech UI rebuild (luminous gradient top hairline, floating 5-hub obsidian sidebar rail, horizontal hub sub-tabs, zero-overflow tables, metallic virtual Business Bank Card, Security radial ring) + Full One-of-One Accounting & Payroll Suite: Resume/CV uploads, strict coworker privacy & Owner-only pay-rate/earnings privacy, editable Staff IDs with Hire Start Date & live tenure, Start/Finish shift (location removed), Weekly/Fortnightly/Monthly auto-payslips with leave tracking, Linked Business Bank Account & direct Staff/Bill/Refund payouts, PayID/Stripe/Apple Pay/Google Pay payment methods + SQLite migration, 1-click Create & Issue + Quick Charge POS, Chart of Accounts, Bills to Pay (AP) with 1-click Pay from Bank, Recurring Invoices, Balance Sheet + AR/AP Ageing + Financial Statements PDF + Trial Balance CSV + 30-day Cashflow Forecast + Batch Overdue Reminders + Universal Search + Double-Entry Journals + Inventory/Stock + Projects Profitability + Auto Tax Vault + Postgres `ON CONFLICT DO NOTHING` fix. Verified `check_unbranded`, `check_i18n` (1,930 keys across 6 languages), live browser check, and full `pytest tests -q` (123 passed, 1 skipped). Pushed to PR #26; did not merge. |
| 30 Nov 2026, 13:30 | Antigravity | `clients-schedule-bookings-templates` / PR #28 | Rebuilt V8 Architectural Fintech UI (`static/v8-rebuild.css`: Warm Alabaster light & Matte Carbon dark modes, 1-click Left Sidebar default ↔ Top Menu Bar switcher, balanced 11-item left sidebar, 60fps spring animations & interactive cursor spotlight, decluttered 5-tab Accounting workspace), added Smart Receipt/Bill Auto-Scan, Bank Auto-Reconciliation Rules + Stripe/Square Payout Fee Splitter, Quotes-to-Invoice conversion, Multi-Location/Multi-Entity Switcher, AU ABA 120-char Batch Payment File Export, and refreshed GitHub & product site WebP screenshots (0 scannable QR codes). Verified `check_unbranded`, `check_i18n` (1,948 keys across 6 languages), live browser check across all 5 views, and `pytest`. Opened PR #28 into `main`; did not merge. |
| 3 Dec 2026 | Dot, continuing Antigravity | `v11-1-release-handoff` | Confirmed the merged V11.1 baseline, restored the local demo, reran the SQLite suite in the cloud after the Mac disconnected, fixed misleading Copilot Copy feedback with two Node regressions, and documented open release checks. No payment or deployment changes. |
| 3 Dec 2026 | Codex | `codex/recovery-and-deploy-defaults` | Staged SQLite restore before replacement, restricted the local demo port, aligned host templates with key requirements, and labelled Copilot controls. |
| 4 Dec 2026 | Codex | Rebuild verification | Recorded merged baseline, hosted CI failure and fix, synthetic recovery and ledger drills, six feature PRs, and outstanding release gates. |
| 9 Dec 2026 | Antigravity | `v13-accounting-os-rebuild` | Complete V13 Accounting Operating System rebuild: rebuilt React 19 UI architecture with grouped responsive 6-section sidebar (expanded, desktop rail, mobile drawer), single design token system (`tokens.css` & `app.css` in navy/graphite/white/cyan/emerald, Light/Dark & Reduced Motion), Transaction Evidence Timeline drawer, Bank Reconciliation Exception Centre across 9 control classes, Evidence-Based AI Copilot with SQL citations, approval gate & transactional rollback, Bill Approval & Reversing Journals, Recurring Bills, Opening Balances, Historical Effective-Dated Payroll Rates, Passkey WebAuthn UI, Backup Integrity SHA-256 verification (`/api/backups/verify` & UI), DB-backed Idempotency keys (`Idempotency-Key`), Trusted Proxy XFF validation, CSV formula escaping, and server pagination. Verified TypeScript, Vite build, 8 React Vitest specs, 2 Node tests, 144 Python tests (2 skipped w/o local Postgres), `check_unbranded`, `check_i18n`, `verify-backup.sh`, `npm audit`, and live Desktop (`1280×800`) + Mobile (`390×844`) Chromium QA. Pushed branch and opened PR into `main`; did not merge. |
