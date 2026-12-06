# Spec V-011: Search finds repos by name and exact words

| | |
|---|---|
| Status | Draft (7 Dec 2026) |
| Component | vault (`prd/01-profile-vault.md`) |
| Spec ID | V-011 |
| PRD refs | Vault PRD section 3 (`vault search`), PV-12 (reader and search, V-007) |
| Contracts touched | None (`FactHit` and `Fact` unchanged; the search text is a store-only key, D51) |
| Foundation touched | `storage/profile.py` (`search_text`, `ProfileReader.search` ranking, the "not searchable" count) |
| Decisions | D57 (this interview, `research/notes/2026-12-07_v011_search_misses.md`); D51 (what is embedded, when, `vault reindex`) |

## Goal

`vault search matrix`, `vault search dotfiles` and `vault search portal` return the right repo
first, and so do near-spellings such as "matirx". When nothing matches well, the CLI says so
instead of printing 5 unrelated facts. Every component that searches gets the same ranking.

## User stories

- As the user, I want to find a project by its repo name, because that is how I think of it.
- As the user, I want a fact that contains my exact word to beat facts that only mean something similar.
- As the user, I want "No close match" rather than five random facts when my search finds nothing.
- As the Resume tailor (later), I want search to find a project when a JD names its stack or the repo.

## Behaviour

### 1. The repo name is searchable

`search_text(fact, parent)` adds `repo: <name>` when the fact's `details.link`, or its parent's, is
a GitHub repo URL (`https://github.com/<owner>/<repo>`). `<name>` is the repo part with `_` and `-`
replaced by spaces: `dsa_portal` becomes `repo: dsa portal`, and `matrix` becomes `repo: matrix`.
Bullets get it through their parent, like the tech list today. The stored `Fact` doesn't change.

### 2. Query words count

`ProfileReader.search` keeps the vector similarity and the skill/tech boost. On top, each query word
that matches a word of the fact's search text adds a **word boost**:

- **Query words:** lower-cased and split on spaces and punctuation. Words under 3 letters and a small
  fixed list of English stop words ("the", "and", "for", "job", "role", ...) are ignored. The list is
  set in the plan.
- **Exact match:** the word appears as a whole word in the search text, case-insensitive.
- **Fuzzy match:** for query words of at least N letters, a search-text word whose `rapidfuzz`
  similarity is at least T counts too ("matirx" matches "matrix"). N and T are set in the plan by
  measurement, so that short words ("port", "java") don't match longer ones ("portal",
  "javascript").
- **Size:** the boost per word and the total cap are set in the plan by measuring bitbyte's 162
  confirmed facts (scratch copy of `~/HireLight/data`). The goal is the six acceptance queries below.

The score stays one number: the similarity plus the boosts. `FactHit` doesn't change.

### 3. Weak hits in the CLI

`vault search` gets a default `--min-score` (the value is measured in the plan). When no hit reaches
it, the CLI prints `No close match (best: 0.588 fact_e69cde67 ...)` with the best hit's score and
text, and exits 0. `--min-score 0` shows everything as before. `ProfileReader.search` keeps
`min_score=None` as its default, so other components choose their own cut-off.

### 4. Outdated search text

After V-011, facts embedded earlier carry an old search text. `count_unsearchable` (used by
`vault show`, `doctor`, review and the CLI hint) also counts confirmed facts whose stored
`search_text` differs from what `search_text` builds now. The line reads
`N facts are not searchable yet (or out of date): start Ollama, then run "vault reindex"`, and
`vault search` prints it too. `vault reindex` already re-embeds outdated facts. No read command
writes to the store.

## Edge cases and errors

- **A link that isn't a GitHub repo** (a demo site, a profile URL, no link at all): no `repo:` part.
- **A repo name that is also a common word** ("matrix", "portal"): it is still added; the word boost
  then favours that repo's facts, which is the point.
- **A query of only stop words or short words** ("a job"): no word boost; meaning alone ranks.
- **A query word that matches many facts** (for example "python"): each matching fact gets the same
  boost, so meaning still orders them.
- **Ollama down:** unchanged. Search fails with the existing `SearchUnavailableError` and its fix line.
- **Facts not yet reindexed:** they still rank by their old vector. The word boost uses the search
  text built now, so a repo name works for word matching even before the reindex. The hint says
  to reindex.
- **`--rerank`:** unchanged. The cheap model reorders the boosted hits.

## Out of scope

- Changing what is embedded beyond the repo name (for example the whole `details`).
- A separate keyword index (BM25), or a second "exact matches" list.
- Searching proposed facts (search stays confirmed-only, product rule 3).
- Urdu or other-language queries.
- Reindexing automatically.

## Judgment criteria

Vault PRD section 7 is not affected directly: no extraction, prompt or model call changes. The V-007
search acceptance (D51 answer 4) must still hold, and it is rerun live. New: the six queries below
on bitbyte's real store.

## Acceptance checks

- [ ] `uv run pytest tests/storage/test_profile.py`:
  - `search_text` adds `repo: dsa portal` for a project linked to `https://github.com/x/dsa_portal`, and its bullets inherit it;
  - a non-GitHub link and no link add nothing.
- [ ] `uv run pytest tests/storage/test_search.py`, with fake embeddings that make every fact equally similar:
  - an exact query word ranks the fact containing it first;
  - a repo-name query ranks that repo's project and bullets first;
  - a near-spelling ("matirx") matches, while a short word ("port") doesn't fuzzy-match "portal";
  - stop words and short words add no boost;
  - the boost is capped;
  - `min_score` still filters after the boosts;
  - `count_unsearchable` counts a fact whose stored search text is outdated, and `reindex_facts` clears it.
- [ ] `uv run pytest tests/components/vault/test_vault_cli.py`:
  - `vault search` with no hit above the default cut-off prints `No close match (best: ...)` and exits 0;
  - `--min-score 0` prints all hits;
  - the outdated-text hint is printed.
- [ ] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `pre-commit run --all-files`.
- [ ] `docs/vault-guide.md` (search section) and `prd/01-profile-vault.md` describe the repo name, the word boost, fuzzy words, the default cut-off and the outdated-text hint. The guide PDF builds.
- [ ] Live, at the end (Ollama only, no LLM call): copy `~/HireLight/data` to a scratch folder, then run `HIRELIGHT_DATA_DIR=<scratch> uv run hirelight vault reindex`, followed by these searches:

  | query | first hit |
  |---|---|
  | `matrix` | the matrix (Hyprland) project or one of its bullets |
  | `matirx` | the same |
  | `dotfiles` | the matrix bullet containing "dotfiles" |
  | `portal` | the dsa_portal project or one of its bullets |
  | `Python backend API job`, `C++ game developer`, `SQL database design role` | the same top project as before V-011 (measured on the scratch copy before the change) |

  The results, with scores, go in `research/notes/2026-12-07_v011_live.md`.
- [ ] Live: `uv run pytest -m live tests/storage/test_search_live.py` (the V-007 acceptance on the fixture profile) still passes.

## Open questions

None. N, T, the boost size, the cap, the stop-word list and the CLI's default cut-off are measured
in the plan (D57).
