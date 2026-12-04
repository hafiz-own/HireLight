# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (4 Dec 2026)

- **Foundation is done:** F-001 to F-009 pass. `main` is at the F-009 feat commit.
- 270 tests pass offline; ruff and pre-commit are clean.
- **Last decisions:** D39 (eval harness), D40 (never use the shell's LangSmith key), D41 (LangSmith settings come only from `.env`).
- **Known limits:**
  - Tectonic can't compile Jake's template, which reopens D21 for T-001.
  - MCP is deferred (`langchain.mcp` needs `fastmcp`).
  - PII masking is regex-only.
  - The LangSmith key check is untested live.

## Next step

Component 1, Profile vault (`prd/01-profile-vault.md`), **step 0: decide the agent shape** with the user. CLAUDE.md section 2 step 0 covers the choice: deep agent, `create_agent`, a LangGraph workflow, or plain Python, along with subagents, skills, tools and memory.

- Record the decision in `research/DECISIONS.md` (D42) and in the vault PRD.
- Then stop. V-001-cv-ingest starts only when the user says so.

## Prompt for the next session

```
We are building Rizzume (PUCIT Agentic AI Lab). Foundation (F-001..F-009) is done and on main.
Read, in order: CLAUDE.md, PRD.md, prd/01-profile-vault.md, research/SESSION.md, and the
last rows of research/DECISIONS.md (D35-D41). Skim src/rizzume/ (contracts, storage,
connectors, approvals, evals, llm.py, testing.py) only for the APIs the vault will use.

Task: Profile vault, step 0 only (CLAUDE.md section 2): reason with me about the vault's
agent shape (deep agent vs create_agent vs LangGraph vs plain Python; subagents, skills,
tools, memory/backends, interrupt_on), checking the installed deepagents/langchain versions
and the LangChain docs MCP before naming any API. Ask me a few questions at a time
(AskUserQuestion). Record the decision as D42 in research/DECISIONS.md and in the vault PRD,
then stop. Do not start V-001.

Rules not in CLAUDE.md: never import from conftest.py in tests (use fixtures); keep Python
blocks in spec/plan Markdown ruff-formatted; they/them for me in docs; my sandbox reaches
OmniRoute (localhost:20128) and Ollama (localhost:11434) for live checks; the OmniRoute key
is only in .env, never print it; never use the shell's LANGSMITH_* key (D40/D41). Exclusions
or deferrals go at the top of your reply. At the next natural break, tell me to clear the
session and give me the next prompt (overwrite research/SESSION.md).
```
