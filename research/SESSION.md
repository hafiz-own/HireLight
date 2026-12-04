# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (4 Dec 2026)

- Foundation, V-001, V-001b, V-002 are on `main`. V-003 is on `feat/vault-v003-questions` (not merged).
- **V-004-any-file is implemented on `feat/vault-v004-any-file`** (cut from the V-003 branch). Spec, plan and tasks are in `specs/vault/V-004-any-file/`, with decision D48 (and its addendum) and the note `2026-12-04_v004_api_check`. Tasks 1-12 are done: 606 offline tests, ruff and pre-commit pass. Two commits: the spec docs and the implementation.
- **Not done yet:**
  - **Task 13:** a manual live ingest of each of the 7 files into a store seeded with `files_spec.seed`. Record per file: tokens, calls, type, facts, questions, ignore lines, in `research/notes/2026-12-04_v004_live_eval.md`. Then **bring the budget numbers to bitbyte** (measurement + about 25%, rounded up to the next 5K; total = sum + 10%) before writing them into `files_spec.TOKEN_BUDGETS` and `TOTAL_BUDGET`. Today those are placeholders: 100K per file.
  - **Task 14:** `LLM_EVAL_MODEL=cx/gpt-5.6-luna uv run rizzume vault eval --dataset files`, then the CV eval `uv run rizzume vault eval`, which must stay <= 300K, with only the known `conflicts_found` gap allowed. Show both tables, then update the PRD 4.1 limits, the spec status and the D48 outcome.
  - **Task 15:** commit, then this handoff again.
- **Facts worth knowing:**
  - The fixed prompt is now 4,499 tokens, against a ceiling of 4,600.
  - The vision role falls back to main; the pinned model reads images (704 tokens for a small PNG).
  - Planned items changed while building, to be recorded in plan.md "Changes during implementation":
    - the PNG was rendered at density 120 with 64 colours (413 KB; 500 KB is the pre-commit limit);
    - `unchanged_ok` accepts evidence on the entry or on a bullet under it;
    - gold facts may require `part_of`;
    - new gates `transcript_ok` and `ignored_contains`;
    - `key_facts` scores 1.0 for cases without key facts.
- Known limits carried over: see the V-003 limits in `specs/vault/V-003-questions/spec.md`. OCR of scanned PDFs is deferred (D48).

## Prompt for the next session

```
We are building Rizzume (PUCIT Agentic AI Lab). V-004-any-file is implemented on branch
feat/vault-v004-any-file (tasks 1-12 done, offline green). Read, in order: CLAUDE.md,
prd/01-profile-vault.md, research/SESSION.md, D48 in research/DECISIONS.md, and
specs/vault/V-004-any-file/ (spec.md, plan.md, tasks.md), then
src/rizzume/components/vault/evals/files_spec.py.

Task: V-004 tasks 13-15. Run one manual live ingest of each of the 7 files in
files_dataset.jsonl into a temp data folder seeded with files_spec.seed (scratch script,
LLM_MODEL_MAIN=cx/gpt-5.6-luna), write research/notes/2026-12-04_v004_live_eval.md, and
STOP to bring me the token budget numbers before writing them in. After my approval:
run `vault eval --dataset files` and `vault eval` live once each with
LLM_EVAL_MODEL=cx/gpt-5.6-luna, show me both tables, update PRD/spec/D48/plan "Changes
during implementation", commit, and hand off.

Rules not in CLAUDE.md: never import from conftest.py in tests (use fixtures); keep Python
blocks in spec/plan Markdown ruff-formatted; they/them for me in docs; my sandbox reaches
OmniRoute (localhost:20128) and Ollama (localhost:11434) for live checks; the OmniRoute key
is only in .env, never print it; never use the shell's LANGSMITH_* key (D40/D41), and
`unset LANGSMITH_TRACING LANGSMITH_ENDPOINT LANGSMITH_AGENT_ID LANGSMITH_AGENT_ENVIRONMENT
LANGSMITH_API_KEY` before any scratch Python run outside pytest; live evals are expensive,
run each once. Exclusions or deferrals go at the top of your reply. At the next natural
break, tell me to clear the session and give me the next prompt (overwrite
research/SESSION.md).
```
