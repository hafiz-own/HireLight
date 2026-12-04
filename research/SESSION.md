# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (4 Dec 2026)

- **Foundation is done** (F-001 to F-009). **V-001-cv-ingest**, **V-001b-vault-cost** and **V-002-review-flow** are on `main`.
- **V-003-questions is committed on branch `feat/vault-v003-questions`** (not merged yet; bitbyte decides). Spec, plan and tasks are in `specs/vault/V-003-questions/`; decision D47 with its outcome; notes `2026-12-04_v003_api_check` and `2026-12-04_v003_live_eval`. 534 offline tests pass; ruff and pre-commit are clean.
  - **Contracts:** `VaultQuestion` v2 (`kind` conflict / ambiguity, `field`, `options: list[QuestionOption]`, `chosen_option`, `dismiss_reason`); option 0 always keeps the stored fact and is the staleness snapshot; v1 questions are read as v2.
  - **Code guard** (`conflicts.py`, called from `tools._record`):
    - same entry = experience org (bare words, fuzzy >= 85) + role (loose-exact); education org + degree; project name;
    - compares dates (month names and "present" folded), cgpa, link;
    - a clash files one question per detail and stores no second entry; its bullets go under the stored entry.
  - **Agent side:**
    - `ask_question(kind, options)`, with option quotes checked in code;
    - never re-ask (same text, or same field and new value, any status);
    - a value offered in an open question cannot also be proposed;
    - a new bullet >= 85 similar to a bullet under the same entry is refused with a pointer, and code never merges (D46);
    - the `conflict-check` skill;
    - the first message names that skill when facts are stored.
  - **Answering** (`questions.py`, plain Python):
    - `open_questions`, `answer(option= | text=)`, `dismiss`, `add_user_fact`;
    - a picked option edits the fact through `review.edit` and adds the option's evidence; the fact keeps its status;
    - stale questions refuse options other than 1.
  - **CLI:** `vault questions` (walk; save-as-rule after each answer, default no, origin `questions`), `--list`, `vault answer --option/--text`, `vault dismiss --reason`. `vault review` and `vault show` print `N open questions`.
  - **Cost:** the fixed prompt is 4,233 tokens (ceiling 4,350). The planted note budget is 70K (measured 56,757).
  - **Live eval** (one run, 280,083 tokens): recall 1.00, precision 0.96, every hard gate passes **except `conflicts_found` 3/4**. The agent asked the dates itself and missed "about 40 students"; the manual run before it found 4/4. bitbyte accepted this as a known gap, with repeated runs in V-008.
- **Open points for later specs:**
  - **V-008:**
    - repeated eval runs, including the conflict case;
    - the second sample CV;
    - a meaning-based matching pass;
    - `skill_links` varies (0.78 to 0.97).
  - **Known V-003 limits:**
    - an agent conflict reworded is asked twice;
    - when one entry has two differing details, answering the first question's new value makes the second stale (type or dismiss only);
    - a restatement scoring under 85 still comes in as a new bullet;
    - the `--force` re-ingest manual step was not run live.
  - **Eval harness:** it does not save per-case outputs, so failures are known only from gate comments. Worth adding later.
  - **`as_subagent()`:** callers must pass a `VaultRun` context.
  - **Interactive commands** (`vault review`, `vault questions`): tested only through CliRunner. bitbyte may want to try them in a terminal.
  - **V-007:** embedding confirmed facts.
  - **Eval commands:** run evals with `LLM_EVAL_MODEL=cx/gpt-5.6-luna` in the command's environment, and manual ingests also with `LLM_MODEL_MAIN=cx/gpt-5.6-luna`.
- **Known limits carried over:**
  - Tectonic can't compile Jake's template (D21 reopened for T-001).
  - MCP is deferred.
  - PII masking is regex-only.
  - Images need a vision model (V-004).

## Next step

bitbyte decides whether to merge `feat/vault-v003-questions` into `main`. Then **V-004-any-file** (`prd/01-profile-vault.md` section 6): interview, then spec, then stop for approval (CLAUDE.md section 2).

## Prompt for the next session

```
We are building Rizzume (PUCIT Agentic AI Lab). Foundation (F-001..F-009), V-001-cv-ingest,
V-001b-vault-cost, V-002-review-flow and V-003-questions are done (V-003 on branch
feat/vault-v003-questions unless merged). Read, in order: CLAUDE.md, PRD.md,
prd/01-profile-vault.md (sections 2, 4, 4.1, 5, 6 and 7), research/SESSION.md, D42-D47 in
research/DECISIONS.md, and specs/vault/V-003-questions/spec.md for what exists. Read
src/rizzume/components/vault/ (tools.py, conflicts.py, questions.py, agent.py, api.py,
cli.py, skills/) and src/rizzume/connectors/files.py, since V-004 builds on them.

Task: V-004-any-file, steps 1-2 only (CLAUDE.md section 2): reason about arbitrary files
(certificate image, transcript, project doc, notes), each yielding the expected kinds of
facts or an "ignored, because..." line. Interview me a few questions at a time
(AskUserQuestion), then write specs/vault/V-004-any-file/spec.md from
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
