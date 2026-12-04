# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (5 Dec 2026)

- Foundation, V-001, V-001b and V-002 are on `main`. V-003 (`feat/vault-v003-questions`) and V-004 (`feat/vault-v004-any-file`) are done but not merged; bitbyte decides.
- **V-005-github: plan approved** (steps 1-3 done) on `feat/vault-v005-github`, cut from the V-004 branch.
  - Spec: `specs/vault/V-005-github/spec.md` (approved).
  - Plan: `specs/vault/V-005-github/plan.md` (approved 5 Dec, with its five deviations from the spec text).
  - Decision D49 has a plan addendum.
  - `research/notes/2026-12-05_v005_api_check.md` holds the plan-time scratch check.
- **Settled at plan time** (scratch check on deepagents 0.7.44, langchain 1.5.2):
  - `RunCounter` callbacks reach the subagent, so its calls count in the batch.
  - With `exit_behavior="error"`, a subagent at its limit **fails the whole parent run**. The plan uses `"end"` for both repo-reader limits: the `task` reply is then the limit text, and the main run goes on.
  - The subagent's bound tools are `read_file`, `grep` and `RepoReport`, the structured-output tool.
  - Subagent skills use the shared backend, so `read-github-repo` lives in `github_skills/` behind a `/github-skills/` route that denies writes.
- **Other plan points to keep in mind:**
  - **Document types:** `FileDocumentType` has six values (the tool and `classify`); `DocumentType` has seven and is used on `DocumentResult` only.
  - **Contract:** `IngestReport` v5; `SchemaVersion5` is new; v3 and v4 reports read as v5.
  - **Token:** `GITHUB_TOKEN` is read from `.env` only, never from the shell.
  - **Unchanged repos:** tracked per repo by sha256. The checklist's "probably unchanged" uses `pushed_at`, so `q` fetches nothing.
  - **Evidence:** `source_ref` is the repo URL and `location` is `<owner/repo>, line N`. The eval's `sources` map uses the same key.
  - **API:** `ingest_github(repos=None, ..., connector=None)`. Tests and the eval pass `GitHubConnector(transport=github_replay(...))`.
  - **Scripted tests:** one `task` per turn, because the parent and the subagent share one fake script.
  - **Fixtures:** the 409 `/commits` response and the other edge responses are hand-made inside the tests.
  - **Still open:** the empty-repository response of `/commits` was never seen live; it is a hand-made fixture.
- **Carried over:**
  - V-008: repeated runs, the second sample CV, and a meaning-based matching pass.
  - The eval harness does not save per-case outputs.
  - Known V-003 and V-004 limits (see those specs).

## Next step

V-005 step 4: write `specs/vault/V-005-github/tasks.md` from the approved plan, then step 5: implement in order, tests first.

## Prompt for the next session

```
We are building Rizzume (PUCIT Agentic AI Lab). V-005-github's spec and plan are approved on
branch feat/vault-v005-github (cut from feat/vault-v004-any-file; V-003 and V-004 are not
merged). Read, in order: CLAUDE.md, research/SESSION.md, specs/vault/V-005-github/spec.md
and plan.md (the plan's five deviations from the spec text are approved), D49 with its plan
addendum in research/DECISIONS.md, research/notes/2026-12-05_v005_api_check.md. Read the
code the plan touches: src/rizzume/components/vault/ (api.py, agent.py, tools.py, text.py,
cli.py, manifest.py, evals/files_spec.py, evals/spec.py), src/rizzume/connectors/,
src/rizzume/config.py, src/rizzume/doctor.py, src/rizzume/testing.py,
src/rizzume/contracts/ (base.py, vault.py), and tests/components/vault/conftest.py.

Task: V-005 step 4, then step 5 (CLAUDE.md section 2). Write
specs/vault/V-005-github/tasks.md (small tasks in plan order), then implement them in order,
tests first. Start with `uv add httpx`, the contract bump and the connector with its
recorded fixtures (tests/fixtures/github/record.py, GET only, public repos only). Stop and
tell me if the plan turns out wrong. Do not run the manual live ingest or the live eval
until all offline tests pass; then bring me the budget and TOKENS_PER_REPO before they go
into github_spec.py.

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
