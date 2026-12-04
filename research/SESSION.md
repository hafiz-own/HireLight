# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (4 Dec 2026)

- **Foundation is done** (F-001 to F-009, 270 offline tests, ruff clean).
- **Profile vault step 0 is done:** D42 in `research/DECISIONS.md`, section 4.1 of `prd/01-profile-vault.md`, research in `research/notes/2026-12-04_vault_agent_shape.md`. The shape:
  - a deep agent, one run per `SourceDocument`, with skills only until V-005;
  - a read-only `/sources/` FilesystemBackend, a `/memories/AGENTS.md` StoreBackend (how-to-work notes only) and StateBackend scratch;
  - the agent never writes memory: it calls `suggest_memory`, and the user approves y / n / edit, or saves a rule themselves ("save as rule", `vault remember`);
  - proposal tools validated in code, and `find_facts` for conflicts;
  - no `interrupt_on`, and call limits on every run.
- **Open points for later specs:**
  - The call that switches off the general-purpose subagent goes through `HarnessProfile` (beta). Check it in the first spec that builds the agent.
  - Which spec builds the memory flow (`suggest_memory`, "save as rule", `vault remember`) is settled in the V-001 or V-002 interview.
  - Original images in `/sources/` need a vision-capable `main` model through OmniRoute (the same multimodal risk that ruled out raw PDFs). Check it live in V-004, or use a separate vision call there.
  - The `StoreBackend` namespace for `user_id` (namespace factory over the runtime) is not checked yet. Check it in the first spec that builds the agent.
- **Known limits carried over:**
  - Tectonic can't compile Jake's template (D21 reopened for T-001).
  - MCP is deferred (needs `fastmcp`).
  - PII masking is regex-only.

## Next step

V-001-cv-ingest (`prd/01-profile-vault.md` section 6): interview, then spec, then stop for approval (CLAUDE.md section 2).

## Prompt for the next session

```
We are building Rizzume (PUCIT Agentic AI Lab). Foundation (F-001..F-009) is done and the
Profile vault agent shape is decided (D42). Read, in order: CLAUDE.md, PRD.md,
prd/01-profile-vault.md (especially section 4.1), research/SESSION.md, D37-D42 in
research/DECISIONS.md and research/notes/2026-12-04_vault_agent_shape.md. Skim src/rizzume/
(contracts/profile.py, contracts/documents.py, storage/profile.py, connectors, llm.py,
testing.py, evals) only for the APIs V-001 will use.

Task: V-001-cv-ingest, steps 1-2 only (CLAUDE.md section 2): interview me a few questions at
a time (AskUserQuestion) about behaviour, inputs, outputs, edge cases, the hand-checked fact
list for my CV fixture (fixtures/master/), judgment criteria and what is out of scope; then
write specs/vault/V-001-cv-ingest/spec.md from specs/TEMPLATE-spec.md with exact acceptance
checks, and stop for my approval. Check installed deepagents/langchain versions and the
LangChain docs MCP before naming any API.

Rules not in CLAUDE.md: never import from conftest.py in tests (use fixtures); keep Python
blocks in spec/plan Markdown ruff-formatted; they/them for me in docs; my sandbox reaches
OmniRoute (localhost:20128) and Ollama (localhost:11434) for live checks; the OmniRoute key
is only in .env, never print it; never use the shell's LANGSMITH_* key (D40/D41). Exclusions
or deferrals go at the top of your reply. At the next natural break, tell me to clear the
session and give me the next prompt (overwrite research/SESSION.md).
```
