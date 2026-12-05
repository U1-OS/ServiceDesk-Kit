<p align="center">
  <img src="assets/header.webp" alt="ServiceDesk Kit" width="1200">
</p>

# 🚀 Setup: going live, money, messages, Xero, sign-in, backups and your data

This page covers the features added for running the whole business from the portal: tax invoices, payments, automatic reminders, the optional Xero link, data export and calendar feeds. The basic install is in the main [README](../README.md).

> [!TIP]
> On a small VPS with Docker, `./scripts/go-live.sh book.yourbusiness.com you@yourbusiness.com` writes secrets, turns on HTTPS and nightly backups, then the in-app setup guide does the rest.

> [!NOTE]
> Tax wording follows ATO guidance but this is not tax advice. Check invoices with your accountant before you rely on them.

## 💳 1. Tax invoices (GST, VAT and others)

Sign in as the owner and open **Settings > Tax and invoices**.

- **Registered for GST/VAT.** Off by default. If your business is not registered, invoices show no tax line. In Australia they also print "The supplier is not registered for GST."
- **ABN / tax number.** In Australia the ABN is checked with the ATO check-digit test before it is saved, and GST cannot be turned on without one.
- **Rate** and **Prices include tax.** The country chosen at setup fills these in: AU and NZ GST, UK/IE VAT, and presets for DE, FR, ES, PT, BR, CA, US, SG and CN. You can change them.
- **Invoice prefix**, **payment terms**, **how to pay** (bank details) and **footer**.

What an Australian tax invoice prints, following ATO guidance:

- "Tax invoice" as the heading
- your name or legal name, and your ABN
- the issue date
- a description, quantity and price for each line
- the GST amount, with "Total price includes GST" when prices are inclusive
- a `*` on each taxable line, plus a note when some lines are GST-free
- the client's name

Invoice numbers are given at approval, in order, with no gaps. Drafts carry no number and clients never see them. Each approved invoice keeps a snapshot of your business details, so later edits to Settings do not change old invoices.

To print or save as PDF, use **Invoices > View / print**. This opens a clean page that prints to PDF from any browser, in every language (including Chinese), with nothing extra to install.

Tax rules change. Check your invoices with your accountant before you rely on them.



<p align="center">
  <img src="assets/screenshots/invoice.webp" alt="Tax invoice on screen, with pay link, QR code and action bar" width="720">
</p>

<table>
  <tr>
    <td align="center"><img src="assets/screenshots/invoice-print.webp" alt="Printable tax invoice" width="400"><br><sub>Print / PDF</sub></td>
    <td align="center"><img src="assets/screenshots/refunds.webp" alt="Refunds and credit notes" width="400"><br><sub>Refunds and credit notes</sub></td>
  </tr>
</table>

## 💳 2. Payments, deposits, refunds and fees

- **Record payment** on an invoice: cash, bank transfer, card (in person), payment link or other. Each payment gets a receipt number (`RCT-00001`…) and a printable receipt.
- Part payments are allowed. A payment larger than the balance is refused. Refunds cannot be larger than what was paid. Voiding a payment puts the balance back.
- The status pills read **Unpaid**, **Part paid**, **Paid** and **Overdue**. Overdue means past the due date with money still owing.
- **Deposits** are recorded on a booking and count towards that booking's invoice, including a no-show or late-cancel fee. When your own Stripe Checkout keys (`KIT_STRIPE_SECRET_KEY` and `KIT_STRIPE_WEBHOOK_SECRET`) are set and a deposit amount is configured in Booking rules, clients and guests get a **Pay deposit** button (and a signed `/pay/deposit/{id}` link in their confirmation email) that marks the deposit paid automatically via the Stripe webhook and emails a receipt.
- **No-show and late-cancel fees.** Set default amounts in Settings. After a booking is marked as a no-show (or cancelled), use **Fee** to draft a fee invoice. Any deposit already paid is taken off it.
- **Overdue reminders.** Optional and off by default. When on, a client with an overdue invoice gets at most one email reminder per week.
- The owner home shows money owed to you, overdue amounts and money received this month. Clients see what they owe on their home page and under **Invoices**.

