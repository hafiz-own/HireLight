# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (6 Dec 2026)

- Foundation, V-001, V-001b and V-002 are on `main`. The following are done but not merged; bitbyte decides:
  - V-003 (`feat/vault-v003-questions`)
  - V-004 (`feat/vault-v004-any-file`)
  - V-005 (`feat/vault-v005-github`)
  - V-006 (`feat/vault-v006-sync-and-daily`)
  - V-007 (`feat/vault-v007-reader-and-search`, branched from V-006)
- **V-007-reader-and-search: done and committed** on `feat/vault-v007-reader-and-search` (18 tasks; D51).
  - **Embedding:** confirmed facts are embedded on confirm and edit. The embedded text is the fact, its parent entry's text and the tech, with nomic's `search_document:` / `search_query:` prefixes added in `llm.NomicEmbeddings`.
  - **Ollama down:** a confirm still lands, marked not searchable. `vault review`, `vault show` and `doctor` report the count, and `vault reindex [--all]` repairs it.
  - **Reader:** `ProfileReader.search(query, limit, kind=, min_score=, rerank=)` returns `FactHit` (new contract v1). The score is cosine plus 0.05 per query term naming the fact's skill or tech, capped at 0.15. `rerank=True` uses the `cheap` role. `facts_for_skill(name)` uses a one-way token match (bitbyte changed it after the first commit). `vault.api.reader()` and `vault search` are new.
  - **Filing:** `vault.api.file_proposal(component, kind, text, user_words, ...)` takes one fact per call, with the user's words as evidence, always `proposed`. The duplicate and conflict rules apply, and it waits up to 5 s for the lock. Review shows `| from <component>`, now for skills too.
  - **Fixed latent F-004 bug:** `SqliteStore` reads the index key `text_fields`, not `fields`. A store with embeddings would have embedded every item whole, the contact included. `open_store` now embeds only `search_text`, with a test.
  - **Live check passed** (Ollama nomic-embed-text, real profile fixture, no `kind` filter):
    - "Python backend API job" puts Text to Scene first, "C++ game developer" puts Space Invaders first, and "SQL database design role" puts Inventory first.
    - Scores 0.71 to 0.82, ahead of the nearest skill by 0.11 to 0.19.
    - The targets stay first with rerank on `cx/gpt-5.6-luna`, at about 1,000 tokens per search.
    - Details: `research/notes/2026-12-06_v007_live_check.md`.
  - **Offline:** `uv run pytest` 828 passed (12 deselected, live). `ruff check`, `ruff format --check` and `pre-commit` pass.
- **Carried over:**
  - The vault store in `data/` holds no facts yet, so the first real `vault reindex` and `vault search` run only once bitbyte confirms facts (the manual check was skipped).
  - `vault_lock`'s `_held` is per process, not per thread. A filing in the same process as a run skips the lock. Make it thread-local before the Orchestrator files from request threads (a `shortcut:` comment in `lock.py`).
  - Skill boost breadth: a single query word matches any longer skill or tech name containing it ("design" matches "Relational Database Design"); accepted (D51).
  - Rerank costs about 1K tokens per search; it is off by default.
  - From V-006:
    - `TOKENS_PER_REPO` (21,500) understates small batches (one repo costs about 63K).
    - The weak GitHub bullet ("Repository URL: ...").
    - A `ConfigError` inside a daily run exits 1 without a saved report.
  - V-008: repeated runs, the second sample CV, a meaning-based matching pass (V-007's search can serve it); the eval harness does not save per-case outputs.
  - Known V-003 to V-006 limits (see those specs).

## Next step

1. bitbyte decides on merging V-003 to V-007.
2. Next spec in `prd/01-profile-vault.md` section 6: `V-008-eval`. Start only when bitbyte names it, beginning with the interview. After V-008, the vault component is done once its eval meets the PRD thresholds.

## Prompt for the next session

```
We are building Rizzume (PUCIT Agentic AI Lab). V-007-reader-and-search is done and committed
on branch feat/vault-v007-reader-and-search (branched from feat/vault-v006-sync-and-daily;
V-003 to V-007 are unmerged). Read, in order: CLAUDE.md, research/SESSION.md, PRD.md,
prd/01-profile-vault.md, D51 in research/DECISIONS.md, and
specs/vault/V-007-reader-and-search/spec.md. Run `git status` and `uv run pytest` first.

Task: start V-008-eval with the interview (CLAUDE.md section 2, step 1).
Branch from feat/vault-v007-reader-and-search unless I say the earlier branches are merged.

Rules not in CLAUDE.md: ask interview questions and decisions with the AskUserQuestion
tool (a few per round, recommended option first); I approve a spec by asking for the plan,
a plan by approving plan mode; never import from conftest.py in tests (use fixtures); keep
Python blocks in spec/plan Markdown ruff-formatted; they/them for me in docs; check
installed versions and the LangChain docs MCP before using LangChain/LangGraph APIs; my
sandbox reaches OmniRoute (localhost:20128) and Ollama (localhost:11434) for live checks;
unit tests never reach Ollama (the autouse no_ollama fixture); the OmniRoute key is only in
.env, never print it; never use the shell's LANGSMITH_* key (D40/D41), and `unset
LANGSMITH_TRACING LANGSMITH_ENDPOINT LANGSMITH_AGENT_ID LANGSMITH_AGENT_ENVIRONMENT
LANGSMITH_API_KEY` before any scratch Python run outside pytest; GitHub calls only GET and
only on public repos for fixtures; live evals only at the end of a spec. Exclusions or
deferrals go at the top of your reply. At the next natural break, tell me to clear the
session and give me the next prompt (overwrite research/SESSION.md).
```
