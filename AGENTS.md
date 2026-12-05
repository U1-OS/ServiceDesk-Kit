# Agent guide for ServiceDesk Kit

This file is the rulebook for Codex, Antigravity and any other coding agent working in this repository. Read [HANDOFF.md](HANDOFF.md) for the current state, in-flight work and next steps. Update `HANDOFF.md` at the end of every session.

## Project

ServiceDesk Kit is a self-hosted back office for a single service business: client accounts, staff, and an owner or manager. It covers enquiries, bookings, a waitlist, rosters, attendance, invoices, payments, messages and an audit trail. The words on the screen are configurable, so the same portal can run a studio, a tutoring service, a clinic, a fitness timetable, or a general appointment book.

The private GitHub repository is [U1-OS/ServiceDesk-Kit](https://github.com/U1-OS/ServiceDesk-Kit). This folder is the whole product.

## Stack

- Python 3.12 and FastAPI (`app/main.py` factory: `create_app`)
- Static HTML, CSS and JavaScript in `static/` — no frontend framework and no CDN
- SQLite by default, or PostgreSQL when `KIT_DATABASE_URL` / `DATABASE_URL` is set
- Docker, plus example Fly.io and Render configs
- Bundled fonts (Inter and Space Grotesk, SIL Open Font Licence)

## Layout

| Path | What it is |
| --- | --- |
| `app/` | FastAPI application, domain modules and data access |
| `static/` | CSS, JS, fonts, icons, and i18n catalogs in `static/i18n/` |
| `tests/` | pytest suite (SQLite by default; PostgreSQL when configured) |
| `scripts/` | Local run, seed, go-live, deploy, and the two required checkers |
| `docs/` | `SETUP.md`, schema notes, screenshots, sample CI, and starter prompts |
| `.github/workflows/quality.yml` | Active SQLite, PostgreSQL 16 and dependency checks on pull requests and main |
| `config.example.json`, `.env.example` | Buyer configuration. Never commit real secrets. |
| `HANDOFF.md` | Living project state. Update it every session. |

## How to run

```sh
python -m pip install -r requirements.txt
./scripts/run-local.sh
```

Open http://127.0.0.1:8000 . Demo mode is on by default in that script, and the database is filled the first time it is empty. Demo accounts and the published demo password are in the README; do not repeat secrets in chat. Demo mode is refused when `KIT_ENV=production`.

Copy `config.example.json` to `config.json` and `.env.example` to `.env` for a real install. See [docs/SETUP.md](docs/SETUP.md) and the README.

To go live on a small Linux server with Docker:

```sh
./scripts/go-live.sh book.yourbusiness.com you@yourbusiness.com
```

Do not run a public deploy, take payment, or list the product without Andrew's explicit OK.

## Tests

Install dev dependencies, then always run all three commands and keep them passing:

```sh
python -m pip install -r requirements-dev.txt
python scripts/check_unbranded.py
python scripts/check_i18n.py
python -m pytest tests -q
```

PostgreSQL (the same suite, each test client gets a throwaway schema via `tests/pg_helper.py`):

```sh
KIT_TEST_POSTGRES_URL=postgresql://kit:password@127.0.0.1:5432/kit python -m pytest tests -q
```

The active workflow in `.github/workflows/quality.yml` runs the checkers, the SQLite suite, `pip-audit` on `requirements.txt`, and the full suite on PostgreSQL 16. New features need tests. If a change touches SQL, run the PostgreSQL suite as well.

## Languages (i18n)

Six catalogs in `static/i18n/`: `en` (source), `es`, `fr`, `de`, `pt` (Brazilian Portuguese) and `zh-Hans`. Non-English catalogs are machine translations and are marked `"review": "machine"` until a native speaker reviews them.

`python scripts/check_i18n.py` must pass. It fails when:

- a catalog is missing a key that English has, or has an extra key
- code calls `t('key')` or `empty('key')` for a key that is not in English (except the allowed dynamic prefixes: `labels.`, `status.`, `mail.verb.`, `mail.subject.`, `role.`, `doctitle.`)
- an English key is unused
- a plural entry has no `other` form
- `dir` is not `ltr` (no right-to-left catalog is included yet)

When you add a string, add the key to all six catalogs in the same change. Keep wording generic (the business type packs already supply studio, clinic, tutoring and similar labels).

## Unbranded product

`python scripts/check_unbranded.py` must pass. It blocks leftover identifiers from an earlier private client, and niche wording that does not belong in a generic portal. Do not add those identifiers, and do not list the blocked terms in documentation or comments.

## Code style

- Match the code that is already here. There is no separate formatter config.
- Python 3.12, type hints, small focused modules.
- Frontend is plain CSS and JS modules (`static/theme.css`, `static/kit.css`, `static/ui.js`). No framework, no CDN, no new heavy dependencies without a clear need.
- Prefer logical CSS properties so a future right-to-left language is easier.
- Motion stays short (150–250 ms) and respects `prefers-reduced-motion`.
- Comments and UI copy should be short and plain.
- Keep screenshots in `docs/screenshots/` up to date with visible UI changes, and mention them in the README when a major screen changes.

## Security

- Never commit secrets, `.env`, API keys, Apple `.p8` files, session secrets, or the saleable product zip.
- Never put passwords, one-time codes, recovery codes or private keys in chat, commits, logs or docs.
- Do not log tokens, codes or secrets. Exports must leave secrets out.
- Session cookies store a hash server-side. State-changing requests need a CSRF token. Keep role and record checks in the API, not only in the UI.
- Two-factor is required for every account. Do not add a way to skip it outside demo mode.
- Card numbers are rejected and never stored. Payments use a buyer-owned Stripe account or a plain pay link; this kit must not take a platform cut unless Andrew later asks for that in the hosted product.
- `KIT_SESSION_SECRET` must be at least 32 characters in production. Production must refuse demo mode, a short secret, or a placeholder secret.
- Private notes and intake answers are encrypted at rest. Do not weaken that.
- New public POST endpoints need rate limits. Follow the existing hardening in `app/hardening.py`.
- Do not bypass auth in tests in a way that could leak into production paths.

## GitHub workflow (required)

All work goes to GitHub. Do not keep the only copy of a change on a laptop.

1. Branch from the latest `main` (or rebase an in-flight branch onto `main` first). Use a descriptive feature branch name.
2. Make the change, with tests and i18n as above.
3. Update docs and screenshots when the change is user-facing.
4. Update [HANDOFF.md](HANDOFF.md): current state, in-flight branches, waiting items, backlog, and a new row in the session log.
5. Push the branch to GitHub. **Never force push.** **Never push to `main`.**
6. Open a pull request into `main`. Cite the request (for example `t64u`) in the PR body. Say if the branch needs a rebase after another PR.
7. **Never merge the PR and never publish, list, deploy or take payment.** Andrew (U1) merges, and he must OK any listing, deploy, payment or licence change.

Do not rewrite published history. If two in-flight branches touch the same files, rebase and resolve rather than opening a conflicting duplicate.

## Licence and sale

`LICENSE` is a **draft** single-business licence and is not in force until Andrew approves a final version. Do not change the licence wording to mark it approved. Do not add the product zip to git.