Card numbers are never stored. A value that looks like a card number is refused.

## ✨ 3. Reminders that really send

Confirmations, reminders, invoice emails, overdue reminders and review requests all use one outbound queue. A background sender inside the app sends whatever is due every `KIT_OUTBOUND_INTERVAL_SECONDS` (default 60). Set it to `0` to turn the sender off and call `POST /api/outbound/process` from a cron job instead. The sender assumes one app process, which is how the included Dockerfile runs.

**Nothing is sent until you configure it.** With no provider set, messages wait safely in the queue.

### Email (SMTP)

| Variable | Example |
| --- | --- |
| `KIT_SMTP_HOST` | `smtp.example.com` |
| `KIT_SMTP_PORT` | `587` (STARTTLS) or `465` (SSL) |
| `KIT_SMTP_USERNAME` / `KIT_SMTP_PASSWORD` | your mail login, set as host secrets |
| `KIT_SMTP_FROM` | `bookings@yourbusiness.example` |
| `KIT_SMTP_TLS` | `true` for STARTTLS |
| `KIT_SMTP_SSL` | `true` for implicit SSL. Turns on by itself for port 465. |

Any SMTP service works, for example Google Workspace, Microsoft 365, Amazon SES, Postmark, Brevo or Mailgun.

### Text messages and WhatsApp

| Variable | Purpose |
| --- | --- |
| `KIT_SMS_PROVIDER` | `off` (default), `twilio` or `webhook` |
| `KIT_SMS_CHANNEL` | `sms` or `whatsapp` (Twilio). WhatsApp needs an approved Twilio WhatsApp sender. |
| `KIT_SMS_COUNTRY` | Two-letter country used to turn local numbers into international format. Default `AU`, so `0412 345 678` becomes `+61412345678`. |
| `KIT_TWILIO_ACCOUNT_SID` / `KIT_TWILIO_AUTH_TOKEN` / `KIT_TWILIO_FROM` | From your Twilio console. Set the token as a host secret. |
| `KIT_SMS_WEBHOOK_URL` / `KIT_SMS_WEBHOOK_SECRET` | Any other provider, or Zapier/Make. The portal POSTs `{"to", "body", "channel"}` as JSON and signs the raw body with HMAC-SHA256 in the `X-Kit-Signature` header (`sha256=<hex>`). |

**Settings > Messages and reminders** shows whether email and texts are ready, how many messages were sent, how many are waiting and how many failed, and the last failure (with the address masked). Use **Send me a test email / text** to check the setup.

## ✨ 4. Review requests

Add your Google (or other) review link under **Settings > Review requests**. The link must start with `https://`. When a visit is marked attended, the client gets one friendly message after the delay you choose. Each booking only ever sends one.

## 📅 5. Clients move or cancel themselves, a waitlist that fills itself, and calendar feeds

- **Guest manage link.** Every confirmation email has a **Manage my booking** link (`/manage#...`). No account or password: the guest sees the booking, picks another open time, or cancels, but only inside the cancel window you set in **Settings > Booking rules**. After that the page says the window has closed and shows your contact details. The link is a random 256-bit token stored only as a hash, and it sits after `#` so it never reaches server logs. Moving a booking issues a fresh link and retires the old one.
- **Self-filling waitlist.** When a time is full, the booking page shows **Full · join waitlist**. When someone cancels or moves, the first person waiting automatically gets an email (and a text, if texts are on) with a **claim** link and a countdown. The seat is held for them for **Waitlist claim time** minutes (default 120, from 10 minutes to 2 days), never past 5 minutes before the start. If they don't claim it, the next person is offered it. Turn automatic offers off in **Settings > Booking rules** to offer seats by hand from **Bookings > Waitlist**.
- **Closed days stay closed.** Closing a day (for example a public holiday) removes it from the booking page and the waitlist, and nobody can book or be offered it.
- Signed-in clients can move their own booking from the portal under the same rules.
- Each booking has an **Add to calendar** (.ics) download.
- **Calendar feed:** owners, staff and clients can make a private subscription link (`/calendar/<token>.ics`) for Google Calendar, Apple Calendar or Outlook. Making a new link switches the old one off.

