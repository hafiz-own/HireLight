# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (6 Dec 2026)

- Foundation, V-001, V-001b and V-002 are on `main`. The following are done but not merged; bitbyte decides. Each branch is built on the one before it:
  - V-003 (`feat/vault-v003-questions`)
  - V-004 (`feat/vault-v004-any-file`)
  - V-005 (`feat/vault-v005-github`)
  - V-006 (`feat/vault-v006-sync-and-daily`)
  - V-007 (`feat/vault-v007-reader-and-search`)
  - V-008 (`feat/vault-v008-eval`)
  - V-009 (`feat/vault-v009-gaps`)
  - the rename to HireLight (`chore/rename-hirelight`, D54)
- **V-009-vault-gaps: done and committed** (D53; `research/notes/2026-12-06_v009_live.md`). It closed the gaps the guide found:
  - `vault export FILE [--confirmed-only]` and `vault import FILE` (PV-11): an import proposes every non-rejected fact through the duplicate and conflict rules and never overwrites the contact;
  - `vault connect github [--yes]` chooses and saves the repos;
  - `propose_entry` needs org and role (degree); a reworded entry at the one stored entry of an organisation gets a pointer;
  - `HIRELIGHT_CONFIG` from `.env`; a missing key is one line;
  - `eval --case NAME`;
  - the planted-conflict scorer matches in two passes: the old greedy match caused every "missed" conflict in V-008 and V-009. Re-scored, the planted case is 24/24 over 6 V-009 runs and 3/3 runs in V-008.
- **V-008-eval: done and committed.** The **Profile vault component is done**: every PRD section 7 row passes on `cx/gpt-5.6-luna` (D52; `research/notes/2026-12-06_v008_live_eval.md`).

  | row | result |
  |---|---|
  | No unconfirmed fact leaks | PASS (3 unit tests + gates) |
  | CV extraction, bitbyte | recall 1.00, precision 1.00, 9 runs |
  | CV extraction, second CV (Abdullah, PDF) | recall 1.00, precision 1.00, 3 runs |
  | Conflict detection | 1.00 (re-scored after the V-009 scorer fix; 0.92 as first scored), no overwrite |
  | GitHub summaries | judge 4.51 (final code, every gate) |
  | Question quality | PASS |
  | Tokens | vault 1,098,158 / 1,140,000; files 196,229 / 235,000; github 284,718 / 350,000 |

- **What V-008 built:**
  - **Harness, for every component:** `EvalSpec.repetitions` (through `evaluate(num_repetitions=)`), a worst-run column, `preflight`, per-case outputs in `data/evals/<component>/<ts>/<example>-<run>.json`, `Threshold.cases`, and `eval --all` with a `summary=` hook.
  - **Vault eval:**
    - per-case gold lists (`cv_gold.json`, `abdullah_gold.json`) and Abdullah's CV fixture (committed with his consent);
    - a bullet-only nomic matching pass (cosine >= 0.82);
    - the section 7 table (`evals/summary.py`);
    - an Ollama preflight.
  - **Fixes the live runs found** (D52 parts B to E):
    - read-cv skips sub-headings, link labels and bare handles;
    - `propose_contact` refuses non-URL links;
    - `propose_skills` refuses interests lines;
    - a question withdraws the same value its run just proposed (`storage.delete_fact`);
    - `case_passes` covers the CV-only cases;
    - conflicts are judged over all runs;
    - budgets: `.pdf` 78K, CV dataset 380K per run;
    - evals use a locked in-memory `SqliteStore` (`eval_store()`), after a parallel tool-call race crashed a GitHub run (part F);
    - a variant repo's entry is pointed at the stored project it copies (part G).
  - **Offline (after V-009):** `uv run pytest` 913 passed (12 deselected, live). `ruff check`, `ruff format --check` and `pre-commit` pass.
- **Guide:** `docs/vault-guide.md` explains how the vault works, every phase of an ingest and every command. Build the PDF with `pandoc docs/vault-guide.md -o docs/vault-guide.pdf --pdf-engine=xelatex --syntax-highlighting=tango` (46 pages).
- **Carried over:**
  - From the guide, still open: the fixture profile's skills use `details.group`, while the agent writes `category`; `propose_fact` can still store a bare top-level entry (a `shortcut:` comment).
  - The embedding pass made 0 pairs in 45 case-runs, so the 0.82 cut-off rests on two real paraphrases.
  - Restated note bullets still come in as new bullets.
  - The interests guard would refuse a real skills line containing "interest".
  - PDF link annotations are not read (the second CV's URLs).
  - `vault_lock` is per process (a `shortcut:` comment in `lock.py`).
  - `TOKENS_PER_REPO` understates small batches.
  - The weak GitHub bullet.
  - The daily `ConfigError` with no saved report.
  - Skill-boost breadth.
  - The vault store in `data/` holds no confirmed facts yet.

## Next step

1. bitbyte decides on merging V-003 to V-009.
2. Next component (PRD section 9, step 3): **Resume tailor** (`prd/02-resume-tailor.md`). Start only when bitbyte names it, with step 0, the agent shape (CLAUDE.md section 2).

## Prompt for the next session

```
We are building HireLight (PUCIT Agentic AI Lab). The Profile vault component is done:
V-009-vault-gaps is committed on branch feat/vault-v009-gaps and every PRD section 7 row passes
(V-003 to V-009 are unmerged, each branched from the one before). Read, in order: CLAUDE.md,
research/SESSION.md, PRD.md, prd/02-resume-tailor.md, and the vault contracts it touches
(prd/01-profile-vault.md sections 3 and 4: reader(), file_proposal). Run `git status` and
`uv run pytest` first.

Task: start the Resume tailor with step 0, the agent shape (CLAUDE.md section 2), unless I say
otherwise. Branch from chore/rename-hirelight unless I say the earlier branches are merged.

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
only on public repos for fixtures; live evals only at the end of a spec, long ones in the
background with a cheap smoke check first. Exclusions or deferrals go at the top of your
reply. At the next natural break, tell me to clear the session and give me the next prompt
(overwrite research/SESSION.md).
```
