# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (6 Dec 2026)

- Foundation, V-001, V-001b and V-002 are on `main`. V-003 (`feat/vault-v003-questions`), V-004 (`feat/vault-v004-any-file`), V-005 (`feat/vault-v005-github`) and now V-006 (`feat/vault-v006-sync-and-daily`, branched from V-005) are done but not merged; bitbyte decides.
- **V-006-sync-and-daily: done and committed** on `feat/vault-v006-sync-and-daily` (all 12 tasks; D50).
  - `vault sync [--source github|files]` and `vault daily [--last]`. The daily check is off until `[vault.daily] enabled = true`; the default cap is 100,000 tokens, counted on tokens spent. The user's own cron or systemd timer runs it (lines in `vault daily --help` and `rizzume.toml`).
  - GitHub repos are compared on `content_sha256` (text without the commits line), so commit-only pushes cost nothing. With no saved ticks, sync skips GitHub with a tip.
  - Files: recorded paths whose bytes changed are ingested again; gone files are reported.
  - The last daily report is saved under `(user_id, "daily")`; `vault review` and `vault show` print its summary line.
  - One vault run at a time: `fcntl.flock` on `data/vault/run.lock` (no lock on Windows).
  - Live check on `cx/gpt-5.6-luna`: passed. One new repo gave one proposed entry, nothing stored changed, 0 questions, 62,957 tokens for a batch of one repo (`research/notes/2026-12-06_v006_live_check.md`).
  - Offline: `uv run pytest` 743 passed (6 deselected); `ruff check`, `ruff format --check` and `pre-commit` pass.
- **Carried over:**
  - `TOKENS_PER_REPO` (21,500, a 13-repo average) understates the checklist's cost line for one or two repos: a one-repo batch costs about 63K.
  - The V-005 GitHub how-to let a weak bullet through ("Repository URL: ..."); a later spec could limit bullets to README text.
  - A `ConfigError` inside a daily run exits 1 without a saved report.
  - V-008: repeated runs, the second sample CV, a meaning-based matching pass; the eval harness does not save per-case outputs.
  - Known V-003, V-004 and V-005 limits (see those specs).

## Next step

1. bitbyte decides on merging V-003 to V-006.
2. Next spec in `prd/01-profile-vault.md` section 6: `V-007-reader-and-search`. Start only when bitbyte names it, beginning with the interview.

## Prompt for the next session

```
We are building Rizzume (PUCIT Agentic AI Lab). V-006-sync-and-daily is done and committed
on branch feat/vault-v006-sync-and-daily (branched from feat/vault-v005-github; V-003 to
V-006 are unmerged). Read, in order: CLAUDE.md, research/SESSION.md, PRD.md,
prd/01-profile-vault.md, D50 in research/DECISIONS.md, and
specs/vault/V-006-sync-and-daily/spec.md. Run `git status` and `uv run pytest` first.

Task: start V-007-reader-and-search with the interview (CLAUDE.md section 2, step 1).
Branch from feat/vault-v006-sync-and-daily unless I say the earlier branches are merged.

Rules not in CLAUDE.md: ask interview questions and decisions with the AskUserQuestion
tool; never import from conftest.py in tests (use fixtures); keep Python blocks in
spec/plan Markdown ruff-formatted; they/them for me in docs; my sandbox reaches OmniRoute
(localhost:20128) and Ollama (localhost:11434) for live checks; the OmniRoute key is only
in .env, never print it; never use the shell's LANGSMITH_* key (D40/D41), and `unset
LANGSMITH_TRACING LANGSMITH_ENDPOINT LANGSMITH_AGENT_ID LANGSMITH_AGENT_ENVIRONMENT
LANGSMITH_API_KEY` before any scratch Python run outside pytest; GitHub calls only GET and
only on public repos for fixtures; live evals only at the end of a spec. Exclusions or
deferrals go at the top of your reply. At the next natural break, tell me to clear the
session and give me the next prompt (overwrite research/SESSION.md).
```
