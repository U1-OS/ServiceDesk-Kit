<p align="center">
  <img src="../docs/assets/header.webp" alt="ServiceDesk Kit" width="1200">
</p>

> Sales-page draft for the self-hosted template. The buyer zip (`ServiceDesk-Kit-v1.zip`) is **not** stored in this repository; it belongs on Gumroad or Lemon Squeezy once the listing is approved. PRs #11–#15 are in `main` as of 29 Nov 2026. The `LICENSE` file is still a draft and must be approved before any sale.

# 💳 Solo Operator Portal

**Buy your business portal once. Host it yourself. Keep your name on it.**

A self-hosted client and booking portal for one-person service businesses. Bookings, Australian tax invoices, payments and receipts, reminders that actually send, and a client page that shows your brand, not a software company's. One payment. Your server. Your data, exportable in one click.

**$179 USD, one-time.** Launch price: **$129** for the first 20 buyers. Sold on Lemon Squeezy (Gumroad as backup).

---

## The problem this fixes

You already know the pattern. A tool that started cheap quietly becomes a bill you resent.

- Square users have reported Appointments Plus moving from $29 to $49 a month, sometimes with a forced plan change they did not ask for.
- HoneyBook raised its Starter plan from $19 to $36 a month in February 2025 — an 89% jump. Higher plans rose too. Removing “Powered by HoneyBook” from the client experience still sits on a dearer tier.
- SimplePractice users have described the starter plan going from $29 to $49.
- Xero plans in Australia have risen again and again (prices include GST). Some people have found it hard to get at their own records after they cancel.

On top of the price, you rent the roof over your client work: per-seat fees if you ever add help, annual contracts that are awkward to leave, and a portal that still looks a bit like the vendor's.

Solo Operator Portal is the simpler thing: source code you run yourself. You pay once. You host it. You keep the data even if you later stop using the software.

It is not a full Square, HoneyBook, Jobber or Xero replacement. It does not process cards or do BAS or payroll. Texts go through your own Twilio account (or any webhook), at that provider's cost and with no markup from us. This is the back office and the client-facing portal, with invoices and payment records your bookkeeper can use.

---

## Features

- **Australian tax invoices, done properly.** "Tax invoice" heading, your ABN (checked against the ATO check digit), GST per line, "Total price includes GST", and numbers with no gaps. GST/VAT presets for 13 countries. Invoices look like they came from Stripe or Xero: your logo and accent colour, bank details, a pay-link button and a scan-to-pay QR code. Print or save any invoice, receipt or credit note as an A4 or Letter PDF from the browser.
- **Payments and receipts.** Record cash, bank transfer, card or link payments, part payments and refunds, each with a numbered receipt. See unpaid, part-paid, paid and overdue at a glance, plus what you're owed and what came in this month.
- **Refunds and returns.** Refund in full or in part, by amount or by line, to cash, bank, card, link, store credit or pack sessions. Each refund gets a numbered credit note (an "adjustment note" in Australia) with the GST adjustment shown. Clients can request a refund from their portal, and you approve or decline it. Returned items are tracked with their condition and restock.
- **Deposits and no-show fees with no add-on.** Take a deposit on a booking, then raise a no-show or late-cancel fee in one click. The deposit is counted toward the fee.
- **Reminders that really send.** Confirmations, reminders, invoices and overdue nudges go out by email (any SMTP) and by SMS or WhatsApp (your Twilio, or any webhook). A status panel shows sent, waiting and failed, and you can send yourself a test. Nothing sends until you set it up.
- **Your data, any time.** One click downloads every client, booking, invoice and payment as CSV (opens in Excel or Google Sheets) or as a full database file. No export fees, no "files one at a time".
- **Optional Xero sync.** Connect with Xero's standard sign-in. Clients are matched by email, and invoices arrive as drafts with the right GST treatment for your bookkeeper. It's off by default and works on Xero's free developer tier.
- **Clients move or cancel without calling you.** Every confirmation has a "Manage my booking" link: no account, no password. They pick a new time or cancel, but only inside your cancel window. After that, the page tells them to contact you. Signed-in clients can do the same, add bookings to their calendar or subscribe to a private calendar feed. After a visit, a review request goes out once.
- **A waitlist that fills itself.** When a time is full, the booking page offers "Full · join waitlist". When someone cancels, the next person automatically gets an email or text with a claim link and a countdown, and the seat is held for them (2 hours by default, you choose). If they don't claim it, it goes to the next person. Cancellations turn back into revenue while you're busy working.
- **Set up in minutes with a guide.** After you create your account, a seven-step guide covers business details, your logo and colour, services, opening hours, payment details and booking rules. It ends with your booking link and a QR code to print or share.
- **Owner back office.** Enquiries, schedule, attendance, rosters, private notes (encrypted), intake forms, notices, packs and memberships, and an audit trail. Owner and manager accounts use an authenticator.
- **Six languages.** English, Spanish, French, German, Brazilian Portuguese and simplified Chinese.
- **Live on your own domain with one command.** `./scripts/go-live.sh book.yourbusiness.com` on any small VPS with Docker. It generates your secrets, sets up automatic HTTPS, and turns on nightly backups (14 kept) with a one-command restore. SQLite to start, or Postgres when you're ready. Fly.io and Render configs are included too.
- **Secure by default.** Two-factor sign-in for every account, a strict content security policy and security headers, rate limits on sign-in and booking, encrypted private notes, and pinned dependencies that pass a vulnerability audit. Lighthouse scores on the public page: 100 for accessibility and best practices, 93+ for mobile performance. An automated WCAG 2.2 AA check of 34 screens finds no issues.
- **A portal that looks premium.** A landing page with a live dashboard preview, a three-step booking flow with a day strip and a confirmation burst, and an owner dashboard laid out as a bento grid: a 12-week money chart, KPI tiles, an Up next timeline and shortcuts. Dark-first with a full light mode, a notification bell and a Cmd/Ctrl+K quick-jump menu. It takes your brand colours from one config file. No framework and no CDN, and the fonts are bundled.
- **Works on a phone, and installs like an app.** Add it to your home screen with your name and logo. It opens instantly and shows a clear offline note if the signal drops. There's a floating tab bar, a sticky confirm bar when booking, thumb-sized buttons, and tables that turn into cards.
- **A one-click demo with a real-looking history:** twelve weeks of income, invoices still owed, an overdue one, and a full class with a waitlist. All fictional.

