# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (5 Dec 2026)

- Foundation, V-001, V-001b and V-002 are on `main`. V-003 (`feat/vault-v003-questions`), V-004 (`feat/vault-v004-any-file`) and now V-005 (`feat/vault-v005-github`) are done but not merged; bitbyte decides.
- **V-005-github: done and committed** on `feat/vault-v005-github` (all 16 tasks).
  - bitbyte approved `TOKEN_BUDGET` 350,000 and `TOKENS_PER_REPO` 21,500; both are set and their `shortcut:` comments removed.
  - Live `vault eval --dataset github` on `cx/gpt-5.6-luna` (replayed fixtures, empty AGENTS.md) passed every hard gate. Judge 4.57, `unneeded_questions` within 1, ingest 236,010 tokens in 49 model calls (253,353 with the judge). Table in `research/notes/2026-12-05_v005_live_eval.md`.
  - Spec status, plan "Changes during implementation", D49 outcome, PRD 4.1 Limits (GitHub sub-bullet) and the API-check note ("Confirmed in the live runs") are updated.
  - Offline: `uv run pytest` 705 passed; `ruff check`, `ruff format --check` and `pre-commit` pass.
  - `.pre-commit-config.yaml`: the trailing-whitespace hook now excludes `tests/fixtures/github/expected/`, because the expected connector text keeps a README's trailing space byte for byte.
- **Carried over:**
  - V-008: repeated runs, the second sample CV, and a meaning-based matching pass.
  - The eval harness does not save per-case outputs, so the V-005 eval has no fact-level detail.
  - `exit_behavior="end"` on the repo-reader is proven by the scratch check and a fake-model test only; no live run hit the limits.
  - Known V-003 and V-004 limits (see those specs).

## Next step

1. bitbyte decides on merging V-003, V-004 and V-005.
2. Next spec in `prd/01-profile-vault.md` section 6: `V-006-sync-and-daily`. Start only when bitbyte names it, beginning with the interview.

## Prompt for the next session

```
We are building Rizzume (PUCIT Agentic AI Lab). V-005-github is done and committed on
branch feat/vault-v005-github (V-003 and V-004 are also unmerged). Read, in order:
CLAUDE.md, research/SESSION.md, PRD.md, prd/01-profile-vault.md, D49 in
research/DECISIONS.md, and specs/vault/V-005-github/spec.md for the GitHub contracts.
Run `git status` and `uv run pytest` first.

Task: start V-006-sync-and-daily with the interview (CLAUDE.md section 2, step 1). Branch
from feat/vault-v005-github unless I say the earlier branches are merged.

Rules not in CLAUDE.md: never import from conftest.py in tests (use fixtures); keep Python
blocks in spec/plan Markdown ruff-formatted; they/them for me in docs; my sandbox reaches
OmniRoute (localhost:20128) and Ollama (localhost:11434) for live checks; the OmniRoute key
is only in .env, never print it; never use the shell's LANGSMITH_* key (D40/D41), and
`unset LANGSMITH_TRACING LANGSMITH_ENDPOINT LANGSMITH_AGENT_ID LANGSMITH_AGENT_ENVIRONMENT
LANGSMITH_API_KEY` before any scratch Python run outside pytest; GitHub calls only GET and
only on public repos for fixtures; live evals only at the end of a spec. Exclusions or
deferrals go at the top of your reply. At the next natural break, tell me to clear the
session and give me the next prompt (overwrite research/SESSION.md).
```
