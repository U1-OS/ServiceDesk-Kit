<p align="center">
  <img src="assets/header.webp" alt="ServiceDesk Kit" width="1200">
</p>

# 📚 Docs

Guides and notes for running ServiceDesk Kit.

> [!TIP]
> New here? Start with the [product README](../README.md) for screenshots and a one-command go-live, then come back to the setup guide when you are ready to take payments or send mail.

## 🚀 Start here

- [README](../README.md) — what the product is, screenshot gallery, quick start, pricing
- [SETUP.md](SETUP.md) — going live, environment, mail, payments, Xero, backups, sign-in with Google or Apple, two-factor
- [BUYER-README](../launch/BUYER-README.md) — the short start guide that ships to buyers
- [Security policy](../SECURITY.md) — how to report a problem, and the shipped defaults

## ✨ Product and schema

- [Database schema](database-schema.md)
- [Screenshots (curated, for the README and site)](assets/screenshots/README.md)
- [Screenshots (earlier PNG set)](screenshots/README.md)

## 💳 Launch and sales (draft)

These are not a live listing. The licence is still a draft, and the buyer zip is not in this repository.

- [Launch pack index](../launch/README.md)
- [Listing copy](../launch/listing.md)
- [Terms of sale (draft)](../launch/terms-of-sale.md)
- [Screenshot catalogue](../launch/screenshots.md)
- [Customer demand notes](../launch/customer-demand.md)
- [Competitive research](../launch/competitive-plan.md)

## 🌍 Product site

The static marketing site lives in [`site/`](../site/index.html). It is ready to publish with GitHub Pages, Vercel or Cloudflare Pages, but publishing is off until the owner turns it on. Copy [`docs/ci/pages.yml`](ci/pages.yml) to `.github/workflows/pages.yml` when ready to use GitHub Pages.

> [!NOTE]
> GitHub Pages on a private repository needs a paid GitHub plan. Vercel or Cloudflare Pages can serve the same `site/` folder on a free plan. Do not turn Pages on, and do not change repository visibility, without the owner's OK.

## 🔐 Quality checks

The workflow file that belongs with the product is [`docs/ci/quality.yml`](ci/quality.yml) (copy it to `.github/workflows/quality.yml` in a split repository if it is not already there). It runs the unbranded-copy check, the translation check, the test suite, and a dependency audit.


---

<p align="center">
  <a href="../README.md">Home</a> ·
  <a href="README.md">Docs</a> ·
  <a href="SETUP.md">Setup</a> ·
  <a href="../SECURITY.md">Security</a> ·
  <a href="../launch/README.md">Launch pack</a> ·
  <a href="../LICENSE">Licence</a>
</p>
