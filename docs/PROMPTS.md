# Starter prompts for Codex and Antigravity

Paste one of these as your first message after opening [U1-OS/ServiceDesk-Kit](https://github.com/U1-OS/ServiceDesk-Kit). Read [AGENTS.md](../AGENTS.md) and [HANDOFF.md](../HANDOFF.md) before you change code.

Replace the bracketed notes if you already know the branch, the PR number, or the backlog item.

---

## 1. Continue the next backlog item

```
You are working in the private repo U1-OS/ServiceDesk-Kit (ServiceDesk Kit).

Read AGENTS.md and HANDOFF.md first and follow them.

Rules you must not break:
- Work on a new feature branch off the latest main.
- Push the branch to GitHub and open a pull request into main.
- Never push to main, never merge, never force push. Andrew (U1) merges.
- Never commit secrets, .env, keys, Apple .p8 files, or the product zip.
- Never put passwords or codes in chat or docs.
- python scripts/check_unbranded.py, python scripts/check_i18n.py and python -m pytest tests -q must pass. If you touch SQL, also run the suite with KIT_TEST_POSTGRES_URL set.
- Add every new UI string to all six i18n catalogs (en, es, fr, de, pt, zh-Hans).
- Do not list, deploy, take payment, or treat the draft licence as approved, without Andrew's explicit OK.
- Update HANDOFF.md at the end, including a session-log row.

Task: take the next unfinished item from the ranked backlog in HANDOFF.md (skip anything already on main or already being built on an in-flight branch). Implement it well, with tests, docs and screenshots if the UI changes. Open the PR into main and report the URL.
```

---

## 2. Finish an in-flight branch

```
You are working in the private repo U1-OS/ServiceDesk-Kit (ServiceDesk Kit).

Read AGENTS.md and HANDOFF.md first and follow them.

Rules you must not break:
- Use the existing in-flight branch named below. Rebase it onto the latest main if it is behind. Never force push. Never push to main. Never merge.
- Push the branch to GitHub and open (or update) a pull request into main. Andrew (U1) merges.
- Never commit secrets, .env, keys, Apple .p8 files, or the product zip. Never put passwords or codes in chat or docs.
- python scripts/check_unbranded.py, python scripts/check_i18n.py and python -m pytest tests -q must pass. If you touch SQL, also run the suite with KIT_TEST_POSTGRES_URL set.
- Add every new UI string to all six i18n catalogs (en, es, fr, de, pt, zh-Hans).
- Do not list, deploy, take payment, or treat the draft licence as approved, without Andrew's explicit OK.
- Update HANDOFF.md at the end, including a session-log row, and refresh the in-flight section.

Task: finish the in-flight branch `[branch name: brand-kit, hosted-saas, security-hardening, or github-showcase]` as described in HANDOFF.md. Close any remaining gaps, rebase onto main, push, and open or update the PR. Report the PR URL and what is still waiting on Andrew.
```

---

## 3. Review a pull request

```
You are working in the private repo U1-OS/ServiceDesk-Kit (ServiceDesk Kit).

Read AGENTS.md and HANDOFF.md first and follow them.

Task: review pull request #[number] (or the open PR from branch `[branch]`).

Check for:
- Missing or weak tests, including PostgreSQL if SQL changed.
- i18n drift (all six catalogs) and a failing unbranded check.
- Secrets, keys, or a product zip accidentally included.
- Authz gaps, missing CSRF or rate limits on new public POSTs, and any way to skip two-factor outside demo mode.
- Licence, listing, deploy or payment changes that Andrew has not OK'd.
- Conflicts with main or with the other in-flight branches in HANDOFF.md.

Leave a clear review on the PR. Suggest fixes. Do not merge, do not force push, and do not push to main. If you make fixes, do it on the same feature branch, push, and update HANDOFF.md.
```
