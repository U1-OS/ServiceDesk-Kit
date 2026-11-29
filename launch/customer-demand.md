<p align="center">
  <img src="../docs/assets/header.webp" alt="ServiceDesk Kit" width="1200">
</p>

# 📊 ServiceDesk Kit: what customers want (ranked) and what we built

29 Nov 2026. I swept Reddit (r/smallbusiness, r/sweatystartup, r/MassageTherapists, r/websiteservices), the Acuity, Square, Cal.com and Jobber request boards and communities, plus G2, Capterra, TrustRadius and ProductReview pages for Jobber, HoneyBook, Acuity, Square, Fresha, Vagaro, Timely, Setmore and Mindbody. I also folded in `next-features.md` from the polish job (PR #12).

**Evidence** counts the separate threads, review clusters or vendor pages I found asking for the need; G2 "mentions" numbers are G2's own tag counts. **Strong** means 5 or more independent sources, **Medium** 3–4, **Light** 1–2.

| # | Need | Evidence | Key sources | Kit before this PR | This PR |
|---|------|----------|-------------|--------------------|---------|
| 1 | Turn appointments into invoices automatically (one visit or a batch) | Strong (7) | [r/smallbusiness piano teacher, 23 clients](https://www.reddit.com/r/smallbusiness/comments/1koh85t/), [r/smallbusiness 1s8m7ai](https://www.reddit.com/r/smallbusiness/comments/1s8m7ai/), [Square Appointments Invoicing app](https://squareup.com/us/en/app-marketplace), G2 Jobber "batch invoicing", Indie Hackers/SoloCRMS tool-sprawl posts, booki/Wellspring/ClientWell (next-features #1) | No: invoices were typed by hand | **Built**: Bill visits |
| 2 | Recurring / standing bookings with no 52-visit cap, "this and following" changes | Strong (6) | [Acuity teacher wishlist](https://forum.acuityscheduling.com/topic/43-teacher-specific-acuity-wishlist/), [Acuity 52-limit help](https://help.acuityscheduling.com/), [Square "edit this and following"](https://community.squareup.com/t5/Ideas/idi-p/744637), [r/websiteservices lawn, 60–80 regulars](https://www.reddit.com/r/websiteservices/comments/1qras6x/), next-features #3 | Partly: class enrolments only, no 1:1 series | **Built**: Standing bookings |
| 3 | Take card payments on invoices through your own Stripe, auto-marked paid, no platform cut | Strong (7) | [r/sweatystartup u39oz0](https://www.reddit.com/r/sweatystartup/comments/u39oz0/), [r/sweatystartup 14xoet7](https://www.reddit.com/r/sweatystartup/comments/14xoet7/), lawn thread ("pick something that does Stripe"), Jobber Capterra fee complaints, [Fresha ProductReview 1.1/5, 20% new-client fee](https://www.productreview.com.au/listings/fresha), next-features #4 | Partly: a pay link, recorded by hand | **Built**: Stripe Checkout + signed webhook |
| 4 | Memberships / monthly billing for weekly services, with sessions left | Strong (5) | [r/smallbusiness 1bbolxm](https://www.reddit.com/r/smallbusiness/comments/1bbolxm/), [cal.com #6468 recurring payments](https://github.com/calcom/cal.com/issues/6468), Capterra Acuity "see sessions left", Mindbody reviews, lawn thread (chasing payments) | Partly: credit packs, no repeat billing | **Built**: Billing plans |
| 5 | Better reports (revenue by service, no-shows, retention, who owes) and CSV | Strong (7) | Acuity G2, HoneyBook G2 (4 mentions), Jobber TrustRadius, Mindbody Excel workarounds, Setmore (no financial reports), Vagaro G2 (47 "missing features"), next-features #10 | Partly: 12-week income chart | **Built**: Reports |
| 6 | Quotes / estimates with options that become invoices | Strong (5) | Jobber G2 (15 mentions "inflexible quote options"), Jobber options praised on TrustRadius, HoneyBook proposals, Housecall Pro estimate gaps, next-features #8 | No | **Built**: Quotes with optional extras + e-sign |
| 7 | E-signature on contracts, waivers and consent forms | Medium (4) | Jobber G2 "no place for contract signing", Vagaro dual-signature forms, [r/MassageTherapists 1m98mpd](https://www.reddit.com/r/MassageTherapists/comments/1m98mpd/), HoneyBook/Dubsado | Partly: a waiver tick-box | **Built**: Signed waivers + certificate |
| 8 | Gift vouchers / gift cards, sold online | Medium (4) | [Square idi-p/636715](https://community.squareup.com/t5/Ideas/idi-p/636715), Timely Capterra voucher complaints, Acuity has them, Wellspring excludes them on Solo (next-features #6) | No | **Built**: Gift vouchers + /gift shop |
| 9 | Promo / discount codes at booking | Medium (3) | [Square idi-p/847469](https://community.squareup.com/t5/Ideas/idi-p/847469), [idi-p/842834 "requested since 2017"](https://community.squareup.com/t5/Ideas/idi-p/842834), next-features #6 | No | **Built**: Promo codes |
| 10 | Bulk move or cancel a day (weather, illness) and tell everyone | Medium (3) | lawn thread (texting 15+ people on rain days), [tightercrew Jobber review: no bulk move](https://tightercrew.com/jobber/review), Square reschedule threads | No | **Built**: Close a day |
| 11 | Guest self-reschedule link without logging in | Medium (3) | Square self-reschedule, Square "separate cancel/reschedule switches" request, next-features #2 | Partly: logged-in reschedule | Later |
| 12 | Self-filling waitlist (offer freed seat automatically) | Medium (3) | [Square idi-p/845609](https://community.squareup.com/t5/Ideas/idi-p/845609), Square Plus paywall, booki, next-features #5 | Partly: manual waitlist | Later |
| 13 | Low, predictable cost (no per-seat or per-booking fees) | Strong (6) | Jobber G2 "high cost" (27 mentions), HoneyBook 89% price rise, Fresha fees, Square Plus pricing | Yes: one-off price | Covered |
| 14 | Own your data, easy export, no lock-in | Medium (4) | Xero lock-out on cancel, Vagaro and HoneyBook export complaints | Yes: one-tap export | Covered |
| 15 | Card surcharge pass-through | Light (2) | HoneyBook G2, [Square idi-p/734759](https://community.squareup.com/t5/Ideas/idi-p/734759) | No | Later (needs per-country rules) |
| 16 | Service add-ons / modifiers at booking | Light (2) | [Square idi-p/847448](https://community.squareup.com/t5/Ideas/idi-p/847448), salon reviews | No | Later |
| 17 | Rooms / equipment booking not tied to a person | Light (2) | [Square idi-p/852213](https://community.squareup.com/t5/Ideas/idi-p/852213), clinic forums | No | Later (Studio tier) |
| 18 | Two-way Google/Outlook calendar sync | Medium (3) | Acuity's top praise, Square Google sync, next-features #9 | Partly: read-only ICS feed | Later (L effort, OAuth per buyer) |
| 19 | Card on file and auto-charge no-show fees | Light (2) | salon/massage threads, Fresha/Vagaro features | Partly: fee invoices | Later (needs Stripe SetupIntents + SCA) |
| 20 | Time zones, multilingual, waitlists for classes | Medium (3) | Vagaro/HoneyBook time-zone complaints, Square waitlist ask | Yes | Covered |

## What this PR builds (branch `customer-demand`)

1. **Bill visits.** "Invoice this visit" on any booked or attended visit, plus a batch run that makes one draft (or approved and emailed) invoice per client up to a date. Each visit is billed once, deposits carry over and booking promo codes come off.
2. **Billing plans.** Weekly or monthly memberships billed automatically by the background tick, with an optional pack of sessions each cycle, pause/resume/end and auto-send.
3. **Standing bookings.** A client keeps the same slot every 1, 2 or 4 weeks. The kit keeps eight weeks booked ahead, skips full dates and stops "from this date on". **Close a day** moves everyone a week later or cancels, and emails each client with your note.
4. **Signed waivers.** Type or draw a signature. It stores a SHA-256 of the exact text plus time, IP and device. There's a printable certificate, and clients re-sign automatically when the wording changes.
5. **Quotes.** Numbered quotes with optional extras the client ticks, an e-signature to accept, decline, a print view, and one click to turn it into a draft invoice.
6. **Gift vouchers and promo codes.** Gift codes with balances (optionally invoiced as a GST-free sale) are spent against invoices. Promo codes take a percent or amount off draft invoices or upcoming bookings, with use limits and expiry. There's a public **/gift** page, a liability total and a client **Wallet** page.
7. **Online card payments with your own Stripe.** Hosted Checkout per invoice, a signed and idempotent webhook that records the payment, a no-login `/pay/{id}` link added to approved invoices, and gift vouchers sold online. It's off until both keys are set, and the kit never sees card data.
8. **Reports.** Money in by month, invoiced, average invoice, visits, no-show, cancellation, retention and 6-week rebooking rates, revenue by service, aging buckets, who owes, top clients and gift liability. Every section exports to CSV with a formula-injection guard.

## Later ideas (not built, and why)

- Guest reschedule link and self-filling waitlist offers: next in line (M each). They touch the booking and email code that PRs #11 and #12 just reshaped, so better as a follow-up.
- Two-way calendar sync, card-on-file auto-charge, card surcharges, add-ons and resources: L effort, or need per-buyer OAuth, SCA flows or tax rules.
- A marketplace or discovery listing, card readers or POS hardware, and a hosted payments service only we could run: out of scope for a self-hosted kit.


---

<p align="center">
  <a href="../README.md">Home</a> ·
  <a href="../docs/README.md">Docs</a> ·
  <a href="../docs/SETUP.md">Setup</a> ·
  <a href="../SECURITY.md">Security</a> ·
  <a href="README.md">Launch pack</a> ·
  <a href="../LICENSE">Licence</a>
</p>
