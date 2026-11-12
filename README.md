# Service portal kit

A self-hosted back office for a service business: client accounts, staff, and an owner or manager. It covers enquiries, bookings, a waitlist, rosters, clock-in, attendance, private notes, session logs, notices, messages, invoices, and an audit trail.

The words on the screen are configurable, so the same portal can run a studio, a tutoring service, a clinic, a fitness timetable, or a general appointment book.

This folder is the whole product. It does not need any other directory in a parent checkout.

## Screenshots

Pictures are not included yet. See [docs/screenshots/README.md](docs/screenshots/README.md) for the five shots to add before a sales page:

- sign-in
- family portal
- staff portal
- owner portal
- phone width

## Features

- Family, staff, manager, and owner sign-in. The client-facing role is labelled from config.
- Session cookies store a hash server-side. Changes need a CSRF token. Roles and record checks stay in place.
- Owner and manager accounts must turn on an authenticator and cannot turn it off.
- Public enquiries land in a staff inbox.
- Booking requests stay unconfirmed until staff or management confirm them. A full time goes on a waitlist, and a client can ask to rebook.
- Rosters are drafted, then published. Staff clock themselves in and out.
- Attendance writes a session log for that date.
- Private notes are encrypted at rest. Client accounts do not receive them.
- In-app notices publish immediately. Email notices stay held until a manager approves them, and this kit does not send mail by itself.
- Invoices are drafted, approved, and only then sent.
- Xero is off unless you enable it. The portal still drafts, approves, and issues invoices with no accounting provider.
- Public self-booking into open times, with an owner-set cancel window and a cancellation / no-show policy. A full time is refused. Standing confirmed places still hold a seat every week.
- Booking confirmations and reminders are queued. Email is sent only when SMTP is configured. SMS stays queued until a provider is attached.
- Session packs and memberships. Attendance spends one credit, the balance shows in the client portal, and a low balance is flagged.
- Intake forms and waivers, with a field pack for each business type. When a form is required, a client account completes it before the first portal booking.
- Optional deposits and payment links. Off by default. Use a Stripe Payment Link or a plain pay-by-bank link. Card numbers are rejected and never stored.
- Languages: English, Spanish, French, German, Brazilian Portuguese and simplified Chinese. A signed-in language choice wins over the browser, which wins over the business default. Wording packs follow the active language.
- Health and audit for the owner and manager.
- A first-run wizard when the database has no accounts, plus one-click demo sign-in while demo mode is on. Demo mode refuses to run in production.

## Quick start

```sh
python -m pip install -r requirements.txt
./scripts/run-local.sh
```

Open http://127.0.0.1:8000 . With demo mode on, the sign-in page has one-click buttons for the fictional owner, staff, and client accounts. The database is filled the first time it is empty.

| Role | Email | Authenticator |
| --- | --- | --- |
| Owner | rowan.blake@example.test | Required for password sign-in. One-click demo skips that prompt. |
| Manager | quinn.adeyemi@example.test | Required for password sign-in. Same demo authenticator secret as the owner. |
| Staff | jordan.hale@example.test | Not required |
| Client | priya.shah@example.test | Not required |

The shared demo password is `DemoPortal!26`. It is also returned by `GET /api/demo`, which exists only while demo mode is on. These accounts are fiction.

To seed without starting the server:

```sh
python scripts/seed_demo.py
```

The script does nothing if any account already exists, and it refuses `KIT_ENV=production`.

## Configuration

Copy `config.example.json` to `config.json` and copy `.env.example` to `.env`. Point `KIT_CONFIG` at your JSON file.

The JSON file sets:

- business name, tagline, and logo path
- colours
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

Production will not start with demo mode, a short secret, or a placeholder secret.

## Xero

Leave `KIT_XERO_ENABLED=false`. Invoices still move from draft, to approved, to issued inside the portal. Nothing is sent to Xero.

Turn it on only after you have the buyer's Xero app credentials. Sending is a separate step from approval: `POST /api/invoices/{id}/send` returns an error until the invoice is approved. The kit does not call Xero's network API by itself. Attach a transport on `app.state.xero` that accepts the approved invoice and the family contact and returns `{"provider_id": "..."}`. That keeps the provider replaceable and keeps unapproved invoices out of the accounting system.

If Xero is enabled but no transport or credentials are attached, send is refused and the local invoice stays approved.

## Booking, mail, credits, intake and payments

Open times come from active services. Each upcoming date shows the seats left after confirmed term places and dated bookings. The public page can book a free seat. A client who already has an account can book the same times after sign-in. The owner sets the cancel window in hours, the reminder lead time, and the cancellation and no-show text under Settings. Clients can cancel until that window closes. Staff can cancel later, mark the visit attended, or record a no-show.

