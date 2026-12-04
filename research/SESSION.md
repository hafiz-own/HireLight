# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (4 Dec 2026)

- **Foundation is done** (F-001 to F-009). **V-001-cv-ingest**, **V-001b-vault-cost** and **V-002-review-flow** are done and on `main`.
- **V-002** (`specs/vault/V-002-review-flow/`, D46 with its addendum and outcome, notes `2026-12-04_v002_api_check` and `2026-12-04_v002_live_eval`). 445 offline tests pass; ruff and pre-commit are clean.
  - **Review** (`review.py`, plain Python):
    - `pending_facts`, `confirm`, `edit`, `reject`, `bullet_matches`, `move`, `merge` and `orphans`.
    - A bullet is confirmed only after its entry.
    - Rejecting an entry never loses a bullet silently: a `same` bullet gives its evidence to the copy elsewhere; a `similar` (>= 85) or `unique` one waits for the user (move, duplicate, reject on purpose, cancel).
  - **CLI:**
    - `vault review` (by entry; orphans first; needs a terminal);
    - `confirm`, `reject` (`--move-bullets-to`, `--with-bullets`), `edit`, `move --to`, `merge --into`;
    - `remember`, `memory`, `forget`, `prefs`, `contact`;
    - `ingest` asks y / n / e / s for suggestions in a terminal.
  - **Contracts:**
    - `Fact` v2 (`original_text`, kept on the first user edit, so a re-ingest matches it; v1 facts are read as v2);
    - new `MemorySuggestion` v1;
    - `IngestReport` v3 (`memory_suggestions`);
    - `Profile` stays v1.
  - **Reader:** `ProfileReader` hides bullets of unconfirmed entries and cuts `proven_by` to confirmed ids.
  - **Memory:**
    - `/memories/AGENTS.md` lives in the store (`StoreBackend`, namespace `(user_id, "memories")`) and is write-denied for the agent.
    - It is loaded by deepagents' `MemoryMiddleware` with a short template (a rule beats a skill), not `memory=`.
    - Only `memory.add_rule` writes it: at most 300 characters per rule, no PII, at most 4,000 characters in all.
    - The new tool `suggest_memory` only files suggestions.
  - **Cost:** the fixed prompt is 3,922 tokens (ceiling 4,050). Live eval: recall 1.00, precision 0.97, every hard gate passes, 173,507 tokens.
  - **Live rule check:** "Do not propose the interests line." removed the interests fact from a PDF ingest (57 -> 56).
  - **Harness fix:** `Threshold.passes` compares at 9 decimals. A mean of 0.9499999999999998 had failed `>= 0.95` in the first run.
- **Open points for later specs:**
  - **V-003:** "save as rule" after answering a question, plus `vault questions`.
  - **`as_subagent()`:** callers (the Orchestrator) must pass a `VaultRun` context; the `/memories/` route reads its `user_id`.
  - **Interactive `vault review`:** tested only through CliRunner with scripted input, never live in a terminal. bitbyte may want to try `uv run rizzume vault review`.
  - **Review walk:** bullets merged into an entry already passed in the same session come up only in the next review.
  - **V-007:** embedding confirmed facts.
  - **V-008:**
    - the second sample CV, repeated runs, a meaning-based second matching pass;
    - `skill_links` varies (0.78 to 0.97).
  - `.env` has no `LLM_EVAL_MODEL`. Evals run with `LLM_EVAL_MODEL=cx/gpt-5.6-luna` in the command's environment. For manual ingests at eval cost, also set `LLM_MODEL_MAIN=cx/gpt-5.6-luna`.
- **Known limits carried over:**
  - Tectonic can't compile Jake's template (D21 reopened for T-001).
  - MCP is deferred.
  - PII masking is regex-only.
  - Images need a vision model (V-004).
- **Incident (from V-001b):** scratch scripts may have sent traces with the shell's LangSmith key (D40). bitbyte may want to check that workspace.

## Next step

V-003-questions (`prd/01-profile-vault.md` section 6): interview, then spec, then stop for approval (CLAUDE.md section 2).

## Prompt for the next session

```
We are building Rizzume (PUCIT Agentic AI Lab). Foundation (F-001..F-009), V-001-cv-ingest,
V-001b-vault-cost and V-002-review-flow are done. Read, in order: CLAUDE.md, PRD.md,
prd/01-profile-vault.md (sections 2, 4, 4.1, 5, 6 and 7), research/SESSION.md, D42-D46 in
research/DECISIONS.md, and specs/vault/V-002-review-flow/spec.md for what exists. Read
src/rizzume/components/vault/ (tools.py, agent.py, review.py, memory.py, walk.py, api.py,
cli.py, skills/) and src/rizzume/storage/profile.py, since V-003 builds on them.

Task: V-003-questions, steps 1-2 only (CLAUDE.md section 2): conflict and ambiguity
detection, the question queue, answering questions (`vault questions`) so answers update
facts, and "save as rule" after an answer (moved from V-002, D46). Interview me a few
questions at a time (AskUserQuestion), then write specs/vault/V-003-questions/spec.md from
specs/TEMPLATE-spec.md with exact acceptance checks, and stop for my approval. Check
installed deepagents/langchain versions and the LangChain docs MCP before naming any API.

Rules not in CLAUDE.md: never import from conftest.py in tests (use fixtures); keep Python
blocks in spec/plan Markdown ruff-formatted; they/them for me in docs; my sandbox reaches
OmniRoute (localhost:20128) and Ollama (localhost:11434) for live checks; the OmniRoute key
is only in .env, never print it; never use the shell's LANGSMITH_* key (D40/D41), and
`unset LANGSMITH_TRACING LANGSMITH_ENDPOINT LANGSMITH_AGENT_ID LANGSMITH_AGENT_ENVIRONMENT
LANGSMITH_API_KEY` before any scratch Python run outside pytest; run the live eval only at
the end of a spec (it is expensive), with LLM_EVAL_MODEL=cx/gpt-5.6-luna (and
LLM_MODEL_MAIN=cx/gpt-5.6-luna for manual ingests). Exclusions or deferrals go at the top
of your reply. At the next natural break, tell me to clear the session and give me the
next prompt (overwrite research/SESSION.md).
```
