<p align="center">
  <img src="../docs/assets/header.webp" alt="ServiceDesk Kit" width="1200">
</p>

# ✨ ServiceDesk Kit v3: moodboard notes (29 Nov 2026)

Headless captures of the live sites, 1440x900, are in `refs/`. I measured each h1 in the browser.

| Reference | What to take |
| --- | --- |
| Linear (`refs/linear.png`) | 64px Inter Variable at weight 510 with about -0.022em tracking; a muted one-line subhead; the real product shown as a framed, dark, layered "app window" that bleeds off the fold. The sidebar has small section labels (Workspace, Favourites), 13px items and a quiet active row. |
| Raycast (`refs/raycast.png`) | A floating pill nav inside a rounded, bordered bar. A centred hero on near-black (#07080a) with nothing else on screen, so the type does the work. |
| Resend (`refs/resend.png`) | 96px display with a silver gradient fill, one diagonal light streak across a black stage, and a tiny "news" pill above the headline. A primary CTA that is dark with a 1px light rim, not a loud fill. |
| Framer (`refs/framer.png`) | A product mock lit from behind: an electric-blue glow that bleeds from the card edge (a box-shadow plus a radial glow under it). Tight -0.04em tracking at 54px. |
| Stripe (`refs/stripe.png`) | A huge saturated gradient ribbon as the single striking visual; a two-tone headline (ink, then slate/violet); restrained buttons. |
| Vercel (`refs/vercel.png`) | 64px Geist at weight 400 with -0.06em tracking. Extreme whitespace and one geometric hero object; a strong light mode with #fafafa paper and black pill buttons. |
| Cal.com (`refs/cal.png`) | Product chips inline in the headline ("Intro call 30m 9:00 PM"), an 80px bold display, centred, and a booking UI as the hero. Their booker: a month grid plus a time column, a selected day in solid ink, and time buttons in a single column. |
| Clerk (`refs/clerk-signin.png`) | The hero shows the sign-in component itself: a white card floating on a faint grid, social buttons on top, an "or" divider, then email and password fields with a quiet 1px border and a soft violet ambient glow behind the card. A tab strip above it (User auth / Multi-tenancy) acts as a segmented control. |
| Notion Calendar (`refs/notion-calendar.png`) | A centred, short headline ("It's time." at 64px/700) with floating coloured tiles orbiting it for playfulness, and a device mock of the real calendar (week grid, coloured event blocks) as proof. |
| Arc (`refs/arc.png`) | Editorial serif display (Exposure) at 76px with -0.057em tracking: big type can carry the whole page. |

## Techniques to use

- **Type:** display at clamp(3rem, 7vw, 6rem), weight 600, tracking -0.05em, line-height 0.95. The subhead is 18-20px in a muted colour, max 34ch. Eyebrows are tiny pills, not shouty caps. Use tabular numbers everywhere for money.
- **Spacing:** an 8px grid (8/16/24/32/48/64/96). The hero gets 96-128px of top space.
- **Depth:** three elevations. Each surface gets a 1px top inner highlight (inset 0 1px 0 white/8%), a 1px hairline border, a large soft ambient shadow, and for the key object a coloured underglow (Framer). There's a low-opacity noise overlay (about 3%) so gradients don't band.
- **Light:** one strong light source behind the hero (an orb plus an aurora, Stripe/Resend), a perspective grid floor fading into the dark, and a slow conic shimmer on the primary button border. The pointer nudges the glow (parallax) unless reduced motion is on.
- **Product preview:** a framed dashboard mock below or beside the sign-in, tilted a few degrees in 3D, with real UI pieces (KPI, chart, timeline) and a glow edge (Linear/Framer).
- **Forms:** floating labels, inline leading icons, a 48px height, a glowing focus ring, a show-password toggle, and the primary button as a "magic" gradient with a shimmering border (Clerk plus Framer).
- **Booking:** a day strip (Cal.com, horizontal on phones) plus time chips, a 3-step stepper with progress, a sticky confirm bar on phones, and a celebratory success state.
- **Dashboard:** a bento grid (a 2x2 hero revenue card with a big area chart, then KPI tiles, an "Up next" timeline with avatar stacks, and quick actions). The sidebar has sections, a glowing active pill and collapses to icons. The top bar has search/Cmd+K, a notifications bell and an avatar menu.
- **Motion:** 150-250ms ease-out for hover and press, 400-600ms for entrance stagger; everything is off under prefers-reduced-motion.

## What stays original

The violet (#6d4aff) to cyan (#22d3ee) signature, which buyers can rebrand, Space Grotesk for display with Inter for UI text, the orb-and-grid "horizon" hero visual, and the ring logo.


---

<p align="center">
  <a href="../README.md">Home</a> ·
  <a href="../docs/README.md">Docs</a> ·
  <a href="../docs/SETUP.md">Setup</a> ·
  <a href="../SECURITY.md">Security</a> ·
  <a href="README.md">Launch pack</a> ·
  <a href="../LICENSE">Licence</a>
</p>
