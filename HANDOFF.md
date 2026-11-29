# ServiceDesk Kit handoff

Living status for the next agent (Codex, Antigravity, or anyone else). Read [AGENTS.md](AGENTS.md) first. **Update this file at the end of every session**, including a new row in the [session log](#session-log).

As of **Sunday 29 November 2026, evening, Australia/Melbourne (AEDT, UTC+11)**.

`main` is at `9f7fedd` (`Merge pull request #15 from U1-OS/perfection-pass`). The repo is private: [U1-OS/ServiceDesk-Kit](https://github.com/U1-OS/ServiceDesk-Kit).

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

Pull requests **#11 through #15 are merged into `main`**. Andrew merges; do not merge anything yourself. No listing, public Pages site or paid deploy is live.

### What is on `main`

- **UI (PRs #10, #11, #12):** Dark-first glass theme with full light mode, landing hero, frosted sign-in, 3-step booking, bento owner home, grouped sidebar, bell and account menu, polished tables, invoices, settings, emails and error pages.
- **Money (PRs #8, #12, #14):** Australian tax invoices (ABN, GST, gapless numbers), payments, refunds and returns with numbered credit notes, client refund requests, receipts with a QR pay code, A4 and Letter print. Optional deposits and payment links. Own-Stripe checkout (buyer’s Stripe account, no platform cut) with webhook marking invoices paid. Reports: revenue, no-shows, retention and who owes.
- **Booking and demand (PRs #14, #15):** Invoice a visit (one or a batch). Weekly or monthly memberships and session packs. Standing weekly bookings. Close a day and email every client. Quotes with optional extras, accepted by e-signature. Signed waivers with a printable certificate. Gift vouchers and promo codes. Guests can move or cancel from a signed email link, no login. Self-filling waitlist with a timed claim link. Closed days stay closed.
- **Sign-in (PR #13):** Google and Apple (OIDC; Apple `.p8`, private relay, name on first sign-in only) plus email and password. Details prefilled from the provider. Automatic linking by verified email. Two-factor required for everyone (authenticator or passkey; recovery codes; optional email codes for clients). Providers stay off until keys are set. See `docs/SETUP.md` section 8.
- **Hardening and go-live (PR #15):** First-run 7-step setup guide ending with the booking link and a QR code. Accessibility pass (axe issues on the audited screens brought to 0). Mobile performance improved. Strict security headers and CSP, rate limits, installable app with an offline shell, nightly backups and restore, `scripts/go-live.sh` for one-command HTTPS deploy. Full test suite on SQLite and PostgreSQL. Sample CI in `docs/ci/quality.yml`.
- **Also already on `main`:** SMTP email and Twilio or webhook texts, optional Xero draft invoice sync, CSV/SQLite export, read-only ICS calendar feeds, review requests, six languages, encrypted private notes and intake answers, audit trail, rosters and clock-in.

The first-run guide already lets a business set a logo and a colour. A fuller brand kit (logos on every document and email, profile photos, books) is in flight on `brand-kit`, not yet on `main`.

### Tests on `main`

PR #15 reported 97 passing on SQLite (1 skipped, PostgreSQL-only) and 98 passing on PostgreSQL, with `check_i18n` and `check_unbranded` clean. Re-run the suite after every change.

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
| `brand-kit` | One brand kit (logo, colours, legal footer, email signature, invoice layouts) applied automatically to invoices, receipts, credit notes, statements, quotes, waivers, vouchers, emails, the portal, favicon, the installable-app manifest and the share image. Profile photos for clients, staff and owners (crop, metadata stripped, initials fallback, Google picture import). Books: scheduled payment reminders (up to five stages), customer statements, expenses with receipt photos, GST/BAS helper (G1, 1A, 1B) and profit and loss, bank CSV import and reconciliation. | Pushed as `017345b`. **No PR open yet.** Based on `20c9a12`, which is **before PR #15**, so rebase onto `main` before opening the PR. Do not force push. |
| `hosted-saas` | Hosted monthly subscription: marketing, pricing, security and legal pages with click-to-accept at sign-up; seller console; tenancy; Stripe billing (placeholder prices); platform database. Draft legal text includes terms, privacy, refunds, a data processing addendum, cookies, acceptable use and subprocessors. | Substantial local work under `app/saas/`, `static/saas/` and `tests/test_saas.py`. **Not on GitHub yet.** Also started from `20c9a12`; rebase onto `main`. A lawyer should review the drafts, and Andrew must OK them, before any go-live. |
| `security-hardening` | Deeper security on top of PR #15: review pages and actions for break-ins and leaks; a list of signed-in devices with sign-out-everywhere; new-sign-in alerts; leaked-password checks; two-factor again before risky actions; tighter secret and backup handling; a stronger audit log; scans on every change. | Branched from current `main` (`9f7fedd`). Early local work includes `app/sec/` (password hashing upgrade and a breached-password check using the Have I Been Pwned range API, with a local common-password fallback). **Not on GitHub yet.** |
| `github-showcase` | Put the launch pack, docs and screenshots into the repo (not the zip). Rebuild the README with screenshots and a comparison against Xero and Square. Add a dark product site with pricing and a Buy button, ready for GitHub Pages and also for Vercel (Pages on a private repo needs a paid GitHub plan). Nothing goes public until Andrew turns Pages on or OKs a Vercel deploy. | Branch created from current `main`. **No commits on GitHub yet.** |

If you take one of these over, rebase onto `main`, push the branch (no force), open the PR, and update this section.

Older branches such as `futuristic-ui`, `polish-pass`, `social-sign-in`, `customer-demand` and `perfection-pass` are already merged. Leave them alone unless you need to read history. Do not revive them for new work.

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
| 1 | **Stripe deposits** | Closes the loop on deposits the way invoice checkout already does. | Pay links and optional deposits exist. Add Checkout / webhook so a deposit marks itself paid without manual recording. |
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

## Session log

Append a row at the end of every session. Times are Australia/Melbourne (AEDT, UTC+11).

| When (AEDT) | Who | Branch / PR | What happened |
| --- | --- | --- | --- |
| 29 Nov 2026, evening | Handoff for Codex and Antigravity (requested in t64u) | `agent-handoff` | Added `AGENTS.md`, `GEMINI.md`, `.agent/rules/project.md`, `HANDOFF.md` and `docs/PROMPTS.md`. Opened a pull request into `main`. Did not merge. |