Creating a booking queues a confirmation and a reminder. `POST /api/outbound/process` sends email that is due when `KIT_SMTP_HOST` and `KIT_SMTP_FROM` are set. Otherwise the rows stay `queued` and the response says nothing was sent. SMS rows use the same queue. Attach `app.state.sms_transport` to a callable `(phone, body)` when an SMS provider is ready. Until then those rows stay queued.

Packs and memberships are a balance of sessions. Recording one does not require a payment. If you pass an amount, the portal also drafts an invoice. Marking someone present or late spends one credit from the oldest active pack. Changing that mark to absent or excused puts the credit back. The client portal shows the balance and a low-balance warning.

The first-run wizard installs an intake form for the chosen business type and requires it before that account's first portal booking. Owners can change the fields, the waiver text, and whether it is required. Answers are encrypted at rest, same as private notes. Public booking by someone who does not yet have an account is not blocked by that form.

Payments stay off until `KIT_PAYMENTS_ENABLED=true`. Stripe mode stores only the Payment Link URL you created in Stripe. Link mode stores an https address and a pay-by-bank note. A deposit on a booking is copied from the booking settings only while payments are on. The portal rejects values that look like card numbers.

## Languages

Catalogs live in `static/i18n/`. English (`en.json`) is the source. Spanish, French, German, Brazilian Portuguese (`pt.json`) and simplified Chinese (`zh-Hans.json`) are machine translations. Review them before a sale. Each file has `"review": "machine"` except English, which is `"review": "source"`.

Add a language by copying `en.json`, translating every key, and adding the code to `LOCALES` in `app/i18n.py` and `ALIASES` in both `app/i18n.py` and `static/i18n.js`. `python scripts/check_i18n.py` fails if a catalog is missing a key, has an extra key, or if the code calls a key that is not in English.

The active language is chosen in this order: the language saved on the account, the language chosen in the header (stored in the `portal_locale` cookie), the browser `Accept-Language` header, then the business default. Setup and Settings store the business locale, country, currency, time zone, week start, date style and tax label. Times are stored in UTC and shown in the business time zone, or in a personal time zone when the account has one. Wording packs (client, service, appointment and the other business types) are translated in every catalog.

The layout uses logical CSS properties so a future right-to-left language can be added without flipping every rule by hand. No right-to-left language is included yet.

## Deploy

Local container:

```sh
./scripts/deploy.sh local
```

That is `docker compose up --build`. The compose file turns demo mode on and stores SQLite in a volume. For a shared host, set `KIT_ENV=production`, `KIT_DEMO=false`, a real `KIT_SESSION_SECRET`, and a PostgreSQL URL. Do not leave the demo password reachable.

Fly.io example: edit the app name in `fly.toml`, set the secrets in Fly, then `./scripts/deploy.sh fly`.

Render example: use `render.yaml` and `./scripts/deploy.sh render`. The command prints the dashboard step. Secrets stay in the host, not in git.

`GET /api/health` is the health check. It reports database type and whether Xero is enabled. It does not return secrets or customer records.

## Upgrading

1. Back up `data/portal.db` or the PostgreSQL database.
2. Keep `config.json` and `.env`. Replace the application files.
3. Start the app again. New tables are created with `CREATE TABLE IF NOT EXISTS`. Existing rows are left in place.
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
KIT_TEST_POSTGRES_URL=postgresql://kit:password@127.0.0.1:5432/kit python -m pytest tests/test_postgres.py -q
```

## Split this folder into its own repository

From the parent checkout:

```sh
git subtree split --prefix=staff-portal-kit -b lesson-portal-export
```

Or copy this directory somewhere new and run `git init` there.

The workflow that belongs to the product is `.github/workflows/quality.yml` inside this folder. A parent checkout may also have a workflow that runs the same commands so the folder is tested before it is split. That parent file is not part of this product and is not required after the split.

After the split, the new repository root is this folder. Install, configure, and deploy as above.

## Still to decide

- Replace `LICENSE` before any sale or public distribution. It is a placeholder on purpose. It is not a commercial licence and not an open-source licence.
- Add the screenshots listed in `docs/screenshots/README.md`.
- Approved email notices still wait for a mail provider of their own. Booking mail uses the SMTP settings above and stays queued when those settings are empty.
- Add field encryption only if you replace the included note encryption. Private notes and authenticator secrets are encrypted at rest with `KIT_DATA_KEY` (or a key file in local demo). Back up that key with the database. Changing it makes existing notes unreadable.
- Connect the Xero transport with the buyer's own app, or leave the integration off.
