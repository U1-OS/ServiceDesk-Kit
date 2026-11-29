# Setup: money, messages, Xero and your data

This page covers the features added for running the whole business from the portal: tax invoices, payments, automatic reminders, the optional Xero link, data export and calendar feeds. The basic install is in the main README.

## 1. Tax invoices (GST, VAT and others)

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

## 2. Payments, deposits, refunds and fees

- **Record payment** on an invoice: cash, bank transfer, card (in person), payment link or other. Each payment gets a receipt number (`RCT-00001`…) and a printable receipt.
- Part payments are allowed. A payment larger than the balance is refused. Refunds cannot be larger than what was paid. Voiding a payment puts the balance back.
- The status pills read **Unpaid**, **Part paid**, **Paid** and **Overdue**. Overdue means past the due date with money still owing.
- **Deposits** are recorded on a booking and count towards that booking's invoice, including a no-show or late-cancel fee.
- **No-show and late-cancel fees.** Set default amounts in Settings. After a booking is marked as a no-show (or cancelled), use **Fee** to draft a fee invoice. Any deposit already paid is taken off it.
- **Overdue reminders.** Optional and off by default. When on, a client with an overdue invoice gets at most one email reminder per week.
- The owner home shows money owed to you, overdue amounts and money received this month. Clients see what they owe on their home page and under **Invoices**.

Card numbers are never stored. A value that looks like a card number is refused.

## 3. Reminders that really send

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

## 4. Review requests

Add your Google (or other) review link under **Settings > Review requests**. The link must start with `https://`. When a visit is marked attended, the client gets one friendly message after the delay you choose. Each booking only ever sends one.

## 5. Clients reschedule themselves, plus calendar feeds

- Signed-in clients can move their own booking to another open time from the portal until your cancel window closes. After that they are asked to contact you. Guests who booked without an account can do the same with their booking code through `POST /api/public/bookings/reschedule` (the same code used by `POST /api/public/bookings/cancel`). That endpoint has no public form yet.
- Each booking has an **Add to calendar** (.ics) download.
- **Calendar feed:** owners, staff and clients can make a private subscription link (`/calendar/<token>.ics`) for Google Calendar, Apple Calendar or Outlook. Making a new link switches the old one off.

## 6. Your data: export any time

**Settings > Your data** (owner only):

- **CSV zip:** one CSV per table, plus a README and a manifest. Private notes and intake answers are decrypted for you. Passwords, authenticator secrets, sign-in sessions and Xero tokens are never included.
- **Database file:** a consistent SQLite copy made with SQLite's backup API. Private notes stay encrypted with `KIT_DATA_KEY`, so keep that key with the file. If you run PostgreSQL, use `pg_dump` for a full copy.

## 7. Xero (optional)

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

## New environment variables (summary)

`KIT_PUBLIC_URL`, `KIT_OUTBOUND_INTERVAL_SECONDS`, `KIT_SMTP_SSL`, `KIT_SMS_PROVIDER`, `KIT_SMS_CHANNEL`, `KIT_SMS_COUNTRY`, `KIT_TWILIO_ACCOUNT_SID`, `KIT_TWILIO_AUTH_TOKEN`, `KIT_TWILIO_FROM`, `KIT_SMS_WEBHOOK_URL`, `KIT_SMS_WEBHOOK_SECRET`, `KIT_XERO_REDIRECT_URI`, `KIT_XERO_ACCOUNT_CODE`, `KIT_XERO_TAX_TYPE_TAXABLE`, `KIT_XERO_TAX_TYPE_FREE`, `KIT_XERO_INVOICE_STATUS`. All of them are in `.env.example`.
