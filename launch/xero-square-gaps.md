<p align="center">
  <img src="../docs/assets/header.webp" alt="ServiceDesk Kit" width="1200">
</p>

# 📊 Gaps against Xero, Square and other small-business tools

**Request:** t61u. **Branch:** `brand-kit`. **Date:** 29 Nov 2026.

> **Branch status.** This note was originally written on the `brand-kit` branch; that work has since merged into `main` via [PR #17](https://github.com/U1-OS/ServiceDesk-Kit/pull/17). The comparison table on the public README and product site only claims features that are already in `main`.

## Scope and method

This compares the portal with seven tools that sole traders and small studios use day to day: Xero, Square (Invoices, Appointments and Online), Fresha, Vagaro, Jobber, Zoho Invoice and QuickBooks.

I left out anything already shipped or open in another PR:

- PRs #11 to #14: polish-pass, social-sign-in, customer-demand and perfection-pass.
- The hosted-saas branch.

That rules out these as "gaps", because they already exist:

- Quotes with optional extras.
- Waivers.
- Gift vouchers and promo codes.
- Repeat billing.
- Stripe card payments.
- Reports.
- Social sign-in.
- Multi-tenant hosting.

Scoring: **demand × fit ÷ effort**.

- **Demand** is how often reviewers and help-centre threads raise it, and whether rivals charge extra for it.
- **Fit** is how much a solo business owner gets from it inside this portal.

## Ranked gaps

| # | Gap | Who has it | Demand signal | Effort | Status |
|---|-----|-----------|---------------|--------|--------|
| 1 | **Branding on every document, email and icon.** Logo, colours, legal footer and email signature, applied automatically. | Xero (branding themes), Square (logo and colour on invoices, booking site), Zoho, QuickBooks | Square and Xero both put branding first in invoice setup. Owners re-type their details in every tool. | M | **Built.** Brand kit plus one source of truth. |
| 2 | **Profile photos** for clients, staff and owners | Square (staff photos on the booking site), Fresha, Vagaro | Square customers can't upload a photo (help 6439). Staff photos are how clients recognise who they're booking with. | S–M | **Built.** Upload and crop, initials fallback, Google picture import. |
| 3 | **Scheduled payment reminders**, before, on and after the due date | Xero (up to 5 stages), Square (up to 5), Zoho, QuickBooks | The most-cited reason owners pay for Xero or Square. The portal had a single weekly overdue chase. | S | **Built.** Up to 5 stages, latest-only, stops on payment, per-invoice pause. |
| 4 | **Expenses with receipt photos** and GST credits | Xero (with Hubdoc), MYOB Solo, QuickBooks, Zoho | Sole traders pay A$99/yr to A$37/mo mainly for this (MYOB Solo, Xero Ignite). | M | **Built.** Camera upload, receipts stripped of metadata, 1/11 GST, CSV. |
| 5 | **GST/BAS helper (G1, 1A, 1B) and profit and loss** | Xero, MYOB, QuickBooks, Summed, LedgerSnap | The ATO Simpler BAS only needs G1, 1A and 1B. Standalone apps charge about $9/mo for just this. | S | **Built.** Accrual or cash basis, quarter or financial-year presets, CSV. |
| 6 | **Customer statements** (outstanding and activity) | Xero (manual, one client at a time), Zoho, QuickBooks | Xero users ask for bulk and automatic statements. Square has none. | S | **Built.** Ageing buckets, branded print, email one client or all. |
| 7 | **Bank CSV import and reconciliation** | Xero (bank feeds and CSV), QuickBooks, MYOB | 57% of Xero reviewers praise reconciliation (TrustRadius). CSV import is a common pain point (r/xero). | M | **Built.** Multi-format parser, dedupe, suggestions, auto-match, undo. |
| 8 | **Invoice layouts and themes** | Square (original, modern, classic), Xero themes | Owners want invoices that match their brand. | S | **Built.** Modern, classic and bold, in the brand kit. |
| 9 | Products and inventory items on invoices | Square, Zoho, QuickBooks | Medium for service businesses | M | Deferred |
| 10 | Multi-currency invoices | Xero (Established plan), Zoho | Low for local service businesses | L | Deferred |
| 11 | Live bank feeds (no CSV) | Xero, QuickBooks, MYOB | High, but needs CDR accreditation or an aggregator such as Basiq | L | Deferred |
| 12 | Late fees and interest | Square, QuickBooks, Zoho | Low to medium. Australian consumer law limits how they can be applied. | S | Deferred |
| 13 | Payroll and Single Touch Payroll | Xero, MYOB, QuickBooks | Medium, but regulated and an L effort | L | Deferred |
| 14 | Mileage log | QuickBooks, Xero (Ignite add-on), Driversnote | Low to medium | S | Deferred |
| 15 | AI receipt OCR (auto-fill supplier and amount) | Xero/Hubdoc, Dext, QuickBooks | Medium | M | Deferred |
| 16 | Purchase orders and supplier bills | Xero, QuickBooks, Zoho | Low for sole traders | M | Deferred |

## Why the deferred gaps waited

- **Live bank feeds:** Australia's Consumer Data Right requires accreditation or a paid aggregator. CSV import covers the same reconciliation workflow without that. Feeds can plug into the same `bank_lines` table later.
- **Payroll and STP:** Regulated reporting, and most solo businesses have no employees. Better handled through an integration.
- **Multi-currency:** Needs live exchange rates and realised gain/loss accounting. Almost no demand from local service businesses.
- **Late fees:** Consumer-law rules and a reputational risk. Reminders get most of the benefit without the friction.
- **Products, OCR, mileage and purchase orders:** Useful, but each sits below the six built gaps on demand ÷ effort. They are good candidates for the next PR.

## What was built (summary)

1. **Brand kit:**
   - Light and dark logos; SVGs sanitised, with a PNG twin for email.
   - An optional app icon.
   - Brand colours with automatic accessible contrast (WCAG 4.5:1).
   - Legal name, ABN, address, contact details, footer and email signature.
   - Three invoice layouts.
   - A live preview of the invoice, email, portal and share card.
2. **Applied everywhere from one source** (`app/brandkit/core.py`):
   - Invoices, receipts, credit notes, statements, quotes, waiver certificates and gift vouchers.
   - Every HTML and plain-text email.
   - The portal header (dark-theme logo), booking and sign-in pages.
   - The favicon, apple-touch icon, PWA manifest and maskable icon, theme colour, and the Open Graph and Twitter share image.
3. **Profile photos:**
   - In-browser crop and zoom.
   - The server re-encodes each photo to a 256 px WebP plus a JPEG fallback, removing EXIF and GPS data.
   - Size, type and decompression-bomb limits.
   - Photos are stored in the database: no file paths, and one backup.
   - Initials and colour fallback.
   - Google sign-in pictures are copied once (Google host only, no redirects, 2 MB cap). Apple sends no picture.
   - Shown in the header, account menu, invoices, refunds, bookings, messages, roster and statements.
   - Family users can't see other clients' photos.
4. **Books:**
   - Getting paid: reminders and statements.
   - Expenses.
   - Bank import and matching.
   - Tax and profit.
   - A client "My statement" page.

## Sources

**Xero:**
- Invoice reminders: central.xero.com, "Get your invoices paid faster" and "Set up invoice reminders"; getwren.au/blog/xero-invoice-reminders-guide (up to 5 stages; defaults of 7, 14 and 21 days overdue).
- Customer statements: central.xero.com/0/article/Send-a-customer-statement (Activity and Outstanding statements, sent manually); merrittstack.com on statement pain points.
- Branding themes: central.xero.com, "Add, edit or copy invoice and quote templates".
- CSV bank import: central.xero.com/0/article/Import-a-CSV-bank-statement.
- Reviews: TrustRadius Xero reviews (reconciliation praised in about 57% of reviews); Software Advice and NerdWallet Xero reviews; Reddit r/xero CSV import thread 18mhaqt.

**Square:**
- squareup.com/us/en/invoices/features/invoice-reminders; Square Help article 8387 (up to 5 reminders before, on or after the due date).
- Square Help 7893 (invoice layouts original, modern and classic; logo and brand colour); Square Help 8425 (staff photos and booking-site branding); Square Help 6439 (customer photo limits).

**Expenses and BAS:**
- MYOB Solo pricing and features (expense photos and GST, A$99/yr); Xero Ignite with Hubdoc (A$37/mo), compared at expensorr.com.
- Summed (GST, G1/1A/1B, about $9/mo); LedgerSnap; Recpt (BAS helper and statement import).
- ATO: ato.gov.au, "Simpler BAS GST bookkeeping guide" (G1, 1A and 1B).

**Other tools:**
- Zoho Invoice features: zoho.com/us/invoice/features (expenses with receipt scan, reminders, statements, items).
- Fresha: Capterra reviews (reporting and expense gaps).
- Vagaro and Jobber: feature pages (client and staff photos, automatic reminders).

**Earlier demand research in this folder:** `customer-demand.md`, `next-features.md`.


---

<p align="center">
  <a href="../README.md">Home</a> ·
  <a href="../docs/README.md">Docs</a> ·
  <a href="../docs/SETUP.md">Setup</a> ·
  <a href="../SECURITY.md">Security</a> ·
  <a href="README.md">Launch pack</a> ·
  <a href="../LICENSE">Licence</a>
</p>
