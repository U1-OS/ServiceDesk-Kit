<p align="center">
  <img src="../docs/assets/header.webp" alt="ServiceDesk Kit" width="1200">
</p>

# 🚀 Solo Operator Portal — buyer readme

Thank you for buying Solo Operator Portal. This zip is the product: a self-hosted client and booking portal you run yourself.

**Start here:** open `SETUP.md`. Section 0 puts it live on your own domain with one command (`./scripts/go-live.sh your.domain`), with HTTPS and nightly backups. The other sections cover a local try-out, Fly.io and Render. Keep `README.md` nearby for the full feature and configuration notes.

## Quick start

```sh
python -m pip install -r requirements.txt
./scripts/run-local.sh
```

Open http://127.0.0.1:8000. Demo mode is on for a first local run, with fictional accounts and a one-click sign-in. Turn demo mode off and set a real session secret before you put this in front of clients. Production will not start with demo mode or a placeholder secret.

## What you have

- The portal source (`app/`, `static/`)
- Example config and environment files
- One-command production deploy (`scripts/go-live.sh`, `docker-compose.prod.yml`, `Caddyfile`) with automatic HTTPS and nightly backups, plus Fly.io and Render files
- Language catalogs for English, Spanish, French, German, Brazilian Portuguese, and simplified Chinese
- This file, `SETUP.md`, and `README.md`

## Licence

See `LICENSE`: one business per purchase. You may modify it for your own use. No resale or redistribution, and no warranty. If the file still begins with "DRAFT", the seller has not finalised it yet.

## Money, messages, Xero and export

See `docs/SETUP.md` for GST/ABN invoices, payments, email/SMS/WhatsApp reminders, guest booking links and the self-filling waitlist, optional Xero, data export, backups and restore, the installable app, and security settings.

## Need help?

Use the support path in your purchase email for documented setup questions and clear product bugs, during the first 12 months. That help does not include custom features, data migration, or someone else hosting the app for you.


---

<p align="center">
  <a href="../README.md">Home</a> ·
  <a href="../docs/README.md">Docs</a> ·
  <a href="../docs/SETUP.md">Setup</a> ·
  <a href="../SECURITY.md">Security</a> ·
  <a href="README.md">Launch pack</a> ·
  <a href="../LICENSE">Licence</a>
</p>
