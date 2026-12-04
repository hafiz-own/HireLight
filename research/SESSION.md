# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (5 Dec 2026)

- Foundation, V-001, V-001b and V-002 are on `main`. V-003 (`feat/vault-v003-questions`) and V-004 (`feat/vault-v004-any-file`) are done but not merged; bitbyte decides.
- **V-005-github: spec approved** (steps 1-2 done) on `feat/vault-v005-github`, cut from the V-004 branch.
  - Spec: `specs/vault/V-005-github/spec.md` (Approved, Draft v2).
  - Decision D49: part A holds bitbyte's answers, part B the spec details Claude chose, approved with the spec.
  - Research notes: `2026-12-05_v005_github_access` (access options, REST checks, interview, spec review) and `2026-12-05_v005_api_check` (deepagents 0.7.44 subagent internals). `RESOURCES.md` and the vault PRD are updated.
- **Key points of V-005:**
  - **GitHub access:**
    - Code reads GitHub with a GET-only `httpx` client. `httpx` becomes a direct dependency.
    - The token is `GITHUB_TOKEN` (read-only) from `.env`, falling back to `gh auth token`.
    - The agent has no GitHub tool.
  - **Repo choice:** `vault ingest github` shows a numbered checklist:
    - public non-forks are ticked at first, private repos unticked, and forks can't be ticked;
    - a cost line shows before you accept, and the ticks are saved in `data/`;
    - `--yes`, `--repos` and `--force` are the script options.
  - **Runs:**
    - Each batch of at most 8 repos is one combined source document, and every code-built line starts with the repo name.
    - The main agent gets an index of the batch and calls the `repo-reader` subagent: `tools=[]`, its own call limits 10 / 20, the `read-github-repo` skill, and a `RepoReport` structured reply.
    - The subagent is added to GitHub runs only, so file runs keep the 4,600-token prompt ceiling.
  - **Contracts:** `IngestReport` v4 -> v5, with `document_type` gaining `github`. `classify_document` keeps its six types.
  - **Eval:** `vault eval --dataset github` runs on 14 saved public repos (13 read, `dotfiles` skipped as a fork). The judge averages over 10 kept repos. The token budget and the per-repo cost figure come from a manual run plus about 25%, approved by bitbyte.
- **Open for the plan:**
  - how a subagent that hits its call limit reports back to the main run (the spec expects the main run to go on);
  - confirming that `RunCounter` callbacks reach the subagent;
  - the empty-repository response of `/commits` (409, not seen live).
- **Carried over:**
  - V-008: repeated runs, the second sample CV, and a meaning-based matching pass.
  - The eval harness does not save per-case outputs.
  - Known V-003 and V-004 limits (see those specs).

## Next step

V-005 step 3: in plan mode, write `specs/vault/V-005-github/plan.md` and stop for approval. Then step 4, `tasks.md`.

## Prompt for the next session

```
We are building Rizzume (PUCIT Agentic AI Lab). V-005-github's spec is approved on branch
feat/vault-v005-github (cut from feat/vault-v004-any-file; V-003 and V-004 are not merged).
Read, in order: CLAUDE.md, research/SESSION.md, specs/vault/V-005-github/spec.md, D49 in
research/DECISIONS.md, research/notes/2026-12-05_v005_api_check.md and
2026-12-05_v005_github_access.md, prd/01-profile-vault.md sections 4 and 4.1. Read the code
the plan touches: src/rizzume/components/vault/ (api.py, agent.py, tools.py, text.py,
cli.py, evals/files_spec.py), src/rizzume/connectors/ (base.py, files.py, registry.py),
src/rizzume/config.py, the doctor command, and src/rizzume/contracts/vault.py.

Task: V-005 step 3 only (CLAUDE.md section 2): in plan mode, write
specs/vault/V-005-github/plan.md (files to add or change, functions and models, contracts
with version bumps, test list mapped to every acceptance check, httpx as a new direct
dependency with the reason), and stop for my approval. Before naming any deepagents or
langchain API, check the installed versions and the LangChain docs MCP, and settle the
plan-time open points in research/SESSION.md (subagent limit error path, callbacks reaching
the subagent) with a small scratch check if needed.

Rules not in CLAUDE.md: never import from conftest.py in tests (use fixtures); keep Python
blocks in spec/plan Markdown ruff-formatted; they/them for me in docs; my sandbox reaches
OmniRoute (localhost:20128) and Ollama (localhost:11434) for live checks; the OmniRoute key
is only in .env, never print it; never use the shell's LANGSMITH_* key (D40/D41), and
`unset LANGSMITH_TRACING LANGSMITH_ENDPOINT LANGSMITH_AGENT_ID LANGSMITH_AGENT_ENVIRONMENT
LANGSMITH_API_KEY` before any scratch Python run outside pytest; GitHub calls only GET and
only on public repos for fixtures; run live evals only at the end of a spec (they are
expensive), with LLM_EVAL_MODEL=cx/gpt-5.6-luna (and LLM_MODEL_MAIN=cx/gpt-5.6-luna for
manual ingests). Exclusions or deferrals go at the top of your reply. At the next natural
break, tell me to clear the session and give me the next prompt (overwrite
research/SESSION.md).
```