**Not included:** card processing (record payments or use your own Stripe or bank link), BAS or payroll, text-message credits (you use your own provider), a hosted account run by us, or custom build work.

---

## Screenshots (listing gallery, in this order)

All fictional demo data ("Northside Studio"). The new screens are in `shots/perfect/` (before-* and after-* pairs). Documents are in `shots/v4/after/`, and sign-in is in `shots/v3/`.

1. `v3/d-sign-in.png`: the landing page with the live dashboard preview (cover image)
2. `perfect/after-owner-home.png`: owner home with a 12-week income chart, amounts owed and overdue, and the Up next timeline
3. `perfect/after-manage-move.png`: a guest moving their booking from the email link, with no account
4. `perfect/after-m-claim.png`: the waitlist claim page on a phone, with the countdown
5. `perfect/after-booker-waitlist.png`: a full time showing "Full · join waitlist"
6. `perfect/after-guide-live.png`: the last step of the setup guide, with the booking link and QR code
7. `perfect/after-guide-brand.png`: logo and colour in the setup guide
8. `v4/after/d-invoice.png`: the tax invoice on screen, with the action bar, pay link and QR
9. `v4/after/d-invoice-print.png`: the same invoice printed or saved as a PDF (A4 or Letter)
10. `v4/after/d-owner-refunds.png`: refunds and returns, with requests, approvals and credit notes
11. `perfect/after-m-owner-home.png` and `perfect/after-m-manage.png`: phone layouts
12. `perfect/after-offline.png`: the installed app showing its offline note
13. `perfect/before-owner-home.png` next to `perfect/after-owner-home.png`: a before-and-after pair for a launch post (optional)

---

## What's in the zip

You get the full source for the self-hosted portal:

- Application code (`app/`) and the static front end (`static/`), including language catalogs
- `README.md`, `SETUP.md`, `docs/SETUP.md` (going live, the setup guide, money, messaging, Xero, backups, security) and `BUYER-README.md`
- `config.example.json` and `.env.example`
- `scripts/go-live.sh` with `docker-compose.prod.yml` and a `Caddyfile`, for one-command HTTPS with nightly backups (`python -m app.backup` handles backup, listing and restore)
- `Dockerfile`, `docker-compose.yml`, `fly.toml`, `render.yaml`, and helper scripts (`scripts/run-local.sh`, `scripts/deploy.sh`, `scripts/seed_demo.py`)
- Schema notes in `docs/database-schema.md`, plus fictional demo screenshots in `docs/screenshots/`
- Tests and quality checks (`tests/`, `scripts/check_i18n.py`, `scripts/check_unbranded.py`)

You also get documentation and 12 months of product updates. After that, you still own and can keep running the code you bought.

