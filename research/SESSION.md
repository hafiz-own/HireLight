# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (7 Dec 2026, after V-011)

- **Working folder:** `/data/Study/Current/AI_TAship/LABS/Lab10/hirelight` (renamed from
  `LABS/Lab10/rizzume` on 7 Dec, D56). All work happens here. `~/HireLight` is only bitbyte's testing
  copy of the same GitHub repo (`hafiz-own/HireLight`, private); nothing is built there.
- **On `main` (GitHub):** Foundation, V-001 to V-009 and the rename to HireLight (D54), merged through
  PR #1. The Profile vault component is done (V-008, D52; V-009, D53).
- **V-010-listing-skip: done and pushed** on `feat/vault-v010-listing-skip` (D55), not merged.
  An unchanged run over 29 repos sends 31 GitHub requests instead of 178.
- **V-011-search-words: done and committed** on `feat/vault-v011-search` (branched from V-010), not
  pushed (`13405cf` to `b3aa5cb` and the handoff commit). D57, D58; notes
  `research/notes/2026-12-07_v011_search_misses.md` (measurements) and `..._v011_live.md`.
  - **Why:** in bitbyte's testing store (162 confirmed, embedded facts), `vault search` missed
    `matrix`, `dotfiles` and `portal`, and always printed 5 unrelated hits.
  - **What:**
    - the search text holds `repo: <name>` for a GitHub link;
    - each query word in a fact's search text adds 0.15 (cap 0.30);
    - a word found in no fact is matched as a typo (6+ letters, OSA distance 1, 2 from 9 letters);
    - every confirmed fact is scored, not just the 15 nearest (found on the first live run);
    - `ProfileReader.no_close_match`: no query word and similarity < 0.70, so the CLI prints
      `No close match (best: ...)`. It replaces the spec's default min score (bitbyte), because no
      single score separated real hits (from 0.59) from absent topics (up to 0.81 boosted);
    - the not-searchable count includes outdated search text, so old stores are told to reindex.
  - **Live** (scratch copy of `~/HireLight/data`, Ollama only): after `vault reindex` (99 facts
    re-embedded), all 9 real queries give the right top hit, and kubernetes, blockchain,
    accounting and photoshop print `No close match`. The scores equal the simulation.
    `pytest -m live tests/storage/test_search_live.py`: 6 passed.
  - **Offline:** `uv run pytest` 958 passed (12 deselected). `ruff check`, `ruff format --check` and
    `pre-commit` pass. The guide PDF builds (47 pages).
  - **For bitbyte's testing copy:** after pulling, run `uv run hirelight vault reindex` once
    (99 facts get the repo name).
  - **Later (D58):** job-shaped retrieval (per-requirement matching, aliases, a recall eval on real
    JDs) goes in tailor T-003; a read-only vault chat subagent in O-001. The V-011 values come from
    one profile and 15 queries, so T-003's eval is where they get checked again.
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

1. bitbyte decides on pushing and merging `feat/vault-v010-listing-skip` and `feat/vault-v011-search`
   (V-011 sits on top of V-010), and where the data store lives.
2. Then the next component (PRD section 9, step 3): **Resume tailor** (`prd/02-resume-tailor.md`).
   Start only when bitbyte names it, with step 0, the agent shape (CLAUDE.md section 2).

## Prompt for the next session

```
We are building HireLight (PUCIT Agentic AI Lab). The working repo is
/data/Study/Current/AI_TAship/LABS/Lab10/hirelight (~/HireLight is only my testing copy). The Profile vault
component is done; V-010 (skip unchanged GitHub repos, pushed) and V-011 (search finds repos
by name and exact words, committed on feat/vault-v011-search, on top of V-010) are not merged. Read, in order: CLAUDE.md,
research/SESSION.md, PRD.md, prd/02-resume-tailor.md, and the vault contracts it touches
(prd/01-profile-vault.md sections 3 and 4: reader(), file_proposal). Run `git status` and
`uv run pytest` first.

Task: start the Resume tailor with step 0, the agent shape (CLAUDE.md section 2), unless I say
otherwise. Ask me first which branch to start from (main, or V-011 if I have merged it).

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
