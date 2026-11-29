# Service portal kit

A self-hosted back office for a service business: client accounts, staff, and an owner or manager. It covers enquiries, bookings, a waitlist, rosters, clock-in, attendance, private notes, session logs, notices, messages, invoices, and an audit trail.

The words on the screen are configurable, so the same portal can run a studio, a tutoring service, a clinic, a fitness timetable, or a general appointment book.

This folder is the whole product. It does not need any other directory in a parent checkout.

## Screenshots

Fictional demo pictures are in [docs/screenshots/](docs/screenshots/README.md): sign-in, client, staff and owner homes, phone width, Spanish and Chinese, plus the tax invoice, invoices and payments, and the settings for your data.

## Go live in one command

On any small Linux server with Docker (a $5–6/month VPS is plenty), point your domain's DNS at it, then:

```sh
./scripts/go-live.sh book.yourbusiness.com you@yourbusiness.com
```

That writes `.env` with fresh random secrets, starts the portal behind automatic HTTPS (Caddy and Let's Encrypt), and turns on nightly backups. Open your domain, create the owner account, and the **setup guide** walks you through logo, services, hours and payments. Copy `KIT_DATA_KEY` from `.env` into your password manager. Details: [docs/SETUP.md](docs/SETUP.md).

## Features

- **Guests manage their own bookings** from a link in the confirmation email: move or cancel inside your policy window, no account needed.
- **A waitlist that fills itself:** when a seat frees up, the next person gets a timed claim link by email or text, and the seat is held for them.
- **First-run setup guide:** business details, logo and colour, services, opening hours, payments, booking rules, and a go-live page with your booking link and QR code.
- **Installable app** on phones and desktops, with an offline shell.
- **Security headers and a strict CSP, rate limits, pinned and audited dependencies, automatic backups** with one-command restore.

- Family, staff, manager, and owner sign-in. The client-facing role is labelled from config.
- Session cookies store a hash server-side. Changes need a CSRF token. Roles and record checks stay in place.
- Owner and manager accounts must turn on an authenticator and cannot turn it off.
- Public enquiries land in a staff inbox.
- Booking requests stay unconfirmed until staff or management confirm them. A full time goes on a waitlist, and a client can ask to rebook.
- Rosters are drafted, then published. Staff clock themselves in and out.
- Attendance writes a session log for that date.
- Private notes are encrypted at rest. Client accounts do not receive them.
- In-app notices publish immediately. Email notices stay held until a manager approves them.
- Invoices are drafted, approved, and only then sent.
- Australian tax invoices: "Tax invoice" heading, an ABN checked against the ATO check digit, GST per line, "Total price includes GST", and invoice numbers with no gaps. GST/VAT presets for 13 countries. Print or save any invoice or receipt as PDF.
- Payments: record cash, bank, card or link payments, part payments, refunds and voids, with numbered receipts. Unpaid, part paid, paid and overdue status, an optional weekly overdue reminder, and money owed or received on the owner home.
- Deposits count toward no-show and late-cancel fee invoices.
- Reminders really send: SMTP email plus Twilio SMS/WhatsApp or any webhook, from a built-in background sender. With nothing configured, messages wait safely in the queue. The owner can see a delivery status panel and send a test.
- Your data, any time: a one-click CSV zip of everything (secrets left out), or a SQLite database copy.
- Optional Xero sync over OAuth 2.0: contacts matched by email, invoices pushed as drafts with the right GST treatment, and tokens encrypted and refreshed.
- Clients reschedule their own bookings within your window, add them to their calendar, or subscribe to a private calendar feed. After a visit, a review request goes out once.
- Xero is off unless you enable it. The portal still drafts, approves, and issues invoices with no accounting provider.
- Public self-booking into open times, with an owner-set cancel window and a cancellation / no-show policy. A full time is refused. Standing confirmed places still hold a seat every week.
- Session packs and memberships. Attendance spends one credit, the balance shows in the client portal, and a low balance is flagged.
- Intake forms and waivers, with a field pack for each business type. When a form is required, a client account completes it before the first portal booking.
- Optional deposits and payment links. Off by default. Use a Stripe Payment Link or a plain pay-by-bank link. Card numbers are rejected and never stored.
- Languages: English, Spanish, French, German, Brazilian Portuguese and simplified Chinese. A signed-in language choice wins over the browser, which wins over the business default. Wording packs follow the active language.
- Health and audit for the owner and manager.
- **Brand kit** (Business → Brand kit in the sidebar): light and dark logos (SVG cleaned for safety, or PNG), an optional app icon, brand colours with automatic readable contrast, legal name, ABN, address, contact, footer and email signature, three invoice layouts and a live preview. One source of truth (`app/brandkit/core.py`) puts it on invoices, receipts, credit notes, statements, quotes, waiver certificates, gift vouchers, every email, the portal header, the favicon, the install-as-app icon and the share card.
- **Profile photos** for clients, staff and owners: crop and zoom in the browser, re-encoded on the server to a small WebP plus JPEG with location and camera details removed, initials when there is no photo, and the Google sign-in picture copied once. Clients never see other clients' photos.
- **Books:** scheduled payment reminders (up to five steps before, on and after the due date), customer statements (outstanding and activity, one client or everyone), expenses with receipt photos and GST credits, a GST/BAS helper (G1, 1A, 1B) with profit and loss, and bank CSV import with suggested matches, auto-match and undo.
- A first-run wizard when the database has no accounts, plus one-click demo sign-in while demo mode is on. Demo mode refuses to run in production.

## Quick start

```sh
python -m pip install -r requirements.txt
./scripts/run-local.sh
```

Open http://127.0.0.1:8000 . With demo mode on, the sign-in page has one-click buttons for the fictional owner, staff, and client accounts. The database is filled the first time it is empty.

| Role | Email | Authenticator |
| --- | --- | --- |
| Owner | rowan.blake@example.test | Required |
| Manager | quinn.adeyemi@example.test | Required |
| Staff | jordan.hale@example.test | Required |
| Client | priya.shah@example.test | Required |

Two-factor is mandatory for every account. The shared demo password is `DemoPortal!26`, and every demo account uses the same demo authenticator key. Both are returned by `GET /api/demo`, which exists only while demo mode is on. The one-click demo buttons skip sign-in and two-factor (demo mode only). These accounts are fiction.

Clients can also sign up and sign in with Google, Apple, or email and password. See [docs/SETUP.md](docs/SETUP.md#8-sign-in-with-google-apple-or-email-and-two-factor-for-everyone).

To seed without starting the server:

```sh
python scripts/seed_demo.py
```

The script does nothing if any account already exists, and it refuses `KIT_ENV=production`.

## Look and feel

The portal ships dark-first with a full light mode (the sun / moon button, remembered per device).

- **Public page:** a landing hero with a large headline, a glowing orb and grid floor that follow the pointer slightly, a decorative live preview of the dashboard, and a frosted sign-in card (floating labels, show password, the authenticator code tucked behind a link). In demo mode a Try the demo button opens a dialog with the three roles.
- **Booking:** three steps (time, details, confirm). Pick a day on a scrollable strip, pick a time chip, then confirm. On phones the summary becomes a sticky confirm bar, and a booked time ends with a check mark and a small confetti burst.
- **Dashboard:** a bento layout with a large 12-week received chart, KPI tiles, an Up next timeline with who is booked, and shortcuts. The sidebar is grouped into sections and can collapse to icons. The top bar has Cmd/Ctrl+K search, a notification bell for things that need attention, and an account menu. On phones the main pages sit on a floating tab bar; everything else is under More.

- Everything is plain CSS and JavaScript: `static/theme.css` (tokens and components), `static/kit.css` (layout), `static/ui.js` (icons, charts, the quick-jump menu). No framework and no CDN.
- Fonts are bundled in `static/fonts/` (Inter and Space Grotesk, SIL Open Font Licence, licence files alongside), subset to Latin and served with `font-display: swap`. Chinese text uses the system font.
- Motion is short (150-250 ms) and decorative. With `prefers-reduced-motion` it is switched off, including the confetti and the pointer parallax. Printed invoices and receipts stay white.

## Configuration

Copy `config.example.json` to `config.json` and copy `.env.example` to `.env`. Point `KIT_CONFIG` at your JSON file.

The JSON file sets:

- business name, tagline, and logo path
- colours: `blue` is the signature (buttons, active nav, charts) and `gold` is the glow accent; `navy`, `ink` and `paper` tune the header and light mode. The defaults are electric violet `#6d4aff` and cyan `#22d3ee`.
- contact email, phone, and address
- currency and timezone
- labels: client, service, and appointment words (`Client` / `Service` / `Appointment` by default). The first-run wizard can switch these to a tutoring, music, fitness, clinic, or dance pack.

Environment variables override the file for secrets and switches:

| Variable | Purpose |
| --- | --- |
| `KIT_ENV` | `development` or `production` |
| `KIT_DEMO` | `true` seeds fiction and shows the demo banner. Refused in production. |
| `KIT_SESSION_SECRET` | Required in production. At least 32 characters. Never commit it. |
| `KIT_SQLITE_PATH` | SQLite file. Default `data/portal.db`. |
| `KIT_DATABASE_URL` or `DATABASE_URL` | PostgreSQL URL. When set, SQLite is not used. |
| `KIT_XERO_ENABLED` | `false` by default. |
| `KIT_XERO_CLIENT_ID` / `KIT_XERO_CLIENT_SECRET` | Buyer credentials. Leave empty until Xero is wanted. |
| `KIT_SMTP_HOST` / `KIT_SMTP_PORT` / `KIT_SMTP_FROM` | Leave the host empty to keep mail queued. Nothing is sent until a host and from address are set. |
| `KIT_SMTP_USERNAME` / `KIT_SMTP_PASSWORD` / `KIT_SMTP_TLS` | Optional SMTP login. `KIT_SMTP_TLS` defaults to true. |
| `KIT_PAYMENTS_ENABLED` | `false` by default. Bookings and invoices work with no payment step. |
| `KIT_PAYMENT_MODE` | `off`, `stripe`, or `link`. |
| `KIT_STRIPE_PAYMENT_LINK` | An https Payment Link created in Stripe. The portal does not call Stripe and does not take card details. |
| `KIT_PAYMENT_LINK` / `KIT_PAYMENT_INSTRUCTIONS` | Plain https link and a pay-by-bank note, used when mode is `link`. |
| `KIT_COOKIE_SECURE` | Set `true` behind HTTPS. |
| `KIT_DEFAULT_LOCALE` | Fallback language before setup saves one. `en`, `es`, `fr`, `de`, `pt` (Brazilian Portuguese) or `zh-Hans`. |
| `KIT_BUSINESS_NAME`, `KIT_CURRENCY`, `KIT_TIMEZONE` | Optional overrides. |
| `KIT_PUBLIC_URL`, `KIT_OUTBOUND_INTERVAL_SECONDS`, `KIT_SMTP_SSL`, `KIT_SMS_*`, `KIT_TWILIO_*`, `KIT_XERO_REDIRECT_URI`, `KIT_XERO_ACCOUNT_CODE`, `KIT_XERO_TAX_TYPE_*`, `KIT_XERO_INVOICE_STATUS` | Messaging, SMS/WhatsApp and Xero. See [docs/SETUP.md](docs/SETUP.md). |

Production will not start with demo mode, a short secret, or a placeholder secret.

## Xero

Off by default (`KIT_XERO_ENABLED=false`). Invoices still move from draft, to approved, to issued, and payments are tracked inside the portal. Nothing is sent to Xero.

To turn it on, create a Xero web app, set `KIT_XERO_CLIENT_ID`, `KIT_XERO_CLIENT_SECRET` and `KIT_PUBLIC_URL`, then choose **Connect to Xero** under Settings as the owner. Approved invoices are pushed as drafts. Step-by-step instructions are in [docs/SETUP.md](docs/SETUP.md#7-xero-optional). A custom transport on `app.state.xero` still works for other accounting tools.

## Booking, mail, credits, intake and payments

Open times come from active services. Each upcoming date shows the seats left after confirmed term places and dated bookings. The public page can book a free seat. A client who already has an account can book the same times after sign-in. The owner sets the cancel window in hours, the reminder lead time, and the cancellation and no-show text under Settings. Clients can cancel until that window closes. Staff can cancel later, mark the visit attended, or record a no-show.

Creating a booking queues a confirmation and a reminder. A background sender delivers due email every `KIT_OUTBOUND_INTERVAL_SECONDS` once `KIT_SMTP_HOST` and `KIT_SMTP_FROM` are set, and texts once `KIT_SMS_PROVIDER` is `twilio` or `webhook`. `POST /api/outbound/process` does the same on demand. With nothing configured, the rows stay `queued`. See [docs/SETUP.md](docs/SETUP.md#3-reminders-that-really-send).

Packs and memberships are a balance of sessions. Recording one does not require a payment. If you pass an amount, the portal also drafts an invoice. Marking someone present or late spends one credit from the oldest active pack. Changing that mark to absent or excused puts the credit back. The client portal shows the balance and a low-balance warning.

The first-run wizard installs an intake form for the chosen business type and requires it before that account's first portal booking. Owners can change the fields, the waiver text, and whether it is required. Answers are encrypted at rest, same as private notes. Public booking by someone who does not yet have an account is not blocked by that form.

Payments stay off until `KIT_PAYMENTS_ENABLED=true`. Stripe mode stores only the Payment Link URL you created in Stripe. Link mode stores an https address and a pay-by-bank note. A deposit on a booking is copied from the booking settings only while payments are on. The portal rejects values that look like card numbers.

## Languages

Catalogs live in `static/i18n/`. English (`en.json`) is the source. Spanish, French, German, Brazilian Portuguese (`pt.json`) and simplified Chinese (`zh-Hans.json`) are machine translations. Review them before a sale. Each file has `"review": "machine"` except English, which is `"review": "source"`.

Add a language by copying `en.json`, translating every key, and adding the code to `LOCALES` in `app/i18n.py` and `ALIASES` in both `app/i18n.py` and `static/i18n.js`. `python scripts/check_i18n.py` fails if a catalog is missing a key, has an extra key, or if the code calls a key that is not in English.

The active language is chosen in this order: the language saved on the account, the language chosen in the header (stored in the `portal_locale` cookie), the browser `Accept-Language` header, then the business default. Setup and Settings store the business locale, country, currency, time zone, week start, date style and tax label. Times are stored in UTC and shown in the business time zone, or in a personal time zone when the account has one. Wording packs (client, service, appointment and the other business types) are translated in every catalog.

The layout uses logical CSS properties so a future right-to-left language can be added without flipping every rule by hand. No right-to-left language is included yet.

## Deploy

Your own server, with HTTPS and backups (recommended):

```sh
./scripts/deploy.sh production book.yourbusiness.com you@yourbusiness.com
```

Same as `./scripts/go-live.sh` above. It uses `docker-compose.prod.yml`: the portal (production mode, SQLite in a volume, non-root, health-checked), Caddy for HTTPS, and a backup container. Re-run it after an upgrade; your `.env` and data are kept.

Local demo container:

```sh
./scripts/deploy.sh local
```

That is `docker compose up --build`. The compose file turns demo mode on and stores SQLite in a volume. Do not expose it publicly; the demo password is published.

Fly.io example: edit the app name in `fly.toml`, set the secrets in Fly, then `./scripts/deploy.sh fly`.

Render example: use `render.yaml` and `./scripts/deploy.sh render`. The command prints the dashboard step. Secrets stay in the host, not in git.

`GET /api/health` is the health check. It reports database type, whether Xero is enabled and whether texts are configured. It does not return secrets or customer records.

## Upgrading

1. Back up: `python -m app.backup` (or `docker compose -f docker-compose.prod.yml exec backup python -m app.backup`).
2. Keep `config.json` and `.env`. Replace the application files.
3. Start the app again. New tables are created with `CREATE TABLE IF NOT EXISTS`, and new columns are added in place (schema version 5). Existing rows are left in place.
4. There is no destructive migration. Read the new README before you start.

## Tests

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

## Split this folder into its own repository

From the parent checkout:

```sh
git subtree split --prefix=staff-portal-kit -b service-portal-export
```

Or copy this directory somewhere new and run `git init` there.

The workflow that belongs to the product is `.github/workflows/quality.yml` inside this folder. A parent checkout may also have a workflow that runs the same commands so the folder is tested before it is split. That parent file is not part of this product and is not required after the split.

After the split, the new repository root is this folder. Install, configure, and deploy as above.

## Still to decide

- `LICENSE` is a draft single-business licence. It needs the owner's approval before any sale.
- Approved email notices still wait for a mail provider of their own. Booking mail uses the SMTP settings above and stays queued when those settings are empty.
- Add field encryption only if you replace the included note encryption. Private notes and authenticator secrets are encrypted at rest with `KIT_DATA_KEY` (or a key file in local demo). Back up that key with the database. Changing it makes existing notes unreadable.