## ✨ 6. Your data: export and automatic backups

**Settings > Your data** (owner only):

- **CSV zip:** one CSV per table, plus a README and a manifest. Private notes and intake answers are decrypted for you. Passwords, authenticator secrets, sign-in sessions and Xero tokens are never included.
- **Database file:** a consistent SQLite copy made with SQLite's backup API. Private notes stay encrypted with `KIT_DATA_KEY`, so keep that key with the file. If you run PostgreSQL, use `pg_dump` for a full copy.
- The panel also shows when the last automatic backup ran.

**Automatic backups.** The production setup (`./scripts/go-live.sh`) runs a backup container that writes one compressed copy a day and keeps the newest 14 (`KIT_BACKUP_KEEP`). You can also run one any time:

```sh
python -m app.backup          # write a backup now (SQLite online copy, or pg_dump for Postgres)
python -m app.backup list     # show the backups kept
# With Docker: docker compose -f docker-compose.prod.yml exec backup python -m app.backup list
```

**Restore (SQLite).** Stop the portal, then:

```sh
python -m app.backup restore /backups/portal-YYYYMMDD-HHMMSS.db.gz --yes
```

The current database is kept beside it as `portal.db.before-restore-...`, and the restored file is integrity-checked. For Postgres, restore into an empty database with `gunzip -c FILE | psql "$KIT_DATABASE_URL"`.

Before an offline SQLite restore, run `./scripts/verify-backup.sh /path/to/snapshot.db.gz` on the compressed archive. The verifier checks a temporary copy. For PostgreSQL, restore the SQL dump into an empty disposable database with `psql -X -v ON_ERROR_STOP=1` and compare expected row counts and totals before using it for recovery.

**Keep `KIT_DATA_KEY` safe and separate** (a password manager, not next to the backups). Without it, encrypted notes in a backup cannot be read. Copy the backup folder off the server now and then (for example `docker cp` or `rsync` to your laptop or cloud storage).

## 📊 7. Xero (optional)

Xero is optional. The portal handles invoices and payments on its own. Use Xero if your bookkeeper wants invoices there for BAS and bank reconciliation.

From 1 December 2026 Xero no longer offers new "Custom Connections", so the kit uses the standard OAuth 2.0 web-app flow. The free Xero developer Starter tier covers a single business.

1. Sign in at https://developer.xero.com/app/manage and choose **New app** > **Web app**.
2. Set the redirect URI to `https://YOUR-PORTAL/xero/callback`. It must match `KIT_PUBLIC_URL` + `/xero/callback`, or `KIT_XERO_REDIRECT_URI` if you set that instead.
3. Copy the client ID and generate a client secret. Set them as host secrets: `KIT_XERO_CLIENT_ID` and `KIT_XERO_CLIENT_SECRET`.
4. Set `KIT_XERO_ENABLED=true` and restart.
5. As the owner, open **Settings > Xero** and choose **Connect to Xero**. Approve access to your organisation. The portal asks only for `offline_access accounting.contacts accounting.invoices`.
6. Approved invoices are sent when you choose **Send**, or in bulk with **Send issued invoices to Xero**. Contacts are matched by email, or created if there is no match.

