# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (4 Dec 2026)

- **Foundation is done** (F-001 to F-009). **V-001-cv-ingest is done** (D43).
- **V-001b-vault-cost is done** (`specs/vault/V-001b-vault-cost/`, D45 and its addendum, notes `2026-12-04_v001b_baseline` and `2026-12-04_v001b_live_eval`). 357 offline tests pass; ruff and pre-commit are clean.
  - **New tools:** `propose_entry` (an entry and all its bullets; code sets `part_of`) and `propose_skills` (one skills line). `propose_fact` stays for single facts.
  - **Same text:** all three proposing tools add the quote as evidence to a stored fact with the same kind, parent and text, instead of refusing.
  - **Fewer tools shown:** the model sees only `read_file`, `grep` and the 8 vault tools. `ls`, `write_file`, `edit_file`, `delete` and `glob` are hidden through the harness profile's `excluded_tools`; `FilesystemPermission` is still the guard.
  - **CV in the first message:** the document text arrives in the first message, inside `<document>` tags.
  - **`IngestReport` v2:** per document `model_calls`, `tool_calls`, `input_tokens` and `output_tokens`, counted even for incomplete runs (`RunCounter` in `api.py`).
  - **Cost gates:** a hard eval gate `tokens_ok` (`.tex` <= 80K, PDF <= 60K) and an offline ceiling test (fixed prompt <= 3,800; now 3,725). `tiktoken` is a dev dependency.
  - **Live results:** PDF 35.8K and `.tex` 46.5K tokens in 6 model calls each. Two eval runs used 179,774 and 174,255 tokens (was 728,469), both with recall 1.00, precision 0.98 and every hard gate passing (`skill_links` 0.78, then 0.97).
- **Open points for later specs:**
  - The memory flow (`suggest_memory`, the `/memories/AGENTS.md` StoreBackend route, "save as rule", `vault remember`) is part of **V-002** (D43).
  - **V-008:**
    - the second sample CV, repeated eval runs, and a meaning-based second matching pass;
    - `skill_links` varies between runs (0.78, then 0.97; reported only);
    - wording drift between formats (for example the interests line) can still make one extra fact when the agent skips `existing_fact_id`.
  - `.env` has no `LLM_EVAL_MODEL`. Evals run with `LLM_EVAL_MODEL=cx/gpt-5.6-luna` set in the command's environment.
  - Original images in `/sources/` need a vision-capable model (V-004).
- **Known limits carried over:**
  - Tectonic can't compile Jake's template (D21 reopened for T-001).
  - MCP is deferred (needs `fastmcp`).
  - PII masking is regex-only.
- **Incident:** V-001b scratch scripts first ran with the shell's `LANGSMITH_TRACING=true` and may have sent traces, including CV text, with the shell's key (D40). bitbyte may want to check that LangSmith workspace and delete those traces. Scratch runs must `unset LANGSMITH_*` first.

## Next step

V-002-review-flow (`prd/01-profile-vault.md` section 6): interview, then spec, then stop for approval (CLAUDE.md section 2).

## Prompt for the next session

```
We are building Rizzume (PUCIT Agentic AI Lab). Foundation (F-001..F-009), V-001-cv-ingest
and V-001b-vault-cost are done. Read, in order: CLAUDE.md, PRD.md, prd/01-profile-vault.md
(sections 4, 4.1, 6 and 7), research/SESSION.md, D42-D45 in research/DECISIONS.md, and
specs/vault/V-001-cv-ingest/spec.md plus specs/vault/V-001b-vault-cost/spec.md for what
exists. Read src/rizzume/components/vault/ (tools.py, agent.py, api.py, cli.py) and
src/rizzume/storage/ (facts, profile, ProfileReader), since V-002 builds on them.

Task: V-002-review-flow, steps 1-2 only (CLAUDE.md section 2): confirm, edit and reject
facts in the CLI (`vault review`), preferences, and the memory flow (suggest_memory,
/memories/AGENTS.md read-only for the agent, "save as rule", `vault remember`, D43).
Interview me a few questions at a time (AskUserQuestion), then write
specs/vault/V-002-review-flow/spec.md from specs/TEMPLATE-spec.md with exact acceptance
checks, and stop for my approval. Check installed deepagents/langchain versions and the
LangChain docs MCP before naming any API.

Rules not in CLAUDE.md: never import from conftest.py in tests (use fixtures); keep Python
blocks in spec/plan Markdown ruff-formatted; they/them for me in docs; my sandbox reaches
OmniRoute (localhost:20128) and Ollama (localhost:11434) for live checks; the OmniRoute key
is only in .env, never print it; never use the shell's LANGSMITH_* key (D40/D41), and
`unset LANGSMITH_TRACING LANGSMITH_ENDPOINT LANGSMITH_AGENT_ID LANGSMITH_AGENT_ENVIRONMENT
LANGSMITH_API_KEY` before any scratch Python run outside pytest; run the live eval only at
the end of a spec (it is expensive). Exclusions or deferrals go at the top of your reply.
At the next natural break, tell me to clear the session and give me the next prompt
(overwrite research/SESSION.md).
```
