<p align="center">
  <img src="docs/assets/banner.webp" alt="ServiceDesk Kit: the public landing page with Apple, Google and email sign-in, and a live dashboard preview" width="1200">
</p>

<h1 align="center">ServiceDesk Kit</h1>

<p align="center"><strong>Buy once. Host it yourself. Keep your name on it.</strong></p>

<p align="center">
  A self-hosted client portal, booking page and back office for a service business.<br>
  Your server. Your brand. Your data.
</p>

<p align="center">
  <img src="docs/assets/badges/python.svg" alt="Python 3.12">
  <img src="docs/assets/badges/fastapi.svg" alt="FastAPI">
  <img src="docs/assets/badges/tests.svg" alt="Tests included">
  <img src="docs/assets/badges/licence.svg" alt="Licence draft">
</p>

<p align="center">
  <a href="#-quick-start">Quick start</a> ·
  <a href="#-what-you-get">Features</a> ·
  <a href="#-how-it-compares">Compare</a> ·
  <a href="#-pricing">Pricing</a> ·
  <a href="#-docs">Docs</a> ·
  <a href="SECURITY.md">Security</a>
</p>

> [!NOTE]
> This is a **self-hosted template**, not a hosted account run by us. The `LICENSE` is still a **draft** and must be approved before any sale. The Buy button is a placeholder until a store URL is added. The buyer zip is not in this repository; it belongs on Gumroad or Lemon Squeezy.

## ✨ See the product (V9 Master Fintech OS)

All pictures use fictional demo data (Northside Studio / Harbour Pilates). See [`DEVELOPMENT_CHECKLIST.md`](DEVELOPMENT_CHECKLIST.md) for the complete verified feature matrix and external integration boundaries.

| Business Command Centre (Premium Light) | Futuristic Midnight + AI Business Copilot | Accounting Controls (Lock Dates, Fixed Assets, POs) |
| :---: | :---: | :---: |
| <img src="docs/assets/screenshots/owner-home.webp" alt="V9 Business Command Centre with 10-department coloured sidebar, FY selector, Quick Create, and live KPIs" width="400"> | <img src="docs/assets/screenshots/copilot-midnight.webp" alt="Futuristic Midnight Mode with Grounded AI Business Copilot answering live profit queries and showing ledger citations" width="400"> | <img src="docs/assets/screenshots/accounting-controls.webp" alt="Accounting Period Lock Date, Fixed Assets & Straight-Line Depreciation, Purchase Orders and Smart Automation Centre" width="400"> |

| Live 6-Month Revenue vs Expenses & Donut | Owner Money & Treasury | Branded Tax Invoice |
| :---: | :---: | :---: |
| <img src="docs/assets/screenshots/command-charts.webp" alt="Real 6-Month Revenue vs Expenses bar chart and Expense Breakdown donut chart" width="400"> | <img src="docs/assets/screenshots/owner-money.webp" alt="Owner Money & Treasury with linked business bank card and direct payouts" width="400"> | <img src="docs/assets/screenshots/invoice.webp" alt="Australian tax invoice with a pay button and action bar" width="400"> |

<p align="center">
  <img src="docs/assets/screenshots/sign-in.webp" alt="Landing page: Book a time, with Apple, Google and email sign-in" width="900">
</p>

<table>
  <tr>
    <td align="center" width="33%"><img src="docs/assets/screenshots/sign-in-phone.webp" alt="Landing page on a phone" width="240"><br><sub>Sign-in on a phone</sub></td>
    <td align="center" width="33%"><img src="docs/assets/screenshots/owner-home-phone.webp" alt="Owner home on a phone" width="240"><br><sub>Owner home</sub></td>
    <td align="center" width="33%"><img src="docs/assets/screenshots/two-factor-phone.webp" alt="Two-factor setup on a phone" width="240"><br><sub>Two-factor, required</sub></td>
  </tr>
</table>

<details>
<summary>More screenshots</summary>

<br>

| Manage a booking (no account) | Waitlist claim | Setup guide with QR |
| :---: | :---: | :---: |
| <img src="docs/assets/screenshots/manage-booking.webp" alt="A guest moving their booking from an email link" width="400"> | <img src="docs/assets/screenshots/waitlist-claim.webp" alt="Timed waitlist claim page" width="400"> | <img src="docs/assets/screenshots/setup-guide.webp" alt="Last step of the setup guide, with booking link and QR code" width="400"> |

| Reports | Quotes | Refunds |
| :---: | :---: | :---: |
| <img src="docs/assets/screenshots/reports.webp" alt="Reports: revenue, no-show rate and retention" width="400"> | <img src="docs/assets/screenshots/quotes.webp" alt="Owner quotes list" width="400"> | <img src="docs/assets/screenshots/refunds.webp" alt="Refunds and returns with credit notes" width="400"> |