| Variable | Default | Purpose |
| --- | --- | --- |
| `KIT_XERO_ACCOUNT_CODE` | `200` | Revenue account code for each line |
| `KIT_XERO_TAX_TYPE_TAXABLE` / `KIT_XERO_TAX_TYPE_FREE` | empty (Xero default) | For example `OUTPUT` and `EXEMPTOUTPUT` for an Australian organisation |
| `KIT_XERO_INVOICE_STATUS` | `DRAFT` | `DRAFT` lets your bookkeeper check before approving. Use `AUTHORISED` only if you are sure. |

Tokens are encrypted with `KIT_DATA_KEY` and refreshed automatically. **Disconnect** revokes them at Xero.

## 🔐 8. Sign-in with Google, Apple or email, and two-factor for everyone

<table>
  <tr>
    <td align="center"><img src="assets/screenshots/sign-in.webp" alt="Landing page with Apple, Google and email sign-in" width="400"><br><sub>Apple, Google or email</sub></td>
    <td align="center"><img src="assets/screenshots/two-factor-phone.webp" alt="Two-factor setup on a phone" width="240"><br><sub>Two-factor, required</sub></td>
    <td align="center"><img src="assets/screenshots/linked-accounts.webp" alt="Linked accounts" width="400"><br><sub>Linked accounts</sub></td>
  </tr>
</table>



Clients can create an account and sign in with **Google**, **Apple**, or **email and password**. Every account, owner to client, must set up a second step before it can use the portal.

Each provider stays off, and its button stays hidden, until its keys are set. Nothing else changes when you leave them empty.

### Before you start

- Set `KIT_PUBLIC_URL` to the portal's public https address, for example `https://portal.example.com`. Both providers send people back to it.
- Set up email (section 3). Email sign-up, account-link confirmations and the optional email codes are sent through it.
- Serve the portal over https and set `KIT_COOKIE_SECURE=true`. Apple's sign-in needs it.

### Google

1. Open Google Cloud console > **APIs & Services**. Create a project if you have none.
2. **OAuth consent screen**: choose **External**, add your business name, support email and logo. Scopes: `openid`, `email`, `profile` only. Publish the app (Testing mode only lets listed test users in).
3. **Credentials > Create credentials > OAuth client ID**. Type: **Web application**.
   - Authorised JavaScript origin: your `KIT_PUBLIC_URL`
   - Authorised redirect URI: `KIT_PUBLIC_URL` + `/auth/google/callback`
4. Copy the client ID and secret into `KIT_GOOGLE_CLIENT_ID` and `KIT_GOOGLE_CLIENT_SECRET`, then restart.

The portal uses the authorisation-code flow with PKCE, and checks the ID token's signature (Google's published keys), issuer, audience, expiry and a one-time nonce before it trusts anything in it.

### Apple

You need a paid Apple Developer account.

