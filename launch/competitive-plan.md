<p align="center">
  <img src="../docs/assets/header.webp" alt="ServiceDesk Kit" width="1200">
</p>

# 📊 ServiceDesk Kit — competitive plan

**Researched:** 29 November 2026 (Australia/Melbourne)  
**Source checkout:** `/workspace/sdk-sales` on branch `land-i18n-and-schema` (commit `8855a67`)  
**Purpose:** rank the improvements that would most help Solo Operator Portal ($129 for the first 20 buyers, then $179 USD once) beat the tools a solo service business already pays for.  
**Scope:** no code was changed and nothing was pushed. This is a plan, not a shipping list.

The kit should not claim to be a full Xero, Square, Fresha, Jobber or HoneyBook replacement. It can beat them on price predictability, data ownership, branding, and being the service-business front office. It should integrate with the tools that still win at accounting, card-present payments, and marketplace discovery.

---

## 1. What the kit actually does today

This is the running app in `app/db.py` and `app/main.py`, not the target design in `docs/database-schema.md`.

### Built and usable

- **Roles and sign-in.** Family (client account holder), staff, manager, and owner. Session cookies, CSRF, role checks. Owner and manager must use an authenticator (one-click demo skips the prompt).
- **First-run wizard and demo.** When the database has no accounts, the wizard sets business type, wording, locale, country, currency, time zone, week start, date style, and a tax *label*. Demo mode seeds fictional data and one-click sign-in. Demo is refused in production.
- **Enquiries.** A public form lands in a staff inbox.
- **Timetable and standing places.** Weekly services (`classes`) with capacity and price. Enrolments stay `requested` until staff confirm. Confirmed standing places hold a seat each week.
- **Public and portal self-booking.** Open times account for standing places and dated bookings. Public guests can book a free seat. Signed-in clients can book the same times. Owner-set cancel window, cancellation text, and no-show *policy text*. Staff can cancel, mark attended, or record a no-show.
- **Waitlist and rebook.** A full time can go on a waitlist. Staff can book a waiting entry into a confirmed place when a seat is free. A client can ask to rebook. There is no automatic “a seat just opened” offer.
- **Rosters and clock-in.** Shifts are drafted, then published. Staff clock in and out.
- **Attendance and session logs.** The roll is for an enrolment on a date. A session log can be written for that date.
- **Private notes.** Encrypted at rest. Client accounts do not see them.
- **Notices and messages.** In-app notices publish immediately. Email notices stay held until a manager approves them. Booking mail is a separate queue (below).
- **Invoices (basic).** One description and one amount in cents. Status is `draft` → `approved` → `issued`. Send is refused until approval. Optional payment link or pay-by-bank note can be attached. There are **no** line items, invoice numbers, issue/due dates, GST calculation, ABN, credit notes, refunds, partial/paid/void states, or payment allocations.
- **Optional Xero hook.** Off by default. The plug-in shape exists (`app/xero.py`) and send will not push an unapproved invoice. There is **no** working network transport. If Xero is turned on without a transport, send is refused.
- **Reminders.** Creating a booking queues a confirmation and a reminder. `POST /api/outbound/process` sends due email only when `KIT_SMTP_HOST` and `KIT_SMTP_FROM` are set. Otherwise rows stay `queued`. SMS uses the same queue; nothing is sent until a buyer attaches `app.state.sms_transport`. There is no WhatsApp hook and no bundled SMS provider.
- **Packs and memberships.** Session balances. Attendance (or marking a booking attended) spends one credit from the oldest active pack. Changing a mark back restores the credit (by deleting the ledger row). The client portal shows the balance and a low-balance warning. Recording a pack can also draft an invoice. Payment is not required to create the pack.
- **Intake forms and waivers.** A field pack is installed for the chosen business type. When required, a client account must complete it before the first *portal* booking. Public guest booking is not blocked by the form. Answers are encrypted at rest. Owners can edit fields and waiver text.
- **Optional deposits and payment links.** Off by default. Stripe Payment Link or a plain https / pay-by-bank note. The portal does not call Stripe, does not take card details, and rejects values that look like card numbers. A stored link is not treated as proof of payment.
- **Languages.** English, Spanish, French, German, Brazilian Portuguese, and simplified Chinese. Non-English catalogs are machine translations and should be reviewed before a sale. Signed-in language beats the browser, which beats the business default. Wording packs follow the active language.
- **Region settings.** Locale, country, currency, time zone, week start, date style, and a **tax label** (for example “GST”). The label is displayed. It does not calculate tax or produce a tax invoice.
- **Family accounts.** One login can already cover several participants (a guardian shape). There are no make-up rules beyond ordinary credit restore.
- **Health, audit, SQLite or Postgres, Docker / Fly / Render configs.**

### Planned in the schema doc — not in the running app

`docs/database-schema.md` is a target design. Early phases add tables and nullable columns; the app does not use them yet. Nothing below should be sold as shipping.

