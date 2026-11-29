<p align="center">
  <img src="docs/assets/header.webp" alt="ServiceDesk Kit" width="1200">
</p>

# 🔐 Security policy

Please do not open a public issue for a security problem.

## How to report

- If you have access to this repository, use GitHub's private vulnerability reporting: **Security → Advisories → Report a vulnerability**.
- If you bought the template, you can also email the address the seller gave you at purchase.

Include the affected version or commit, the steps you took, what you expected, and what happened. Please do not share the details publicly until a fix is available.

We aim to reply within a few days. This is not a paid bounty programme.

## ✨ Shipped defaults (self-hosted template)

These are the defaults in the product as shipped in `main`. They are a description of the software, not a guarantee or a certification.

- Two-factor sign-in is required for every account (authenticator app), including clients.
- Session cookies store a hash on the server. Changes need a CSRF token. Roles and record checks stay in place.
- Strict Content-Security-Policy and related security headers.
- Rate limits on sign-in and on public booking.
- Private notes (and related secrets) are encrypted at rest with `KIT_DATA_KEY`. Back up that key with the database.
- Dependencies are pinned. CI runs `pip-audit` against `requirements.txt`.
- `./scripts/go-live.sh` turns on automatic HTTPS and nightly backups (14 kept) with a one-command restore.
- Demo mode, short secrets and placeholder secrets are refused in production.

> [!WARNING]
> Keep `.env`, `KIT_DATA_KEY`, payment keys and any Apple `.p8` file out of git and out of chat.

More setup detail: [docs/SETUP.md](docs/SETUP.md).


---

<p align="center">
  <a href="README.md#servicedesk-kit">Home</a> ·
  <a href="docs/README.md">Docs</a> ·
  <a href="docs/SETUP.md">Setup</a> ·
  <a href="SECURITY.md">Security</a> ·
  <a href="launch/README.md">Launch pack</a> ·
  <a href="LICENSE">Licence</a>
</p>
