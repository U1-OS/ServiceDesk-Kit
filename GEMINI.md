# Antigravity / Gemini guide for ServiceDesk Kit

Follow [AGENTS.md](AGENTS.md) in full. Read and update [HANDOFF.md](HANDOFF.md) every session. Starter prompts: [docs/PROMPTS.md](docs/PROMPTS.md). A short copy of the hard rules also lives at [.agent/rules/project.md](.agent/rules/project.md).

ServiceDesk Kit is a self-hosted FastAPI + static JS portal, booking, invoicing and payments template. The private repo is [U1-OS/ServiceDesk-Kit](https://github.com/U1-OS/ServiceDesk-Kit).

## Hard rules

- Work on a feature branch. Push to GitHub. Open a pull request into `main`.
- Never push to `main`. Never merge. Never force push. Andrew (U1) merges.
- Never commit secrets, `.env`, keys, Apple `.p8` files, or the product zip.
- Never put passwords or codes in chat, commits or docs.
- `python scripts/check_unbranded.py`, `python scripts/check_i18n.py` and `python -m pytest tests -q` must pass. Run the PostgreSQL suite too when you change SQL (`KIT_TEST_POSTGRES_URL`).
- Six languages (`en`, `es`, `fr`, `de`, `pt`, `zh-Hans`): add every new string to all six catalogs.
- Nothing is listed, deployed or paid for without Andrew's explicit OK. The licence file is still a draft.
- Keep docs and screenshots up to date. Append a session-log row to `HANDOFF.md` before you finish.