---

## Requirements

- **Python 3.12** and `pip`, or [uv](https://docs.astral.sh/uv/), to run it on your machine
- **Or Docker** (and Docker Compose) if you would rather not install Python
- A small VPS or a Fly.io / Render account if you want it on the public internet
- Optional: PostgreSQL, SMTP for email, a Twilio account (SMS/WhatsApp) or another webhook-based provider, a Stripe Payment Link or bank-transfer link, and a free Xero developer app if you want Xero sync

You should be comfortable following a written setup guide, or have someone who is.

---

## FAQ

**Do I need to be a developer?**
No, but you need to be comfortable pasting one command into a server. Rent a small VPS with Docker, point your domain at it, and run `./scripts/go-live.sh your.domain`. You get HTTPS and nightly backups, and the in-app setup guide does the rest. Or have a helper do that one step. This is not a hosted app that appears by magic after you pay.

**Where does it run?**
On your machine, or on a host you choose. SQLite is fine to start. Postgres is there when you want it. Guides cover Docker, Fly.io, and Render.

**How do clients pay me?**
Your invoices show your bank details and a payment reference, and can include a Stripe Payment Link or other pay link you already use. When money arrives, record it (cash, bank, card or link) and the client gets a numbered receipt. The portal never takes or stores card numbers.

**Will reminders actually go out?**
Yes, once you add your email (SMTP) details. Add Twilio or a webhook too and they also go out by SMS or WhatsApp. A built-in sender handles it, and Settings shows what was sent, what is waiting and what failed.

**Are the invoices valid tax invoices in Australia?**
When you turn GST on and add your ABN, invoices follow the ATO's tax-invoice checklist: "Tax invoice", your ABN, the date, each item with quantity and price, the GST amount, and which items are taxable. Check with your accountant for your situation.

**Can I get my data out?**
Any time, in one click: a CSV zip of everything, or the whole database file. The production setup also backs up every night, keeps two weeks of copies, and restores with one command.

**What about Xero?**
It's optional and off by default, and the portal runs your invoices and payments without it. If your bookkeeper uses Xero, connect it in a few minutes with Xero's standard sign-in and approved invoices arrive as drafts. A free Xero developer app is enough for one business.

**Which languages are included?**
English, Spanish, French, German, Brazilian Portuguese, and simplified Chinese. Switch language in the header, or set a business default. Non-English catalogs should be reviewed if you will use them with clients — they were machine-translated.

**Is this a subscription?**
No. $179 USD once (or $129 if you are one of the first 20 buyers). You get the source, the docs, and 12 months of updates. After those 12 months you can keep running what you have.

**Can I use it for more than one business?**
This licence is intended to cover one business and one live (production) install. A second business needs a second licence. You may also run a local or staging copy for testing. **Final licence terms need Andrew's approval.** See below.

**Can I resell it or put it in my own template shop?**
The intended terms are no: you may run it for your own business, and you may not resell, redistribute, or relicence the source. Agencies who want to deploy portals for several clients should look at the Agency Deploy Kit when it is offered. **Final licence terms need Andrew's approval.**

**What support do I get?**
Help with documented setup and clear product bugs, by email, during the first 12 months. Not included: custom features, migrating your old data, or us logging in to host it for you.

**What if it won't run?**
See the draft terms of sale for the suggested refund rule: a short window if the documented local or Docker setup does not work as described, provided you have not put it into live client use or shared the code.

**You keep saying I own my data. What does that mean?**
The app and the database live on infrastructure you control. If you stop using the software, you still have the files. You are not locked out of a rented account.

---

## Licence (draft)

The zip has a **draft** single-business licence. Its first line says it needs Andrew's approval before sale, and nothing should be sold until that line is gone.

**Draft terms:** one business per purchase. You may change the code for that business's own use. No resale, redistribution or hosting for other businesses. No warranty.

---

## Pricing

| | Price |
| --- | --- |
| Solo Operator Portal, one-time | **$179 USD** |
| Launch offer, first 20 buyers | **$129 USD** |

One business per purchase (once the licence is approved). Source code, docs, and 12 months of updates. Lemon Squeezy is the planned store, so tax handling and a licence key are taken care of at checkout. Gumroad is the backup if needed.


---

<p align="center">
  <a href="../README.md">Home</a> ·
  <a href="../docs/README.md">Docs</a> ·
  <a href="../docs/SETUP.md">Setup</a> ·
  <a href="../SECURITY.md">Security</a> ·
  <a href="README.md">Launch pack</a> ·
  <a href="../LICENSE">Licence</a>
</p>