- Organisations, locations, and tax defaults (label, rate in basis points, inclusive/exclusive, country, legal name, tax number / ABN).
- A service catalogue separate from the weekly timetable, plus schedule exceptions.
- Invoice line items, document numbers (`INV-00042`), richer invoice states (partial, paid, void), billing snapshots, credit notes.
- A real `payments` table (deposit, invoice, no-show fee, refund, adjustment), payment allocations, and “succeeded” only when a person confirms it or a later webhook is trusted. No card data. No webhook storage in the first design.
- Optional no-show *fee* invoices (today no-show is only a booking status).
- A proper Xero (or other) sync map (`external_refs`) for invoices, credit notes, payments, and contacts. Still optional, still only after approval.
- Workers who can be rostered without a login; finer roles and permissions.
- Soft delete, richer audit columns, append-only credit reversals, attendance that covers drop-in bookings.
- Mobile backend: token auth, devices, push (APNs / FCM), idempotency, offline sync cursors. The web UI has **no** PWA manifest or service worker today.
- Multi-organisation login (explicitly later, only if one install hosts two businesses).

The same doc is honest about what it will **not** become: no payroll, no general ledger, no bank feeds, no reconciliation, no tax-file storage. That is the right line. Those stay in Xero (or similar), via a sync, not a rewrite.

### Known rough edges (already visible in the sales pack)

- `LICENSE` is still a placeholder. That blocks a sale; it is not a competitor feature gap.
- On a phone, the bottom nav can cover the last card.
- The client home can still show owner tips.
- Deploy examples still use the name `lesson-portal`.
- The product README still says screenshots are missing (the sales pack has fictional demo shots).
- There is no one-click export of clients, invoices, or bookings — only the raw database file.
- Non-English language packs need a human review.

---

## 2. Competitor snapshot (late November 2026)

Prices change. These were checked on 29 November 2026 from official pages or recent write-ups that cite them. Amounts are in the currency the vendor publishes.

### Xero (Australia)