1. **Certificates, Identifiers & Profiles > Identifiers**: create an **App ID** with **Sign in with Apple** turned on (or reuse your app's).
2. Create a **Services ID** (for example `com.yourbusiness.portal.web`). Turn on **Sign in with Apple**, choose **Configure**, and add:
   - Domain: your portal's host, for example `portal.example.com`
   - Return URL: `KIT_PUBLIC_URL` + `/auth/apple/callback`
3. **Keys**: create a key with **Sign in with Apple** ticked, linked to the App ID. Download the `.p8` file (Apple only lets you download it once) and note the **Key ID**.
4. Set:
   - `KIT_APPLE_CLIENT_ID` = the Services ID
   - `KIT_APPLE_TEAM_ID` = your 10-character Team ID (top right of the developer site)
   - `KIT_APPLE_KEY_ID` = the Key ID
   - `KIT_APPLE_PRIVATE_KEY_PATH` = path to the `.p8` file (keep it out of the repository), or `KIT_APPLE_PRIVATE_KEY` with the contents, newlines written as `\n`

The portal signs a short-lived ES256 client secret with the `.p8` key for each sign-in, so there is nothing to renew every six months.

Apple only sends the person's name the very first time they sign in, and they can choose **Hide My Email**, which gives a `@privaterelay.appleid.com` address. The portal saves the name on that first sign-in. For a hidden address it shows a note on the details step with a **use my usual email** option: the client types the address you already have, clicks the link sent there, and the two accounts are joined. To email relay addresses, register your sending domain under **Sign in with Apple for Email Communication** in the Apple developer site.

### Email and password

With `KIT_CLIENT_SIGNUP=true` (the default) and email set up, the sign-in card shows **Create an account**. The account is only created when the person clicks the link in the confirmation email. The answer on screen is the same whether or not the address already has an account. Set `KIT_CLIENT_SIGNUP=false` to stop new sign-ups; people you have added can still sign in.

### Details filled in automatically

On first Google or Apple sign-in the portal fills the name, email, photo and language from the provider. The client checks them on a short **Confirm your details** step (phone is optional). On later sign-ins a field is refreshed from the provider only if the client has not changed it themselves.

### Automatic account linking

- A **verified** Google or Apple email that matches an existing client joins that client automatically, with their bookings, invoices and history.
- If the provider does not vouch for the email, or the matching account is staff, a manager or the owner, nothing is joined until the person clicks a link sent to that address.
- Bookings made as a guest with the same email join the account once the email is confirmed.
- In **Settings > Sign-in and security** clients see their sign-in methods, add Google, Apple or a password, and remove one, except the last one.
- Every link, unlink, merge and refusal is in the audit log.

### Two-factor, required for everyone

After the password or provider step, every account must set up one of:

- an **authenticator app** (scan the QR code, or type the key), or
- a **passkey** (Face ID, Touch ID, Windows Hello, or a security key).

Setting up gives ten one-time **recovery codes**. Only hashes are stored. People can make new ones in Settings.

- **Remember this device** skips the second step on that browser for 30 days (a signed cookie, also checked against the database, removed with **Forget all** under Remembered devices).
- Codes are limited to 5 wrong tries per 15 minutes.
- **Email codes**: off by default. The owner can let clients (never staff) use a code sent by email as a fallback, in **Settings > Sign-in and two-factor** (owner only).
- **Reset**: if someone loses their phone and codes, the owner chooses **Reset two-factor** next to them in the same panel, which also shows which providers are on and who has set up two-factor. They set it up again at their next sign-in. Resets are audited, and nobody can reset their own.

### Demo mode

All demo accounts have two-factor set up with the shared demo authenticator key returned by `GET /api/demo` (add it to any authenticator app), with the demo password. The one-click demo buttons skip both steps; that bypass exists only while `KIT_DEMO=true`, which production refuses.

## 🚀 9. First-run setup guide

<p align="center">
  <img src="assets/screenshots/setup-guide.webp" alt="Setup guide, last step: booking link and QR code" width="720">
</p>



A fresh install asks for the owner account (business type, name, email, password; region and currency are detected from the browser and can be changed). After that, **Setup guide** in the menu walks through seven steps, each saved on its own so you can stop and come back:

1. **Business details:** name, tagline, email, phone, address, website.
2. **Logo and colour:** upload a PNG, JPEG or WebP (shrunk in the browser, 400 KB max; SVG is refused for safety) and pick an accent colour. Both show on the booking page, emails, invoices and the installable app.
3. **Services:** add what people book, with length, price and places.
4. **Opening hours:** shown in the footer and on the booking page.
5. **Payments:** bank details and payment terms for invoices; card payments show here once switched on.
6. **Booking rules:** notice, cancel window, deposits, waitlist.
7. **Go live:** your booking link, a QR code to print or share, and a checklist.

The guide disappears from the menu when you finish it.

## 📱 10. Installable app and offline

The portal is a Progressive Web App. On a phone, **Add to Home Screen** (iPhone) or **Install app** (Android, Chrome, Edge) puts it on the home screen with your name and logo. The app shell is kept on the device, so it opens instantly, and if the connection drops it shows the last copy with a clear "You're offline" note instead of a browser error. Signed-in data and every change always come from the server; nothing private is stored offline.



> [!WARNING]
> Copy `KIT_DATA_KEY` into your password manager when you go live. Backups of private notes cannot be read without it. Never commit `.env` or an Apple `.p8` key.

## 🔐 11. Security built in

- Strict **Content Security Policy** (no inline scripts except the print page's own hashed script), `X-Frame-Options`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, and **HSTS** when `KIT_ENV=production` with an https `KIT_PUBLIC_URL`.
- **Rate limits** per visitor address on sign-in, sign-up, booking, waitlist, guest links, enquiries and code checks (`KIT_RATE_LIMIT_PER_MINUTE`, default 40 per endpoint per minute; 0 turns it off). Sign-in also locks per account after repeated failures.
- Session cookies are `HttpOnly`, `SameSite=Lax` and `Secure` in production; every signed-in change needs a per-session CSRF token.
- Two-factor for every account, passwords hashed with PBKDF2-SHA256, private notes encrypted at rest.
- Dependencies are pinned and checked with `pip-audit` (no known vulnerabilities at release).
- **Embedding the booking page** in your own website: set `KIT_FRAME_ANCESTORS=https://www.yourbusiness.com` (default: no framing).
- **Search engines:** the portal asks not to be indexed. Set `KIT_SEARCH_INDEXING=true` to let your public booking page show in search results (private pages stay excluded).

## ✨ New environment variables (summary)

`KIT_PUBLIC_URL`, `KIT_OUTBOUND_INTERVAL_SECONDS`, `KIT_SMTP_SSL`, `KIT_SMS_PROVIDER`, `KIT_SMS_CHANNEL`, `KIT_SMS_COUNTRY`, `KIT_TWILIO_ACCOUNT_SID`, `KIT_TWILIO_AUTH_TOKEN`, `KIT_TWILIO_FROM`, `KIT_SMS_WEBHOOK_URL`, `KIT_SMS_WEBHOOK_SECRET`, `KIT_XERO_REDIRECT_URI`, `KIT_XERO_ACCOUNT_CODE`, `KIT_XERO_TAX_TYPE_TAXABLE`, `KIT_XERO_TAX_TYPE_FREE`, `KIT_XERO_INVOICE_STATUS`, `KIT_GOOGLE_CLIENT_ID`, `KIT_GOOGLE_CLIENT_SECRET`, `KIT_APPLE_CLIENT_ID`, `KIT_APPLE_TEAM_ID`, `KIT_APPLE_KEY_ID`, `KIT_APPLE_PRIVATE_KEY_PATH` (or `KIT_APPLE_PRIVATE_KEY`), `KIT_CLIENT_SIGNUP`, `KIT_WEBAUTHN_RP_ID`, `KIT_RATE_LIMIT_PER_MINUTE`, `KIT_FRAME_ANCESTORS`, `KIT_SEARCH_INDEXING`, `KIT_BACKUP_DIR`, `KIT_BACKUP_KEEP`, `KIT_DOMAIN`, `KIT_ACME_EMAIL`. All of them are in `.env.example`.


---

<p align="center">
  <a href="../README.md">Home</a> ·
  <a href="README.md">Docs</a> ·
  <a href="SETUP.md">Setup</a> ·
  <a href="../SECURITY.md">Security</a> ·
  <a href="../launch/README.md">Launch pack</a> ·
  <a href="../LICENSE">Licence</a>
</p>

### Validate a production Docker configuration

With the production .env in place, run `./scripts/preflight-check.sh book.example.com`.
The check reads the resolved Compose settings for both portal and backup, including the
session secret, encryption key, demo flag and secure-cookie setting. It also checks Docker
Compose availability, disk space and write access. The go-live command runs this check
before starting containers. A standalone preflight does not start services.
