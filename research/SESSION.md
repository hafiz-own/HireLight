# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (7 Dec 2026)

- **Working folder:** `/data/Study/Current/AI_TAship/LABS/Lab10/rizzume` is the main working repo
  (bitbyte, 7 Dec). The previous handoff called it retired and named `~/HireLight` instead; that is
  superseded. `~/HireLight` is a second clone of the same GitHub repo (`hafiz-own/HireLight`, private).
  Its `feat/vault-v010-listing-skip` is stale at `c1b0c69`, and its `research/SESSION.md` holds the
  old prompt.
- **On `main` (GitHub):** Foundation, V-001 to V-009 and the rename to HireLight (D54), merged through
  PR #1. The Profile vault component is done (V-008, D52; V-009, D53).
- **V-010-listing-skip: done and committed** on `feat/vault-v010-listing-skip`, in this folder only and
  not pushed (`3be3837` to the handoff commit). bitbyte decides on pushing and merging. D55; notes
  `research/notes/2026-12-07_v010_release_timestamps.md` and `research/notes/2026-12-07_v010_live.md`.
  - **Why:** a repeat `vault ingest github` over 29 unchanged repos sent 178 GitHub requests (bitbyte's log).
  - **What:**
    - A ticked repo whose listing `pushed_at`, `updated_at` and `default_branch` equal the values saved
      at its last read gets one `/releases` GET instead of a six-GET download, and is skipped
      (`unchanged since <date> (listing)`) when its releases line matches too.
    - A hash skip saves the new values on the same record and keeps its date.
    - The CLI passes its login and listing to `ingest_github`, so each is sent once per command.
    - `--force` reads everything.
  - **Why the releases GET:** a GET-only check on bitbyte's three public repos with releases could
    not tell whether a release on an existing tag moves either timestamp.
  - **Live** (scratch copy of `~/HireLight/data`, GET only, no model call):

    | run | GitHub requests | tokens |
    |---|---|---|
    | migration run | 176 | 0 |
    | then `sync` | **31** | 0 |
    | then `ingest --yes` | **31** | 0 |

  - **Offline:** `uv run pytest` 939 passed (12 deselected, live). `ruff check`, `ruff format --check`
    and `pre-commit` pass. The guide PDF builds (46 pages).
- **Data stores (left as they are, bitbyte's choice, 7 Dec):**
  - `~/HireLight/data` holds the real GitHub store: 29 source records, the saved ticks, 162 facts.
  - This folder's `data/` has 57 facts and no GitHub records or ticks, so `vault ingest github` run
    here would read every repo with the model again (about 508K tokens on 6 Dec). Point
    `HIRELIGHT_DATA_DIR` at `~/HireLight/data`, or move it, before any GitHub command here.
- **Carried over:**
  - **The first V-010 run on a pre-V-010 store migrates once:** about 176 GETs, hash skips, 0 tokens.
    On that run the checklist still says "0 probably unchanged, about 623,500 tokens", because the old
    records have no `updated_at`. Accept it; the hash check spends no tokens on unchanged repos.
  - V-010 was not checked live with a real change (a push or a release); that needs a write. Offline
    tests cover it. Wall-clock time was not measured.
  - ETag conditional requests are deferred (D55).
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

1. bitbyte decides on pushing and merging `feat/vault-v010-listing-skip`, and where the data store lives.
2. Then the next component (PRD section 9, step 3): **Resume tailor** (`prd/02-resume-tailor.md`).
   Start only when bitbyte names it, with step 0, the agent shape (CLAUDE.md section 2).

## Prompt for the next session

```
We are building HireLight (PUCIT Agentic AI Lab). The working repo is
/data/Study/Current/AI_TAship/LABS/Lab10/rizzume (not the ~/HireLight clone). The Profile vault
component is done; V-010 (skip unchanged GitHub repos from the listing) is committed on
feat/vault-v010-listing-skip, not yet pushed or merged. Read, in order: CLAUDE.md,
research/SESSION.md, PRD.md, prd/02-resume-tailor.md, and the vault contracts it touches
(prd/01-profile-vault.md sections 3 and 4: reader(), file_proposal). Run `git status` and
`uv run pytest` first.

Task: start the Resume tailor with step 0, the agent shape (CLAUDE.md section 2), unless I say
otherwise. Ask me first which branch to start from (main, or V-010 if I have merged it).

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
