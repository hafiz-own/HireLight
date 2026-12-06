# Session handoff

Overwritten at every session break. It holds the state and the prompt for the next session.

## Status (7 Dec 2026)

- **All work so far is on `main`:** Foundation, V-001 to V-009 and the rename to HireLight (D54), merged through PR #1 (`chore/rename-hirelight`). The repo is `hafiz-own/HireLight` (private). The working copy is now `~/HireLight`; the old folder `LABS/Lab10/rizzume` is retired.
- **The Profile vault component is done** (V-008, D52): every PRD section 7 row passes on `cx/gpt-5.6-luna`. V-009 closed the gaps the guide found (D53).
- **New request (bitbyte, 7 Dec), not yet a spec: V-010, skip unchanged GitHub repos from the listing.**
  - **Today:** a repeat `vault ingest github` downloads every ticked repo (about 6 GETs each: metadata, languages, README, commits x2, releases) and only then skips the unchanged ones by content hash (`_ingested_before`, `content_sha256`). It costs no model tokens, but it is slow. `checklist.probably_unchanged` already guesses from `pushed_at`, but nothing acts on it.
  - **Proposal:** skip the download when the listing's `pushed_at` **and** `updated_at` both equal the values recorded when the repo was last read. `pushed_at` covers README, commits and languages. `updated_at` covers description, topics, homepage and archived, which change without a push. A false "changed" only costs the GETs, because the hash check still decides. `--force` reads everything.
  - **To verify live before relying on it (GET only, a public repo):** does publishing a release on an existing tag change `updated_at` or `pushed_at`? If neither, the spec must cover releases another way, for example one cheap releases GET per skipped repo.
  - **Code touched:**
    - `RepoListing` gains `updated_at`;
    - `_repo_document` puts `updated_at` in the metadata, and `_record_source` saves it;
    - the GitHub ingest (`api.py` around line 304) drops the matching repos before `github.fetch`, reported as skipped "unchanged since <date> (listing)";
    - `probably_unchanged` uses the same rule, so the checklist's cost line matches.
  - **Migration:** repos read before V-010 have no recorded `updated_at`, so the first run reads them once more.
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

1. **V-010** (above): the interview, then the spec, plan, tasks, implement and verify, as CLAUDE.md section 2 says.
2. Then the next component (PRD section 9, step 3): **Resume tailor** (`prd/02-resume-tailor.md`). Start only when bitbyte names it, with step 0.

## Prompt for the next session

```
We are building HireLight (PUCIT Agentic AI Lab). The Profile vault component is done and
everything is merged on main (repo ~/HireLight). Read, in order: CLAUDE.md,
research/SESSION.md, PRD.md, prd/01-profile-vault.md, then
src/hirelight/connectors/github.py, src/hirelight/components/vault/checklist.py and the GitHub
ingest in src/hirelight/components/vault/api.py. Run `git status` and `uv run pytest` first.
Work on branch feat/vault-v010-listing-skip.

Task: spec V-010, skip unchanged GitHub repos from the listing (SESSION.md "New request").
Start with the interview. Settle first, with one GET-only live check on a public repo of
mine, whether a release published on an existing tag changes the repo's updated_at or
pushed_at, so the skip can never miss a change.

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