- **Official plans:** [xero.com/au/pricing-plans](https://www.xero.com/au/pricing-plans/). Prices are AUD, include GST, billed monthly. Xero “reserves the right to change pricing at any time.”
- **Regular prices after the 1 July 2026 rise** (confirmed against Xero’s page for Comprehensive and Ultimate, and against a November 2026 price-history table for Ignite and Grow): Ignite **A$37**/mo (20 invoices a month, and the cap counts approving *and* sending, including some connected-app invoices); Grow **A$78**; Comprehensive **A$107**; Ultimate 10–100 from **A$143 to A$300**; Ultra **A$500**. See [digitaladvisors.com.au/journal/xero-price-history-australia](https://digitaladvisors.com.au/journal/xero-price-history-australia/) and [invoicesonic.com/blog/xero-pricing-australia](https://invoicesonic.com/blog/xero-pricing-australia) (checked October 2026).
- **History:** the cheap plan has gone from A$25 (Starter, 2020) to A$37 (Ignite, 2026). Grow / Standard has gone from A$50 to A$78. This is a habit, not a one-off.
- **Complaints:** ProductReview.com.au scores Xero **3.8/5** overall but **3.2 for Rates and Fees**, with the AI cons summary calling out “frequent price increases and a lack of tiered plans for very small businesses” ([productreview.com.au/listings/xero](https://www.productreview.com.au/listings/xero)). Accountants have publicly talked about looking at alternatives after the 2026 rise ([Accountants Daily, 3 August 2026](https://www.accountantsdaily.com.au/technology/22732-xero-price-hike-has-some-accountants-looking-for-alternatives)).
- **Lock-in:** there is no read-only plan after you cancel. After the one-month notice period, access to the organisation ends. Getting the file back means reactivating and paying, or having exported first. A November 2026 practitioner guide states this plainly and points at Xero’s own cancellation wording: [taxgenie.com.au/delete-xero-account](https://taxgenie.com.au/delete-xero-account/). Xero Central discusses the same archive / reactivate path: [accessing records after cancelling](https://central.xero.com/s/question/0D53m00009XadIaCAJ/accessing-your-xero-records-after-cancelling-subscription).
- **What Xero still wins:** bank feeds and reconciliation, GST tracking and BAS lodging, payroll / STP / super, ATO-facing reports. Those are not kit targets.

### Square Appointments (and POS / Invoices)

- **Australia official:** [squareup.com/au/en/appointments/pricing](https://squareup.com/au/en/appointments/pricing). Free **A$0**/mo per location; Plus **A$40**/mo per location; Premium **A$90**/mo per location. Card processing **1.6%** in person, **2.2%** online or manual entry (Afterpay 6% + 30¢ excl. GST).
- **United States official:** [squareup.com/us/en/appointments/pricing](https://squareup.com/us/en/appointments/pricing). Free **US$0**; Plus **US$49**/mo per location; Premium **US$149**. In-person **2.6% + 15¢** on Free (slightly lower on paid plans); online **3.3% + 30¢** on Free, **2.9% + 30¢** on Plus/Premium.
- **Paid-plan gates (AU):** waitlist, class booking, cancellation policy and fees, multi-location, SMS confirmations, and Google Calendar sync sit on Plus or higher. A solo who wants a waitlist is already at A$40/month, every month, plus processing fees.
- **Complaints:** Square has been migrating Appointments Plus (**US$29**) onto Square Plus (**US$49**), about a 70% rise, including cases where an earlier opt-out was later withdrawn. See Square Community, 13 August 2026, [“Forced into Square Plus”](https://imgfg46729.lithium.com/t5/Feedback-Discussions/Forced-into-Square-Plus/m-p/847889), and Reddit threads in March and August 2026 ([r/hairstylist](https://www.reddit.com/r/hairstylist/comments/1rix83g/did_squareup_appointments_increase_their_prices/), [r/SquareOfficial](https://www.reddit.com/r/SquareOfficial/comments/1vmp0d3/being_forced_to_switch_to_square_plus/)). Hardware lock-in is part of the anger: people bought Square readers and then the plan changed.
- **What Square still wins:** tap-to-pay and terminal hardware, a genuinely free booking starter, and a payments brand clients already trust. Do not try to out-POS Square.

### Fresha

- **Official:** [fresha.com/pricing](https://www.fresha.com/pricing). Independent **US$19.95**/mo (one bookable member); Team **US$14.95** per bookable team member per month.
- **Marketplace fee:** 20% one-time commission, minimum **US$6**, on brand-new clients Fresha says discovered the business via the marketplace. Returning clients and (per the pricing page) direct / Facebook / Instagram links are free — but attribution disputes are the #1 complaint. A November 2026 fee explainer: [bloomstreet.studio/guides/fresha-fees](https://www.bloomstreet.studio/guides/fresha-fees/).
- **Payments:** online 2.79% + $0.20; in person 2.29% + $0.20 (plus Tap to Pay extras).
- **Complaints:** Australian ProductReview lists Fresha at **1.1/5** from 42 reviews, **98% negative**, with Rates and Fees at **1.4** — overcharging, per-staff billing fights, poor support, charges after cancel ([productreview.com.au/listings/fresha](https://www.productreview.com.au/listings/fresha)). Trustpilot and Software Advice reviews repeat the marketplace-fee attribution problem (clients who say they came from Google or a personal link still got the 20% fee).
- **What Fresha still wins:** a consumer marketplace that can send new clients. The kit should not pretend to be a directory.

### Acuity Scheduling (Squarespace)

- **Pricing checked 5 November 2026:** [squarespace.com/scheduling](https://www.squarespace.com/scheduling) and a recap at [bookingshortlist.com/reviews/acuity-scheduling](https://bookingshortlist.com/reviews/acuity-scheduling/). Starter **US$16**/mo annual or **US$20** monthly (one calendar); Standard **US$27 / $34** (up to 6 calendars) — this is where waitlist, memberships/packages, and text reminders start; Premium **US$55 / $69** (up to 36) — hide the Acuity logo, AI assistant, HIPAA BAA. No Acuity surcharge on Stripe/Square/PayPal, but those processors still charge their own fees.
- **Complaints:** features solos actually want (packages, waitlist, hiding the vendor logo, SMS) sit on higher tiers. Trustpilot reviews in November 2026 complain that **SMS alerts / reminders are being discontinued**, and that annual fees are not refunded outside a 14-day window ([trustpilot.com/review/acuityscheduling.com](https://www.trustpilot.com/review/acuityscheduling.com)). A November 2026 Capterra review calls out a weak member area for remaining sessions and poor package automations ([capterra.com/p/191978/Acuity-Scheduling/reviews](https://www.capterra.com/p/191978/Acuity-Scheduling/reviews/)).
- **What Acuity still wins:** a polished hosted book-now page with almost no deploy work. The kit wins only if setup stays boring and the owner can run it from a phone.

### Jobber

- **Official:** [getjobber.com/pricing](https://www.getjobber.com/pricing/). Plans are Core, Connect, Grow, Plus, priced by team-size band, in USD, tax extra. Published recap (30 October 2026): a solo on Core is about **US$29**/mo annual or **US$49** month-to-month; Connect **US$99 / $139**; Grow **US$149 / $199**. Extra users **US$29**/mo; crossing a band (for example 5 people to 6) can jump the plan by about **US$70–$100**/mo. Two-way texting starts on Grow. Annual prepaid is non-refundable; a “monthly with 1-year commitment” keeps billing until the term ends. See [bloombilt.com/blog/what-jobber-actually-costs-a-small-crew](https://bloombilt.com/blog/what-jobber-actually-costs-a-small-crew/) and Jobber’s own FAQ on commitments ([getjobber.com/faq](https://www.getjobber.com/faq/), [pricing FAQ](https://www.getjobber.com/pricing/)).
- **Complaints:** Capterra’s 2026 pricing summary flags expense for small crews, confusing plan jumps, USD pricing for Canadians, and high card fees ([capterra.com/p/127994/Jobber/pricing](https://www.capterra.com/p/127994/Jobber/pricing/)). A 25 August 2026 Trustpilot review is the lock-in line in one sentence: the writer stays only because Jobber holds years of data, “and they KEEP raising the price” ([trustpilot.com/review/getjobber.com](https://nz.trustpilot.com/review/getjobber.com)). Card processing around 2.9% + 30¢, plus instant-payout extras, is a repeated grievance.
- **What Jobber still wins:** field-crew dispatch, quoting for trades, and a native phone app for staff on the road. Studio / Agency can chase some of that later. Solo should not.

### HoneyBook

- **Official:** [honeybook.com/pricing](https://www.honeybook.com/pricing/). Starter from **US$29**/mo when billed yearly (**US$36** month-to-month) — invoices, proposals, contracts, calendar, client portal, but **“Powered by HoneyBook” stays**. Essentials **US$49**/mo yearly (**US$59** monthly) is the first plan that **removes the badge**, and adds automations, scheduler, QuickBooks sync, SMS reminders, and up to two team members. Premium **US$109 / $129**. Card fees start at **2.7% + 10¢**; bank transfer **1.5%**; faster payouts **1%**.
- **The hike people still talk about:** on 4 February 2025, Starter went from **US$19 to $36**/mo (about 89%), Essentials **$39 to $59**, Premium **$79 to $125**. Source: [Fstoppers, 24 January 2025](https://fstoppers.com/business/honeybooks-price-hike-coming-heres-what-need-know-and-how-save-690584).
- **Complaints:** you pay a higher tier to take the vendor’s name off the client experience; payment and instant-deposit fees stack on the subscription; the 2025 jump taught buyers that “cheap starter” is not a promise.
- **What HoneyBook still wins:** pretty proposals, contracts with e-sign, and a guided client flow. Quotes and e-sign are a later kit opportunity, not a day-one claim.

### Others (short)

- **Mindbody:** public Starter from about **US$79**/mo per location; higher tiers are quote-only ([mindbodyonline.com/business/pricing](https://www.mindbodyonline.com/business/pricing)). Common complaints are contracts, add-on fees, and marketplace commissions. Good as a “expensive studio suite” foil, not a Solo feature checklist.
- **Simpro:** a trade / job-management suite for bigger contractors. Out of scope for a $179 solo portal. Mention only if a later Agency buyer asks.

### Rough five-year cost (for positioning, not a quote)

Keep currencies separate. Hosting for the kit is extra (often about US$5–20/month on Fly or Render, plus a domain).

| Tool | Recurring (typical solo who wants waitlist / packages / no vendor badge) | Five years at today’s sticker |
| --- | --- | --- |
| Solo Operator Portal | US$179 once + hosting | US$179 + ~US$300–1,200 hosting |
| Xero Grow (AU) | A$78/mo | A$4,680, and the price has risen every year |
| Xero Ignite (AU) | A$37/mo, 20 invoices cap | A$2,220, then a forced jump if the cap bites |
| Square Plus (AU) | A$40/mo per location + 2.2% online | A$2,400 + processing |
| Square Plus (US) | US$49/mo per location + processing | US$2,940 + processing |
| Fresha Independent | US$19.95/mo + 20% on marketplace-attributed new clients | US$1,197 + commissions |
| Acuity Standard | US$27–34/mo (packages and waitlist) | US$1,620–2,040 |
| Jobber Core, solo | US$29–49/mo | US$1,740–2,940 |
| HoneyBook Essentials | US$49–59/mo (to remove the badge) | US$2,940–3,540 + 2.7% cards |

The kit’s honest comparison is “one payment and a small host bill, and the host is yours to change.” It is not “free to run forever.”

---

## 3. Where the kit should not try to win

Be explicit in the listing and in this plan. Over-claiming is how a $179 template gets refunded.

- **Full accounting, payroll, BAS, bank feeds.** Xero (and similar) exist for this. ProductReview positives for Xero are exactly bank rec, STP, super, and ATO workflow. The kit should produce a proper tax invoice and, later, push approved invoices across. It should not lodge a BAS or pay staff.
- **Card-present POS and hardware.** Square Terminal, Reader, and Tap to Pay are a different product. Keep payment *links* and recorded bank/cash payments. Tell buyers they can keep a Square reader beside the portal if they take cards in the room.
- **Consumer marketplaces.** Fresha and Mindbody sell discovery. The kit sells a branded book-now page the owner already has clients for. Do not take a 20% “new client” cut, and do not pretend to replace that channel.
- **Hosted zero-setup magic.** Acuity, Square, and HoneyBook win if the buyer will not run a server. The Solo zip has a wizard, Docker, and a setup guide, but it is still self-hosted. A monthly hosted edition is a later product, and only after templates are selling.
- **Heavy field-crew dispatch.** Jobber’s core is crews in vans. Solo is one operator. Studio Team can grow into simple staff calendars; it should not become Simpro.

The winning sentence is: *the portal is the front office you own; Xero and a card reader stay in their own areas.*

---

## 4. Ranked improvements (10)

Each item is ranked by how much it helps a solo buyer honestly say “this is better for me than Xero / Square / Fresha / Acuity / Jobber / HoneyBook,” given what the kit already has, and given Solo vs later tiers.

Effort: **S** (days), **M** (about one to two weeks of focused work), **L** (a multi-week project or a later product).

### 1. Australian tax invoices that actually meet the ATO shape

**What:** Line items; invoice numbers issued on send (`INV-00042`); issue and due dates; seller legal name and ABN; the words “Tax Invoice”; GST shown as an amount or as “Total price includes GST”; buyer identity once the total is A$1,000 or more; a clean printable / PDF invoice the client can keep. Use the tax rate and inclusive/exclusive flag already designed in schema phase 6. Do not reinterpret old invoices as GST. This is bookkeeping shape, not tax advice.

**Beats:** Today the kit only stores a tax *label* and one lump amount, so an AU GST-registered buyer still needs Xero (A$37–78+/mo) just to send a valid tax invoice. The ATO’s required details are listed at [ato.gov.au — Tax invoices](https://www.ato.gov.au/businesses-and-organisations/gst-excise-and-indirect-taxes/gst/tax-invoices/) (updated 18 September 2026). Square, HoneyBook and Acuity are weak here for Australian tax invoices; Xero is strong but expensive and rising ([Xero AU pricing](https://www.xero.com/au/pricing-plans/), [price history](https://digitaladvisors.com.au/journal/xero-price-history-australia/)).

**Effort:** M (schema is already designed; the work is invoice math, a document layout, and settings for legal name / ABN / rate).

**Tier:** **Solo $179.** This is the single best “better than Xero *for invoicing a service business*” feature. BAS lodging and bank rec still belong in Xero, via a later sync (item 5). Credit notes and void can ship in the same pass or immediately after.

### 2. One-click export and a backup the buyer can open

**What:** An owner download of clients, participants, bookings, packs, invoices (and, once item 1 exists, invoice lines and payments) as CSV and a dated SQLite/Postgres dump, plus a short “give this folder to your accountant” note. Restore is a later nicety; export is the promise.

**Beats:** Xero has no read-only plan after cancel; you export first or you pay to reactivate ([Tax Genie, 21 November 2026](https://taxgenie.com.au/delete-xero-account/), [Xero Central Q&A](https://central.xero.com/s/question/0D53m00009XadIaCAJ/accessing-your-xero-records-after-cancelling-subscription)). Jobber users describe staying only because the vendor holds the history ([Trustpilot, 25 August 2026](https://nz.trustpilot.com/review/getjobber.com)). “Own your data” is a slogan until the owner can download a file they can open without us.

**Effort:** S.

**Tier:** **Solo $179.** Do this before the listing goes live if at all possible. It is also the proof behind the positioning line.

### 3. Reminders that actually get sent (email that is easy, plus WhatsApp / SMS you attach)

**What:** Make SMTP setup obvious in the wizard (and document a cheap, reputable provider). Ship a documented WhatsApp Business or SMS hook (for example Twilio or a similar provider the buyer already has), so queued confirmations and reminders leave the building. Keep the rule: messages are queued first; nothing is sent until a transport is configured. One-way reminders first. Do not bundle a metered SMS plan as a hidden fee.

**Beats:** The queue already exists, but a default install sends nothing. Acuity users in November 2026 are losing SMS alerts they relied on ([Trustpilot](https://www.trustpilot.com/review/acuityscheduling.com)). Square and Fresha meter or gate messaging; Jobber holds two-way texting for Grow at about US$149–199/mo ([Jobber pricing](https://www.getjobber.com/pricing/)). A self-hosted portal can use the owner’s own WhatsApp or SMS account with no platform cut.

**Effort:** M.

**Tier:** **Solo $179** for one-way email + a documented WhatsApp/SMS hook. Two-way texting and a receptionist inbox belong on **Studio** or the later hosted product.

### 4. Record payments, deposits and no-show fees — without becoming a card processor

**What:** Staff can mark a deposit or invoice as paid (bank, cash, or “paid on the link I already use”), see amount due, allocate a deposit to a later invoice, issue a no-show fee invoice from the existing no-show status, and record a refund that happened outside the app. A payment link stays optional and is never treated as a receipt until someone confirms it. Still no card numbers.

**Beats:** Square, HoneyBook, Fresha and Jobber all take a processing cut (AU Square online 2.2%; HoneyBook cards 2.7% + 10¢ and 1.5% bank; Fresha online 2.79% + $0.20). Buyers who already take bank transfer, or who want to keep their own Stripe or Square account, should not be forced through someone else’s merchant. Today the kit can attach a link but cannot show “paid,” “part paid,” or “deposit applied.”

**Effort:** M (schema phases 7–8 are already designed).

**Tier:** **Solo $179.** Built-in card charging, terminals, and payout timing stay out. Point buyers at Stripe Payment Links or a Square reader when they want cards.

### 5. A working optional Xero (accounting) sync

**What:** After an invoice is approved and issued, push it (and later payments and credit notes) to Xero with stored remote ids, retries, and a clear error if credentials are missing. Keep it **off by default**. Do not block local invoicing when Xero is off. QuickBooks can be a later transport on the same `external_refs` shape.

**Beats:** Re-typing invoices into Xero is the painful middle. The honest play is not “throw Xero away”; it is “the portal is where you book and approve, Xero is where you reconcile and lodge BAS.” That also answers Xero’s price rises: a solo who only needed Xero to send invoices can stay on a cheaper plan — or, for some, leave Xero — without losing the front office. Current code is only a stub ([Xero pricing and the invoice cap](https://www.xero.com/au/pricing-plans/)).

**Effort:** M–L (OAuth, invoice mapping, tests, and failure states).

**Tier:** Optional switch in **Solo**, but do not headline it there (the Solo story is “works without Xero”). Make the working sync a headline on **Studio Team ($299)** and on the later hosted product.

### 6. An installable, phone-first PWA

**What:** A manifest, icons, service worker for a basic offline shell, and “Add to Home Screen” on iPhone and Android. Owner-critical screens (today’s bookings, enquiries, clock, mark attended) should work with a thumb and must not hide the last card under the nav. Push notifications can follow. Native apps wait for the planned mobile backend (schema phase 10).

**Beats:** Square, Fresha, Jobber and HoneyBook all have real phone apps. The kit is a mobile-friendly website, not an installable app, and a solo operator often runs the day from a phone. Acuity reviews also complain that the mobile app cannot do what the website can ([Capterra, 17 November 2026](https://www.capterra.com/p/191978/Acuity-Scheduling/reviews/)).

**Effort:** S for a solid PWA and the nav/layout fixes; L for native apps.

**Tier:** **Solo $179** for the PWA and phone layout. Native owner/staff apps are **hosted / Agency** (and only once the mobile API exists).

### 7. Daily-use polish so the portal feels finished

**What:** Fix the mobile nav covering the last card; stop showing owner tips on the client home; show a clear client view of upcoming bookings, pack balance, and invoices; add a simple owner revenue / outstanding-invoices headline; rename deploy examples away from `lesson-portal`; put real (fictional) screenshots in the product README. This is trust, not a new module.

**Beats:** First-run comparison with Square, HoneyBook and Acuity is visual. A buyer who trips over owner copy on the client page, or a cut-off button on a phone, will not care about the data-ownership story. Acuity’s membership/balance UX is already a published weak point ([Capterra](https://www.capterra.com/p/191978/Acuity-Scheduling/reviews/)) — the kit already tracks credits; it just needs to show them cleanly.

**Effort:** S.

**Tier:** **Solo $179.** Should be in the same pre-listing pass as item 2.

### 8. Quotes that turn into the invoice you already approve

**What:** A simple quote (line items, expiry, accept link) that, once accepted, becomes a draft invoice in the existing approve-then-send flow. Optional deposit on accept, once item 4 exists. E-signed contracts and pretty proposal galleries can wait.

**Beats:** HoneyBook and Jobber win work at the “here is your quote / proposal” step. HoneyBook then charges more to take its name off the page ([HoneyBook pricing](https://www.honeybook.com/pricing/), [2025 hike](https://fstoppers.com/business/honeybooks-price-hike-coming-heres-what-need-know-and-how-save-690584)). A branded quote with no vendor badge is a clean Solo win. Full contract e-sign is how HoneyBook justifies the subscription; chasing that too early is a trap.

**Effort:** M for quotes-to-invoices; L for e-sign contracts.

**Tier:** Quotes on **Solo $179**. E-sign contracts and template galleries on **Studio** or hosted.

### 9. Automatic waitlist offers, plus a no-show fee invoice

**What:** When a booking is cancelled (or a standing place is freed) inside the policy window, email or WhatsApp the next waiting client with a short-lived offer link. Keep staff override. When a visit is marked no-show, optionally draft the fee invoice already designed in the schema (staff still decide; nothing charges a card).

**Beats:** Square puts waitlist and cancellation/no-show *fees* on Plus — A$40/mo in Australia, US$49/mo in the US ([AU pricing](https://squareup.com/au/en/appointments/pricing), [US pricing](https://squareup.com/us/en/appointments/pricing)). Acuity puts waitlist on Standard, not Starter. The kit already has waitlist and rebook APIs; they just do not notify anyone when a gap opens, and a no-show does not raise a fee document.

**Effort:** S–M.

**Tier:** **Solo $179.**

### 10. Clearer family login and simple make-up rules

**What:** Make the already-built “one account, several participants” path obvious in the client portal (who is booked, whose credits, whose intake). Add a small set of make-up rules the owner can turn on: for example, a cancelled visit inside the window returns a credit; a credit expires on a date; a pack can be used by any child on the same account. Do not build a full studio rule engine in Solo.

**Beats:** Generic tools (Acuity Starter, Square Free) treat a login as one person, and package/membership UX is a known weak spot ([Capterra on Acuity](https://www.capterra.com/p/191978/Acuity-Scheduling/reviews/)). Tutors, studios, and family-service businesses are a natural kit buyer. Fresha and Mindbody do this in expensive suites.

**Effort:** M.

**Tier:** **Solo $179** for the family UX and a short list of make-up rules. Richer studio timetable rules and front-desk roles wait for **Studio Team ($299)**.

---

## 5. Positioning lines

Use these. They are true if items 1, 2 and 7 land, and they stay true if the listing stays honest about what the kit is not.

1. **Pay once. They will raise the rent again in July.** Xero, Square and HoneyBook have all done it. Solo Operator Portal is US$179 once (US$129 for the first 20). You still pay a host, but you can change hosts, and we cannot hike a monthly plan you are not on.
2. **Your client list and your invoices live on a server you control.** If you stop using the software, you still have the files. You do not pay a reactivation fee to see last year’s invoices.
3. **Your name on the portal, not theirs.** No “Powered by …” badge sitting behind a dearer plan.
4. **Book, pack and invoice in one place — and hand approved invoices to Xero if you still need BAS and bank feeds.** Do not use this line until item 1 is real; do not use the Xero half until item 5 is real. Until then, say: invoices are approved in your portal, and Xero stays optional and off.

Avoid: “better than Xero” as a blanket claim, “free forever,” “no fees of any kind,” or “replace Square payments.”

---

## 6. Suggested order

**Before any listing (same short pass, Solo):** item 7 polish, item 2 export, and a real `LICENSE`. Without those, the pack is not honest enough to sell.

**First product PR after licence and PR #7 (Solo, the “beat them” core):** item 1 tax invoices, then item 4 payment recording, then item 9 waitlist offers / no-show fee. That is the invoice-and-booking story.

**Same release or immediately after (Solo):** item 3 reminder transports, item 6 PWA, item 10 family / make-up, item 8 quotes.

**Studio Team / later hosted:** working Xero sync as a headline (item 5), two-way messaging, staff permissions, e-sign contracts, native apps, multi-location. Hosted SaaS only once the templates are actually selling, as already agreed.

**Never in this product:** payroll, BAS lodging, bank reconciliation, card-present hardware, a Fresha-style marketplace commission.

---

## Sources

- Xero AU pricing: https://www.xero.com/au/pricing-plans/
- Xero AU price history (2020–2026): https://digitaladvisors.com.au/journal/xero-price-history-australia/
- Xero AU plan recap (October 2026): https://invoicesonic.com/blog/xero-pricing-australia
- Xero 2026 rise and accountant reaction: https://www.accountantsdaily.com.au/technology/22732-xero-price-hike-has-some-accountants-looking-for-alternatives
- Xero ProductReview.com.au: https://www.productreview.com.au/listings/xero
- Access after Xero cancel: https://taxgenie.com.au/delete-xero-account/ and https://central.xero.com/s/question/0D53m00009XadIaCAJ/accessing-your-xero-records-after-cancelling-subscription
- ATO tax invoices: https://www.ato.gov.au/businesses-and-organisations/gst-excise-and-indirect-taxes/gst/tax-invoices/
- Square Appointments AU: https://squareup.com/au/en/appointments/pricing
- Square Appointments US: https://squareup.com/us/en/appointments/pricing
- Square forced Plus migration: https://imgfg46729.lithium.com/t5/Feedback-Discussions/Forced-into-Square-Plus/m-p/847889
- Fresha pricing: https://www.fresha.com/pricing
- Fresha fee explainer: https://www.bloomstreet.studio/guides/fresha-fees/
- Fresha ProductReview.com.au: https://www.productreview.com.au/listings/fresha
- Acuity / Squarespace scheduling: https://www.squarespace.com/scheduling
- Acuity 2026 recap: https://bookingshortlist.com/reviews/acuity-scheduling/
- Acuity Trustpilot: https://www.trustpilot.com/review/acuityscheduling.com
- Acuity Capterra: https://www.capterra.com/p/191978/Acuity-Scheduling/reviews/
- Jobber pricing: https://www.getjobber.com/pricing/ and https://www.getjobber.com/faq/
- Jobber 2026 cost recap: https://bloombilt.com/blog/what-jobber-actually-costs-a-small-crew/
- Jobber Capterra pricing complaints: https://www.capterra.com/p/127994/Jobber/pricing/
- Jobber Trustpilot (data lock-in): https://nz.trustpilot.com/review/getjobber.com
- HoneyBook pricing: https://www.honeybook.com/pricing
- HoneyBook February 2025 hike: https://fstoppers.com/business/honeybooks-price-hike-coming-heres-what-need-know-and-how-save-690584
- Mindbody pricing: https://www.mindbodyonline.com/business/pricing

---

## 7. Deeper research (29 Nov 2026) and what it changed

Second pass across review sites (Capterra, G2, Trustpilot, ProductReview.com.au), Reddit r/smallbusiness, AU practice tools (Cliniko, Halaxy) and official docs (ATO, Xero, Twilio). Built on branch `best-in-class`.

### What the research found

| Finding | Source | What it changed |
| --- | --- | --- |
| From **1 Dec 2026** Xero no longer sells new Custom Connections. New integrations must use a standard app with the OAuth web flow. Access tokens last 30 minutes, with refresh tokens. | https://developer.xero.com/faq/custom-integration · https://aldohushi.com.au/blog/xero-custom-connections-mysql-imis/ | Rebuilt the Xero link on OAuth code flow + refresh tokens (no client-credentials/custom-connection path). |
| Xero developer **Starter tier is free**: 5 connected orgs, 1,000 calls/day per org. Core is A$35/mo. | https://developer.xero.com/pricing · https://developer.xero.com/faq/pricing-and-policy-updates | A buyer can connect at no developer cost. Sync is on demand, not polling, so it stays well under 1,000 calls/day. |
| Xero **granular scopes**: `accounting.invoices`, `accounting.contacts`. | https://developer.xero.com/faq/granular-scopes | The kit asks only for `offline_access accounting.contacts accounting.invoices`. |
| ATO tax invoice content (GSTR 2013/1): "tax invoice" wording, seller identity and ABN, date, description/quantity/price, GST amount or "total price includes GST", which items are taxable, buyer identity at A$1,000+. | https://www.ato.gov.au/law/view/document?docid=GST%2FGSTR20131%2FNAT%2FATO%2F00001 · https://www.ato.gov.au/businesses-and-organisations/gst-excise-and-indirect-taxes/gst/tax-invoices/ · https://www.xero.com/au/guides/tax-invoice-requirements/ | Invoice print view follows that list: `*` taxable markers, an "includes GST" line, ABN check digit, a seller snapshot at approval, and no-gap numbering at approval. |
| Cliniko (AU clinics) wins on ABN on invoices, client account balance, and an outstanding invoices list it can email. | https://help.cliniko.com/en/articles/1662976-display-extra-business-details-on-invoices · https://help.cliniko.com/en/articles/2009631-view-all-outstanding-invoices | Added the client "amount owing" metric, owner overdue/owed/received metrics and an optional weekly overdue email. |
| Halaxy gives away core practice management free and charges for SMS credits (A$0.15–0.22). | https://www.halaxy.com/pricing · https://support.halaxy.com/hc/en-au/articles/6332463092495-Guide-to-Halaxy-credits | Confirms that "SMS costs extra" is normal. The kit has no per-message markup: buyers bring their own Twilio or any webhook provider (Twilio WhatsApp uses the same API). |
| Vagaro locks deposits and no-show fees behind its card processing **plus** a US$10/mo add-on. | https://support.vagaro.com/hc/en-us/articles/22781768988187-Vagaro-Plans-Pricing-and-Premium-Features · https://support.vagaro.com/hc/en-us/articles/17733260320539-Automatically-Charge-a-Cancellation-or-No-Show-Fee | Deposits, no-show and late-cancel fees are built in, and a paid deposit is credited against the fee. |
| Fresha's export: notes are not guaranteed, files and forms come one at a time, and card details can't move. Its ProductReview score is very low over lock-in and fees. | https://workee.ai/migrate/from-fresha · https://www.fresha.com/help-center/knowledge-base/clients/58-export-your-client-list · https://www.productreview.com.au/listings/fresha | Export became one click: a CSV zip of **every** table with notes and intake answers decrypted, plus a full SQLite copy. Secrets are left out. |
| Setmore: notifications sometimes never arrive, and time zones caused double bookings. | https://www.capterra.com/p/122035/SetMore/reviews/?page=2 · https://www.trustpilot.com/review/setmore.com | Added an owner **delivery status panel** (sent / waiting / failed, last failure) and a "send me a test" button. Times are stored in UTC and shown in the business zone. |
| Calendly: invitees can cancel/reschedule from links without an account, and workflows send follow-ups such as review requests. | https://calendly.com/help/how-to-include-cancel-and-reschedule-links-for-invitees · https://calendly.com/learn/calendly-workflows | Added **client self-reschedule** inside the cancel window (portal plus a booking-code API), per-booking .ics files, a private calendar feed, and a single review request after attendance. |
| Twilio WhatsApp uses the same Messages API with a `whatsapp:` prefix. | https://www.twilio.com/docs/whatsapp/api | One Twilio adapter covers SMS and WhatsApp (`KIT_SMS_CHANNEL`). |
| r/smallbusiness: owners stitch Calendly + QuickBooks together and ask to auto-generate an invoice per appointment. Square sells that as an add-on app. | https://www.reddit.com/r/smallbusiness/comments/1koh85t/autogenerate_invoices_based_on_appointments/ · https://www.reddit.com/r/smallbusiness/comments/1s8m7ai/calendly_quickbooks_how_do_you_handle_invoicing/ · https://squareup.com/us/en/app-marketplace/app/appointments-invoicing | Invoices can link to a booking now. **Next:** a one-click "invoice this visit" on attended bookings (not built yet). |

### Plan changes

1. Xero moved from a "bring your own transport" stub to a real OAuth sync. Invoices land as **DRAFT** by default, so the bookkeeper stays in control.
2. Clients never see draft invoices. Numbers are given at approval only, so there are no gaps, which matches ATO and bookkeeper expectations.
3. "Reminders that really send" now means a built-in background sender, plus visible delivery status. A silent failure is the top complaint about Setmore, Timely and Square.
4. Instead of a PDF library, invoices and receipts use a print-perfect HTML page ("Print or save as PDF"). It renders Chinese and every other language with no extra install.
5. The extra wins chosen were calendar feed, self-reschedule, review requests and overdue chasing. A one-click "invoice this visit" is next.


---

<p align="center">
  <a href="../README.md">Home</a> ·
  <a href="../docs/README.md">Docs</a> ·
  <a href="../docs/SETUP.md">Setup</a> ·
  <a href="../SECURITY.md">Security</a> ·
  <a href="README.md">Launch pack</a> ·
  <a href="../LICENSE">Licence</a>
</p>
