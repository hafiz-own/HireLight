# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (4 Dec 2026)

- **Foundation is done** (F-001 to F-009).
- **V-001-cv-ingest is done** (`specs/vault/V-001-cv-ingest/`, D43 and its addendum, notes `2026-12-04_v001_api_check` and `2026-12-04_v001_live_eval`). 338 offline tests pass and ruff is clean. The live `rizzume vault eval` (run 5, pinned `cx/gpt-5.6-luna`) passes: recall 0.99, precision 0.99, all hard gates.
  - The vault deep agent has six validated tools: `classify_document`, `propose_fact`, `find_facts`, `ask_question`, `ignore_item` and `propose_contact`. Sources (`/sources/`) and skills (`/skills/`) are read-only, there are call limits, and the general-purpose subagent is off (a harness profile under the model's own key).
  - `IngestReport` v1 is a shared contract. `vault ingest [--force]`, `vault show` and `vault eval` work. Re-ingesting the same bytes is skipped.
- **Open points for later specs:**
  - The memory flow (`suggest_memory`, `/memories/AGENTS.md` StoreBackend route with `namespace=lambda rt: (...)`, "save as rule", `vault remember`) is part of **V-002** (D43).
  - V-008 adds the second sample CV, repeated eval runs, and a meaning-based second matching pass (embeddings or judge) for unmatched facts.
  - Cost: one CV ingest takes 73K to 240K tokens (every turn resends the CV and tool history). The eval takes about 730K. The `.tex` run used 29 of the 40 allowed model calls. Worth a look before V-008 (for example the CV text in the first message, or fewer turns).
  - `.env` has no `LLM_EVAL_MODEL`. Evals were run with `LLM_EVAL_MODEL=cx/gpt-5.6-luna` in the command's environment. bitbyte may add it to `.env`.
  - Original images in `/sources/` need a vision-capable model (V-004).
- **Known limits carried over:**
  - Tectonic can't compile Jake's template (D21 reopened for T-001).
  - MCP is deferred (needs `fastmcp`).
  - PII masking is regex-only.

## Next step

V-002-review-flow (`prd/01-profile-vault.md` section 6): interview, then spec, then stop for approval (CLAUDE.md section 2). It includes the memory flow (D43).

## Prompt for the next session

```
We are building Rizzume (PUCIT Agentic AI Lab). Foundation (F-001..F-009) and V-001-cv-ingest
are done. Read, in order: CLAUDE.md, PRD.md, prd/01-profile-vault.md (sections 4.1 and 6),
research/SESSION.md, D42-D43 (with the D43 addendum) in research/DECISIONS.md, and
specs/vault/V-001-cv-ingest/spec.md. Skim src/rizzume/components/vault/ (tools.py, api.py,
agent.py, cli.py), storage/profile.py and contracts/profile.py only for the APIs V-002 will use.

Task: V-002-review-flow, steps 1-2 only (CLAUDE.md section 2): interview me a few questions at
a time (AskUserQuestion) about confirm / edit / reject in the CLI, preferences (`vault prefs`),
and the memory flow moved here by D43 (`suggest_memory`, `/memories/AGENTS.md` StoreBackend,
y / n / edit at the end of `vault ingest`, "save as rule", `vault remember`, tests that only
vault code writes AGENTS.md and that it holds no user facts), plus edge cases, judgment
criteria and what is out of scope. Then write specs/vault/V-002-review-flow/spec.md from
specs/TEMPLATE-spec.md with exact acceptance checks, and stop for my approval. Check installed
deepagents/langchain versions and the LangChain docs MCP before naming any API.

Rules not in CLAUDE.md: never import from conftest.py in tests (use fixtures); keep Python
blocks in spec/plan Markdown ruff-formatted; they/them for me in docs; my sandbox reaches
OmniRoute (localhost:20128) and Ollama (localhost:11434) for live checks; the OmniRoute key
is only in .env, never print it; never use the shell's LANGSMITH_* key (D40/D41). Exclusions
or deferrals go at the top of your reply. At the next natural break, tell me to clear the
session and give me the next prompt (overwrite research/SESSION.md).
```
