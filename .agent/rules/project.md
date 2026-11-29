# ServiceDesk Kit — project rules (Antigravity)

These rules apply to every change in this repository. The full guide is [AGENTS.md](../../AGENTS.md). Current state and next steps: [HANDOFF.md](../../HANDOFF.md).

- Stack: Python 3.12, FastAPI, static JS/CSS (no frontend framework, no CDN), SQLite or PostgreSQL.
- Always branch from `main`, push the branch to GitHub, and open a pull request into `main`.
- Never push to `main`. Never merge a pull request. Never force push. Andrew (U1) merges.
- Never commit secrets, `.env`, API keys, Apple `.p8` files, or the saleable product zip. Never put passwords or codes in chat or docs.
- Required checks, every change: `python scripts/check_unbranded.py`, `python scripts/check_i18n.py`, `python -m pytest tests -q`. Also run the suite on PostgreSQL when SQL changes.
- i18n: six catalogs (`en`, `es`, `fr`, `de`, `pt`, `zh-Hans`). English is the source. Add every new key to all six.
- `check_unbranded.py` must stay green. Do not reintroduce earlier-client or niche identifiers, and do not list the blocked terms in docs.
- Two-factor is required for every account. Card numbers are never stored. Production refuses demo mode and placeholder secrets.
- Update docs and screenshots when the UI changes. Update `HANDOFF.md` (including the session log) at the end of every session.
- Do not list, deploy, take payment, or treat the draft licence as approved, without Andrew's explicit OK.
