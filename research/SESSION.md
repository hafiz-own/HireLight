# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (4 Dec 2026)

- Foundation, V-001, V-001b and V-002 are on `main`. V-003 is on `feat/vault-v003-questions`, not merged.
- **V-004-any-file is done** on `feat/vault-v004-any-file`, cut from the V-003 branch. Neither branch is merged; bitbyte decides.
  - Spec, plan and tasks are in `specs/vault/V-004-any-file/`. D48 records the decision and its outcome; the notes are `2026-12-04_v004_api_check` and `2026-12-04_v004_live_eval`.
  - 606 offline tests, ruff and pre-commit pass.
  - **Live files eval** (`vault eval --dataset files`, 7 cases): every quality gate passes. Tokens were over the first budgets (202,551). bitbyte raised them to the largest run plus about 25%: transcript 75K, project write-up 50K, PNG 40K, notes 40K, PDF certificate 35K, lecture notes 35K, someone else 15K; total 235K.
  - **Live CV eval:** recall 1.00, precision 0.97, 281,680 tokens. Only the known `conflicts_found` 3/4 gap remains (D47).
  - The fixed prompt is 4,499 tokens, against a 4,600 ceiling.
- **Open points for later specs:**
  - **V-008:** repeated runs, including the files eval: turn-count variance drives the token budgets. Also the second sample CV and a meaning-based matching pass.
  - **The eval harness doesn't save per-case outputs**, so the transcript's 8-call run could not be inspected. This is worth adding.
  - **Known V-004 limits:**
    - names sharing no word with the contact are always ignored, and any "Hafiz <someone>" document gets a name question;
    - scanned-PDF OCR is deferred;
    - the rendered certificate PNG is a clean image, easier than a phone photo.
  - The V-003 limits still apply (see that spec).
  - **V-005-github** is next in `prd/01-profile-vault.md` section 6.

## Next step

bitbyte decides whether to merge the V-003 and V-004 branches into `main`. Then **V-005-github**: interview, then the spec, then stop for approval (CLAUDE.md section 2).

## Prompt for the next session

```
We are building Rizzume (PUCIT Agentic AI Lab). Foundation, V-001..V-004 of the Profile
vault are done (V-003 and V-004 on branches feat/vault-v003-questions and
feat/vault-v004-any-file unless merged). Read, in order: CLAUDE.md, PRD.md,
prd/01-profile-vault.md (sections 2, 4, 4.1, 5, 6, 7), research/SESSION.md, D42-D48 in
research/DECISIONS.md, and specs/vault/V-004-any-file/spec.md for what exists. Read
src/rizzume/components/vault/ (tools.py, api.py, agent.py, vision.py, skills/) and
src/rizzume/connectors/ (base.py, files.py), since V-005 adds a GitHub connector and a
repo-reader subagent.

Task: V-005-github, steps 1-2 only (CLAUDE.md section 2): interview me a few questions at
a time (AskUserQuestion), then write specs/vault/V-005-github/spec.md from
specs/TEMPLATE-spec.md with exact acceptance checks, and stop for my approval. Check
installed deepagents/langchain versions and the LangChain docs MCP before naming any API.

Rules not in CLAUDE.md: never import from conftest.py in tests (use fixtures); keep Python
blocks in spec/plan Markdown ruff-formatted; they/them for me in docs; my sandbox reaches
OmniRoute (localhost:20128) and Ollama (localhost:11434) for live checks; the OmniRoute key
is only in .env, never print it; never use the shell's LANGSMITH_* key (D40/D41), and
`unset LANGSMITH_TRACING LANGSMITH_ENDPOINT LANGSMITH_AGENT_ID LANGSMITH_AGENT_ENVIRONMENT
LANGSMITH_API_KEY` before any scratch Python run outside pytest; run live evals only at the
end of a spec (they are expensive), with LLM_EVAL_MODEL=cx/gpt-5.6-luna (and
LLM_MODEL_MAIN=cx/gpt-5.6-luna for manual ingests). Exclusions or deferrals go at the top
of your reply. At the next natural break, tell me to clear the session and give me the
next prompt (overwrite research/SESSION.md).
```
