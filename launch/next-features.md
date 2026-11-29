<p align="center">
  <img src="../docs/assets/header.webp" alt="ServiceDesk Kit" width="1200">
</p>

# ✨ ServiceDesk Kit: what to build next (ranked)

29 Nov 2026. This list is based on `competitive-plan.md`, `design-notes.md` and a quick fresh check of Square Appointments, booki, Wellspring, ClientWell and Cliniko pages. None of these are built yet; this is a shortlist for Andrew to pick from.

**What already shipped:** tax invoices, receipts, payments, refunds and returns with credit notes, export, reminders, the Xero draft sync, packs, intake, waitlist and a redesigned UI. So these ideas are the gaps a solo owner still feels day to day.

Effort: S = a day or less, M = 2-4 days, L = a week or more. Tier: Solo ($179 zip), Studio (team), or Agency (resell/white-label).

| # | Feature | Impact for a solo business | Competitor gap | Effort | Tier |
| --- | --- | --- | --- | --- | --- |
| 1 | **One-click "Invoice this visit"** (from a booking or the attendance roll, prefilled with the service, price and client; batch "invoice this week") | Removes the most-repeated admin step. Today the owner retypes what the booking already knows. | booki, Wellspring and ClientWell all advertise "one-click invoice from appointment"; Cliniko does it through workflows. It's table stakes in practice tools, and the kit is missing it. | S-M | Solo |
| 2 | **Guest reschedule form** (signed link in the confirmation email; move within policy, no login; cancel and reschedule can be switched on separately) | Fewer "can I move to Thursday?" messages, and fewer no-shows. | Square offers self-reschedule from the booking site and by text. Square's own community asks for cancel and reschedule to be separate switches, so the kit can do this better. | M | Solo |
| 3 | **Recurring bookings** (weekly or fortnightly series for a client; skip or move one occurrence; series-aware reminders and invoicing) | Most solo services are standing appointments, and setting them up week by week is painful. | Square (free plan), booki and others have recurring appointments. Our standing places cover classes but not 1:1 series. | M-L | Solo |
| 4 | **Stripe Checkout per invoice, with a webhook that marks it paid** (optional; still no card data in the kit) | The pay-link button and QR exist now; auto-reconciling closes the loop, so there's no manual "record payment". | booki's selling point is "every payment reconciles to your invoices". Square and Fresha do it natively, but with their fees on top. | M | Solo (opt-in) |
| 5 | **Self-filling waitlist offers** (when a seat frees up, email or SMS the next person with a 2-hour claim link) | Turns cancellations back into revenue without the owner lifting a finger. | Square gates the waitlist behind Plus (US$49/mo); booki markets "cancellations re-fill themselves". | M | Solo |
| 6 | **Gift vouchers and promo codes** (code, balance, expiry; redeem against an invoice; works with the new credit notes and store credit) | New revenue at Christmas and birthdays; a simple growth lever. | Wellspring's Solo plan excludes gift vouchers and promo codes; booki includes vouchers. Easy to win on price. | M | Solo / Studio |
| 7 | **Installable PWA with push notifications** (offline-tolerant schedule and roll; push for new bookings and refund requests) | It feels like a native app on the owner's phone without the app stores. | Square, Fresha and Jobber win partly on their native apps. A PWA narrows that gap for $0. | M | Solo |
| 8 | **Quotes that become invoices, with simple e-accept** | Covers trades, tutors and coaches who quote before work. | HoneyBook's main draw (US$36/mo after its 89% price rise). Jobber has quotes too, but is priced for crews. | M | Studio |
| 9 | **Two-way Google/Outlook calendar sync** (busy times block booking; bookings appear in the owner's calendar) | Stops double-booking with personal life. This is the number-one setup ask. | Square has Google sync; Acuity's strongest feature. The kit has a read-only ICS feed today. | L | Studio |
| 10 | **Reports: revenue by service, client lifetime value, no-show rate, refund rate** (CSV and charts) | Shows the owner what to price up and who to chase, and makes BAS prep easier. | Square puts appointment reports on Plus or Premium; Fresha has them, but behind fees. | S-M | Solo |

## Top five, one line each

1. **Invoice this visit:** one click turns a booking or a day's roll into draft invoices.
2. **Guest reschedule:** a signed link lets clients move within your policy, with no login and no phone tag.
3. **Recurring bookings:** set a weekly 1:1 series once, then skip or move single dates.
4. **Stripe Checkout and webhook:** invoices mark themselves paid; the kit still never touches card data.
5. **Self-filling waitlist:** a freed seat is offered to the next person automatically.

Sources (checked 29 Nov 2026): squareup.com/us/en/appointments/pricing, squareup.com/gb/en/appointments, community.squareup.com (reschedule vs cancel request), booki.health, wellspringscheduling.com, myclientwell.com/comparisons, clevero.co (Cliniko summary), plus the sources already cited in competitive-plan.md.


---

<p align="center">
  <a href="../README.md">Home</a> ·
  <a href="../docs/README.md">Docs</a> ·
  <a href="../docs/SETUP.md">Setup</a> ·
  <a href="../SECURITY.md">Security</a> ·
  <a href="README.md">Launch pack</a> ·
  <a href="../LICENSE">Licence</a>
</p>
