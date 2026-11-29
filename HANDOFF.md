# ServiceDesk Kit handoff

Living status for the next agent (Codex, Antigravity, or anyone else). Read [AGENTS.md](AGENTS.md) first. **Update this file at the end of every session**, including a new row in the [session log](#session-log).

As of **Sunday 29 November 2026, 11:05 PM, Australia/Melbourne (AEDT, UTC+11)**. Written because Andrew is at 90% weekly usage and asked for a handoff now (t70u).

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

5. Prefer finishing an in-flight branch first (rebase onto `brand-kit-v2` / PR #17, or onto `main` after Andrew merges #17). Otherwise start the next [backlog](#ranked-next-steps) item on a new feature branch. Push to GitHub, open a PR into `main`, and append a session-log row. **Do not merge. Do not force push. Do not push to `main`.**

A ready-to-paste [starter prompt](#starter-prompt) is at the bottom. More prompts are in [docs/PROMPTS.md](docs/PROMPTS.md).

## Current state

Pull requests **#11 through #15 are merged into `main`**. Andrew merges; do not merge anything yourself. No listing, public Pages site or paid deploy is live.

### Open PRs (merge in this order)

1. **[#17](https://github.com/U1-OS/ServiceDesk-Kit/pull/17) `brand-kit-v2` — merge first.** Logo and colours on invoices, quotes, receipts, statements, emails, the booking page, the portal, sign-in and the phone app icon. Three invoice layouts and a live preview. Profile photos for clients, staff and owners (crop and zoom; Google photo copied in automatically). Automatic payment reminders, customer statements, expenses with receipt photos, GST/BAS and profit-and-loss reports, and bank statement import. 122 tests pass. Other in-flight branches should rebase onto this.
2. **[#16](https://github.com/U1-OS/ServiceDesk-Kit/pull/16) `agent-handoff` — docs only.** `AGENTS.md`, `GEMINI.md`, `.agent/rules/project.md`, `HANDOFF.md` and `docs/PROMPTS.md`. Safe to merge after #17, or any time; it does not conflict with product code.

### What is on `main`

- **UI (PRs #10, #11, #12):** Dark-first glass theme with full light mode, landing hero, frosted sign-in, 3-step booking, bento owner home, grouped sidebar, bell and account menu, polished tables, invoices, settings, emails and error pages.
- **Money (PRs #8, #12, #14):** Australian tax invoices (ABN, GST, gapless numbers), payments, refunds and returns with numbered credit notes, client refund requests, receipts with a QR pay code, A4 and Letter print. Optional deposits and payment links. Own-Stripe checkout (buyer’s Stripe account, no platform cut) with webhook marking invoices paid. Reports: revenue, no-shows, retention and who owes.
- **Booking and demand (PRs #14, #15):** Invoice a visit (one or a batch). Weekly or monthly memberships and session packs. Standing weekly bookings. Close a day and email every client. Quotes with optional extras, accepted by e-signature. Signed waivers with a printable certificate. Gift vouchers and promo codes. Guests can move or cancel from a signed email link, no login. Self-filling waitlist with a timed claim link. Closed days stay closed.
- **Sign-in (PR #13):** Google and Apple (OIDC; Apple `.p8`, private relay, name on first sign-in only) plus email and password. Details prefilled from the provider. Automatic linking by verified email. Two-factor required for everyone (authenticator or passkey; recovery codes; optional email codes for clients). Providers stay off until keys are set. See `docs/SETUP.md` section 8.
- **Hardening and go-live (PR #15):** First-run 7-step setup guide ending with the booking link and a QR code. Accessibility pass (axe issues on the audited screens brought to 0). Mobile performance improved. Strict security headers and CSP, rate limits, installable app with an offline shell, nightly backups and restore, `scripts/go-live.sh` for one-command HTTPS deploy. Full test suite on SQLite and PostgreSQL. Sample CI in `docs/ci/quality.yml`.
- **Also already on `main`:** SMTP email and Twilio or webhook texts, optional Xero draft invoice sync, CSV/SQLite export, read-only ICS calendar feeds, review requests, six languages, encrypted private notes and intake answers, audit trail, rosters and clock-in.

The first-run guide already lets a business set a logo and a colour. The fuller brand kit is in **PR #17**, not yet on `main`.

### Tests on `main`

PR #15 reported 97 passing on SQLite (1 skipped, PostgreSQL-only) and 98 passing on PostgreSQL, with `check_i18n` and `check_unbranded` clean. PR #17 reported 122 tests passing. Re-run the suite after every change.

## Business context

Andrew is selling **both** a one-off template and, alongside it, a hosted monthly subscription (businesses sign up on his site and pay through Stripe, the way Xero does).

**Template (now):**

- Launch price **$129 USD** for the first 20 buyers, then **$179 USD** Solo, one-time.
- **Studio $299** and **Agency $449** come later.
- Intended listing: Lemon Squeezy, with Gumroad as backup. The listing copy, screenshots and a zip exist as a launch pack **outside** this repo. **Never commit the product zip.**
- Buyers get the source and, as currently drafted, 12 months of updates.

**Hosted subscription (being built on `hosted-saas`):** businesses sign up, start a trial, then pay monthly. Andrew gets a seller console (every business, revenue, trials, failed payments, suspend, health). Each business owner sees their own dashboard; clients see their portal. Prices in that work are placeholders until Andrew sets them. Off by default (`KIT_MODE=hosted`).

**Andrew must explicitly OK** any listing, deploy, payment going live, or licence wording. `LICENSE` is a **DRAFT** single-business licence, not in force, and has not had a lawyer’s review. Hosted terms, privacy and refund pages in the SaaS work are also drafts.

## Owner preferences

- Owner: **Andrew**, also called **U1**.
- He often works from an iPhone. Keep status updates **short and plain**.
- He wants this to be the best of its kind, ahead of Xero, Square and similar tools. Research gaps, then build them well — including polish on invoices, emails and the portal.
- He merges pull requests himself. Do not merge, and do not publish.
- Do not put passwords or codes in chat.
- Keep the product generic. Do not add identifiers or stories from any earlier private client.

## In-flight branches

These were running when this handoff was written. Check GitHub first (`git branch -r` and open PRs) — a branch may have been pushed or a PR opened since. If a branch is not on GitHub yet, restart it from `brand-kit-v2` using the description below. Rebase onto `brand-kit-v2` (PR #17), not only onto `main`.

| Branch | What it does | Notes |
| --- | --- | --- |
| `hosted-saas` | Hosted monthly subscription: marketing, pricing, security and legal pages with click-to-accept at sign-up; seller / super-admin console (MRR, tenants, suspend, audit); tenancy; Stripe Billing (placeholder prices); platform database; draft terms, privacy, refunds, DPA, cookies, acceptable use and subprocessors. Off by default (`KIT_MODE=hosted`). | Rebase onto `brand-kit-v2`. A lawyer should review the drafts, and Andrew must OK them, before any go-live. |
| `security-hardening` | Deeper security on top of PR #15: threat model; review for IDOR, XSS and CSRF; signed-in device list with sign-out-everywhere; new-sign-in alerts; leaked-password checks; step-up 2FA before risky actions; database-backed rate limits; encrypted secrets; hash-chained audit log; CI scans (bandit, semgrep, gitleaks, CodeQL, Dependabot). | Rebase onto `brand-kit-v2`. |
| `github-showcase` | Launch pack into `launch/` (not the zip), screenshots into `docs/assets/screenshots/`, a professional README with emojis and galleries, and a `site/` product website ready for GitHub Pages or Vercel. Matching banners, screenshot previews and tidy tables. Nothing goes public until Andrew turns Pages on or OKs a Vercel deploy. Pages on a private repo needs a paid GitHub plan. | Rebase onto `brand-kit-v2` so the new brand-kit shots can be used. |
| `themes` | 5 switchable themes customers can change: Aurora (dark futuristic), Clean (minimal light), Soft (warm pastel), Bold (high contrast) and Classic (professional navy). The owner sets the default; each client or staff member can pick their own, light or dark, from the avatar menu. Booking pages get layout options. Every theme follows the business brand colour and is checked for readability. | Based on `brand-kit-v2`. |
| `chat-staff-motion` | Client-to-staff and business chat (live replies, attachments, read receipts, email alert when offline; clients only see their own chats). Staff section: photos, details, skills, hours and time off, emergency contacts, pay rate (owner-only), certificates with expiry reminders. Notification sounds for messages, bookings and payments, with quiet hours. Animations and transitions throughout, with a way to switch them off. | Based on `brand-kit-v2`. |
| Video presentation | Narrated walkthrough (about 3 to 5 minutes) plus a 60-second vertical cut, with captions. Not in git. | Output, if present, is under `/workspace/solo-portal-launch/video/` on the shared agent box. |

Older branches such as `futuristic-ui`, `polish-pass`, `social-sign-in`, `customer-demand`, `perfection-pass` and `brand-kit` (superseded by `brand-kit-v2` / PR #17) are already merged or replaced. Leave them alone unless you need to read history. Do not revive them for new work.

## Waiting on Andrew

- **Merge PR #17**, then **PR #16**.
- **Licence:** approve or rewrite the DRAFT text in `LICENSE`. After he OKs it, remove the "DRAFT" top line. Do not treat it as final until then.
- **One real VPS test** of `scripts/go-live.sh` before the template is listed, to prove the go-live script on a cheap server.
- **Google and Apple sign-in keys** for any live or demo host (Google OAuth client; Apple paid developer account and a `.p8` key). Setup is in `docs/SETUP.md` section 8. Never put keys in chat or in the repo.
- **Stripe:** buyer-owned Stripe for template payments, and platform Stripe for the hosted subscription, when he is ready. Set real subscription prices.
- **GitHub Pages or Vercel** for the marketing site, when `github-showcase` is ready. The repo is private and Pages is currently off.
- **Any listing, public demo, paid deploy, or taking payment.**
- **Lawyer review** of the licence and of the hosted terms, privacy and refund drafts before sale or go-live.

Useful later, also needing his OK: a live demo site so buyers can click around; a short demo video for the listing; two or three beta businesses for reviews.

## Ranked next steps

Skip anything already shipped on `main` or already being built on an in-flight branch (do not duplicate the brand kit, hosted SaaS, security hardening, the GitHub showcase, themes, or chat/staff/motion). **Finish the in-flight branches first.**

| # | Item | Why | Notes |
| --- | --- | --- | --- |
| 1 | **Finish in-flight branches** | They are already underway and other work should build on PR #17. | `hosted-saas`, `security-hardening`, `github-showcase`, `themes`, `chat-staff-motion`, and the video. |
| 2 | **Stripe deposits** | Closes the loop on deposits the way invoice checkout already does. | Pay links and optional deposits exist. Add Checkout / webhook so a card deposit at booking marks itself paid without manual recording. |
| 3 | **Embeddable booking widget** | Businesses want the booker on their own website. | CSP already has an embed opt-in. Keep it small, branded from the kit, and safe to host off-site. |
| 4 | **Offsite backups to S3, B2 or R2** | Local nightly backups are not enough if the server is lost. | `python -m app.backup` already does local snapshots. Add an opt-in offsite push and a restore button; keep secrets out of git. |
| 5 | **Native-speaker translation review** | Non-English catalogs are machine translated. | Review `es`, `fr`, `de`, `pt` and `zh-Hans` before a sale. Flip `"review"` when a catalog has been checked. |
| 6 | **PDF reports for accountants** | Reports and CSV exist; accountants often want a printable pack. | Revenue, tax, who owes, and a period pack they can file. |
| 7 | **Two-way calendar sync** | Stops double-booking with personal life. A common setup ask. | Read-only ICS feeds already exist. Google / Outlook: busy times block booking; bookings appear in the owner’s calendar. |
| 8 | **No-show fees** | Deposits already count toward no-show and late-cancel fee invoices. | Tighten issuing and collecting the fee itself, including to a saved card, inside the cancel policy, without surprising clients. |
| 9 | **Sentry and uptime alerts** | Owners and Andrew need to know when a host is down or erroring. | Opt-in, no secrets in the repo, careful with personal data in error reports. |
| 10 | **Icon and image compression** | Smaller installable-app icons, faster first load. | Follow the existing image pipeline; do not commit huge binaries. |

Lower priority (researched, deferred): products and inventory on invoices, live bank feeds, payroll, multi-currency, late fees, a mileage log, receipt OCR, purchase orders. Live bank feeds and payroll have extra legal and accreditation cost; do not start them unless Andrew asks.

## Starter prompt

Paste this into Codex or Antigravity after opening the repo:

```
Read HANDOFF.md and AGENTS.md in U1-OS/ServiceDesk-Kit. Follow the rules exactly. Check git branch -r for the in-flight branches, pick the first unfinished one, finish it with tests on SQLite and Postgres, keep 6 languages complete, push to a branch and open a PR into main. Don't merge. Then append a line to HANDOFF.md's session log.
```

## Session log

Append a row at the end of every session. Times are Australia/Melbourne (AEDT, UTC+11).

| When (AEDT) | Who | Branch / PR | What happened |
| --- | --- | --- | --- |
| 29 Nov 2026, evening | Handoff for Codex and Antigravity (requested in t64u) | `agent-handoff` / [PR #16](https://github.com/U1-OS/ServiceDesk-Kit/pull/16) | Added `AGENTS.md`, `GEMINI.md`, `.agent/rules/project.md`, `HANDOFF.md` and `docs/PROMPTS.md`. Opened a pull request into `main`. Did not merge. |
| 29 Nov 2026, 11:05 PM | Handoff refresh (requested in t70u, Andrew at 90% weekly usage) | `agent-handoff` / [PR #16](https://github.com/U1-OS/ServiceDesk-Kit/pull/16) | Updated `HANDOFF.md` with PR #17 (`brand-kit-v2`, merge first), in-flight `themes` and `chat-staff-motion` branches, and a starter prompt. Did not merge. |