| Gift voucher | Waiver | Receipt print |
| :---: | :---: | :---: |
| <img src="docs/assets/screenshots/gift-voucher.webp" alt="Gift voucher page" width="400"> | <img src="docs/assets/screenshots/waiver.webp" alt="Signed waiver" width="400"> | <img src="docs/assets/screenshots/receipt-print.webp" alt="Numbered receipt ready to print or save as PDF" width="400"> |

Full catalogue: [launch/screenshots.md](launch/screenshots.md).

</details>

## 🚀 Quick start

**Go live in one command** on any small Linux server with Docker (a $5–6/month VPS is plenty). Point your domain at it, then:

```sh
./scripts/go-live.sh book.yourbusiness.com you@yourbusiness.com
```

That writes `.env` with fresh random secrets, starts the portal behind automatic HTTPS (Caddy and Let's Encrypt), and turns on nightly backups. Open your domain, create the owner account, and the **setup guide** walks you through logo, services, hours and payments. Copy `KIT_DATA_KEY` from `.env` into your password manager. Details: [docs/SETUP.md](docs/SETUP.md).

> [!TIP]
> Same thing: `./scripts/deploy.sh production book.yourbusiness.com you@yourbusiness.com`. Fly.io and Render configs are included too (`./scripts/deploy.sh fly` or `render`).

**On your machine:**

```sh
python -m pip install -r requirements.txt
./scripts/run-local.sh
```

Open http://127.0.0.1:8000 . With demo mode on, the sign-in page has one-click buttons for the fictional owner, staff, and client accounts.

| Role | Email | Authenticator |
| --- | --- | --- |
| Owner | rowan.blake@example.test | Required |
| Manager | quinn.adeyemi@example.test | Required |
| Staff | jordan.hale@example.test | Required |
| Client | priya.shah@example.test | Required |

Two-factor is mandatory for every account. The shared demo password is `DemoPortal!26`, and every demo account uses the same demo authenticator key. Both are returned by `GET /api/demo`, which exists only while demo mode is on. The one-click demo buttons skip sign-in and two-factor (demo mode only). These accounts are fiction.

> [!WARNING]
> Turn demo mode off and set a real session secret before you put this in front of clients. Production will not start with demo mode, a short secret, or a placeholder secret.

Clients can also sign up and sign in with Google, Apple, or email and password. See [docs/SETUP.md](docs/SETUP.md#8-sign-in-with-google-apple-or-email-and-two-factor-for-everyone).

To seed without starting the server:

```sh
python scripts/seed_demo.py
```

**Local demo container:** `./scripts/deploy.sh local` (Docker Compose with demo mode on). Do not expose it publicly; the demo password is published.

## ✨ What you get

- **📅 Guests manage their own bookings** from a link in the confirmation email: move or cancel inside your policy window, no account needed.
- **📅 A waitlist that fills itself:** when a seat frees up, the next person gets a timed claim link by email or text, and the seat is held for them.
- **🚀 First-run setup guide:** business details, logo and colour, services, opening hours, payments, booking rules, and a go-live page with your booking link and a QR code.
- **📱 Installable app** on phones and desktops, with an offline shell.
- **🔐 Security headers and a strict CSP, rate limits, pinned and audited dependencies, automatic backups** with one-command restore.
- Family, staff, manager, and owner sign-in. Sign up with **Google, Apple, or email**. Two-factor is required for everyone.
- Public self-booking into open times. Standing weekly bookings. Session packs and memberships.
- **💳 Australian tax invoices:** "Tax invoice" heading, an ABN checked against the ATO check digit, GST per line, "Total price includes GST", numbers with no gaps. GST/VAT presets for 13 countries. Pay-link button and a scan-to-pay QR code. Print or save any invoice, receipt or credit note as an A4 or Letter PDF.
- Payments: cash, bank, card or link, part payments, refunds and voids, with numbered receipts. Clients can request a refund. Returned items can be tracked.
- **💳 Card payments through your own Stripe account**, with no platform cut: invoices, booking deposits (with signed email links and automatic webhook receipts) and online gift vouchers. The portal never stores card numbers.
- Reminders really send: SMTP email plus Twilio SMS/WhatsApp or any webhook. A delivery status panel and a test send. Nothing goes out until you configure it.
- Quotes with optional extras, accepted by e-signature. Signed waivers. Gift vouchers and promo codes.
- **📊 Reports:** revenue, no-shows, retention and who owes. Close a day (rain or illness) and email every client.
- **🎨 Brand kit** (Business → Brand kit): light and dark logos (SVG cleaned for safety, or PNG), optional app icon, brand colours with automatic readable contrast, legal name, ABN, address, contact, footer and email signature, three invoice layouts and a live preview — applied automatically across invoices, receipts, credit notes, statements, quotes, waivers, vouchers, emails, the portal, favicon, installable-app icon and share card.
- **👤 Profile photos** for clients, staff and owners: in-browser crop and zoom, re-encoded on the server to small WebP + JPEG with location/camera metadata removed, initials fallback, and one-time copy of the Google sign-in photo. Clients never see other clients' photos.
- **📒 Lightweight books:** scheduled payment reminders (up to five steps before, on and after the due date), customer statements (outstanding and activity, one client or everyone), expenses with receipt photos and GST credits, a GST/BAS helper (G1, 1A, 1B) with profit and loss, and bank CSV import with suggested matches, auto-match and undo.
- Optional Xero sync over OAuth 2.0: contacts matched by email, invoices pushed as drafts. Off by default.
- **🌍 Six languages:** English, Spanish, French, German, Brazilian Portuguese and simplified Chinese.
- Your data, any time: a one-click CSV zip (secrets left out), or a SQLite database copy. Nightly backups when you use the go-live script.

<p align="center">
  <img src="docs/assets/screenshots/invoice-print.webp" alt="Printable tax invoice with bank details, pay link and QR code" width="720">
</p>

## 🎨 Brand kit, profile photos and books

Upload your logo and colours once. They apply automatically to invoices, quotes, receipts, credit notes, statements, waivers, vouchers, emails, the booking page, the portal, sign-in, favicon, the phone app icon and the share card. Clients, staff and owners get profile photos (Google sign-in photos are copied once automatically). Also included: staged payment reminders, customer statements, expenses with receipt photos, a GST/BAS helper with profit and loss, and bank CSV import with matching.

| Logo and colours | Branded invoice | Branded email |
| :---: | :---: | :---: |
| <img src="docs/assets/screenshots/brand/brand-settings.webp" alt="Brand kit settings: logo and colours" width="400"> | <img src="docs/assets/screenshots/brand/invoice-branded.webp" alt="Invoice with the business logo and colours applied automatically" width="400"> | <img src="docs/assets/screenshots/brand/email-branded.webp" alt="Email header with the business logo" width="400"> |

<details>
<summary>More brand kit previews</summary>

<br>

| Profile photos | Customer statement | Payment reminders |
| :---: | :---: | :---: |
| <img src="docs/assets/screenshots/brand/photo-crop.webp" alt="In-browser photo crop and zoom" width="400"> | <img src="docs/assets/screenshots/brand/statement-branded.webp" alt="Branded customer statement" width="400"> | <img src="docs/assets/screenshots/brand/reminders-stages.webp" alt="Scheduled payment reminder stages" width="400"> |

| Expenses | Bank import | GST / BAS helper |
| :---: | :---: | :---: |
| <img src="docs/assets/screenshots/brand/expenses.webp" alt="Expenses with receipt photos" width="400"> | <img src="docs/assets/screenshots/brand/bank-import.webp" alt="Bank statement import and matching" width="400"> | <img src="docs/assets/screenshots/brand/tax-helper.webp" alt="GST and profit-and-loss helper" width="400"> |

</details>

## 📊 How it compares

Honest comparison of the **self-hosted template in `main`** (PRs #11–#17) with typical Xero and Square plans. This is not a claim that the kit is a full accounting suite or a card terminal.

| | ServiceDesk Kit | Xero | Square |
| --- | --- | --- | --- |
| Price | **$179 once** ($129 for the first 20 buyers) | Monthly subscription (prices have risen over time) | Monthly appointment plans, plus processing fees |
| Where it runs | **Your** server, or a host you choose | Their cloud | Their cloud |
| Your data | On infrastructure you control; one-click export; nightly backups | In their account | In their account |
| Bookings, waitlist, guest manage links | Yes | No (accounting) | Appointments on paid plans |
| Australian tax invoices, credit notes, QR pay | Yes | Yes | Invoices (support varies by country) |
| Brand kit, profile photos & lightweight books | Yes (logos on docs/mail, statements, reminders, expenses, GST/BAS helper, bank CSV import) | Yes (full accounting & bank feeds) | Branding on paid tiers; no BAS/books |
| Card payments | Your own Stripe account, no platform cut | Payments add-on | Square processing fees |
| Reminders | Email and SMS through **your** providers, no markup | Yes | Yes |
| Two-factor | Required for every account | Available | Available |
| Client portal in your name | Yes | Statements / client tools | Booking site |
| Languages included | Six | Varies by market | Varies by market |
| Payroll, POS, live bank feeds | No | Yes (accounting, payroll, live feeds) | POS and hardware; payroll as an add-on |

We are not affiliated with Xero or Square. Prices and plans change; check their sites before you compare.

## 🔐 Security

Two-factor is required for everyone. Sessions are hashed on the server, changes need a CSRF token, and a strict content security policy and security headers are on by default. Sign-in and public booking are rate-limited. Private notes are encrypted at rest. Dependencies are pinned and audited in CI. The go-live script turns on HTTPS and nightly backups.

How to report a problem: [SECURITY.md](SECURITY.md). Please do not open a public issue for a vulnerability.

## 💳 Pricing

| | Price |
| --- | --- |
| Launch offer, first 20 buyers | **$129 USD**, one-time |
| Solo, one-time | **$179 USD** |

One business per purchase (once the licence is approved). Source code, docs, and 12 months of updates. After that you can keep running what you have. Lemon Squeezy is the planned store, with Gumroad as backup.

**Buy:** store link coming. Nothing is listed, and no payment is taken, until the licence is approved and the owner gives an explicit OK.

Studio ($299) and Agency ($449) licences, and a hosted monthly subscription, are planned later and are not for sale yet.

## 📚 Docs

| Guide | What it covers |
| --- | --- |
| [Docs index](docs/README.md) | Map of every guide |
| [Setup](docs/SETUP.md) | Going live, tax, payments, mail, Xero, Google/Apple sign-in, backups |
| [Buyer start guide](launch/BUYER-README.md) | The short guide that ships to buyers |
| [Security policy](SECURITY.md) | How to report a problem, and the shipped defaults |
| [Database schema](docs/database-schema.md) | Tables, invoices, credits, audit |
| [Launch pack](launch/README.md) | Draft listing copy, terms and research (not a live listing) |
| [Product site](site/index.html) | Static marketing site, ready for GitHub Pages, Vercel or Cloudflare Pages |

## ❓ FAQ

**Do I need to be a developer?**
No, but you need to be comfortable pasting one command into a server, or have someone who is. This is not a hosted app that appears by magic after you pay.

**How do clients pay me?**
Invoices can show your bank details and a payment reference, a Stripe Payment Link, or another pay link you already use. Card payments can go through your own Stripe account. The portal never stores card numbers.

**Are the invoices valid tax invoices in Australia?**
When you turn GST on and add your ABN, invoices follow the ATO's tax-invoice checklist. Check with your accountant for your situation. This is not tax advice.

**Can I get my data out?**
Yes, any time: a CSV zip of everything, or the whole database file. Production also backs up every night.

**Is this a subscription?**
The template is not. $179 once (or $129 for the first 20 buyers), plus 12 months of updates. A hosted monthly version is being built separately and is not for sale yet.

**Can I use it for more than one business?**
The intended licence covers one business and one live install. A second business needs a second licence. **Final terms need the owner's approval.**

## ⚖️ Licence

`LICENSE` is a **draft** single-business licence. It needs the owner's approval before any sale. Suggested terms: one business, you may change the code for that business's own use, no resale or redistribution, no warranty.

## 🧪 Tests

```sh
python -m pip install -r requirements-dev.txt
python scripts/check_unbranded.py
python scripts/check_i18n.py
python -m pytest tests -q
```

PostgreSQL:

```sh
KIT_TEST_POSTGRES_URL=postgresql://kit:password@127.0.0.1:5432/kit python -m pytest tests -q
```

With the URL set, `tests/test_brand_kit.py` runs every brand, photo and books test on both SQLite and PostgreSQL.

The automated quality workflow runs on pushes to `main` and on pull requests. It runs the branding and translation checks, SQLite and PostgreSQL test suites, and a dependency audit.

## Deploy and upgrades

- Production: `./scripts/deploy.sh production your.domain you@yourbusiness.com` (same as go-live).
- `GET /api/health` is the health check. It does not return secrets or customer records.
- To upgrade: back up (`python -m app.backup`), keep `config.json` and `.env`, replace the application files, and start again. New tables and columns are added in place. There is no destructive migration.

---

<p align="center">
  <a href="#servicedesk-kit">Top</a> ·
  <a href="docs/README.md">Docs</a> ·
  <a href="docs/SETUP.md">Setup</a> ·
  <a href="SECURITY.md">Security</a> ·
  <a href="launch/README.md">Launch pack</a> ·
  <a href="LICENSE">Licence</a>
</p>
