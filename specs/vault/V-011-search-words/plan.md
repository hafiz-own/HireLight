# Plan V-011: Search finds repos by name and exact words

Spec: `specs/vault/V-011-search-words/spec.md` (approved 7 Dec 2026). Decisions: D57, D58.
Branch: `feat/vault-v011-search` (from V-010, unmerged). After approval this file is copied to
`specs/vault/V-011-search-words/plan.md`, with `tasks.md` next to it.

## Context

In bitbyte's testing store, every fact is confirmed and embedded (162 of 162), yet `vault search`
missed `matrix`, `dotfiles` and `portal`, and always printed 5 unrelated facts. The causes: the repo
name isn't in the search text, ranking ignores exact words, and nothing flags a weak result. V-011
fixes all three in the shared `ProfileReader.search`, so every component gets the same ranking
(job-shaped retrieval comes later, in T-003, D58).

## Measurements (done in plan mode, read-only)

Method: `~/HireLight/data/hirelight.db` opened with `mode=ro`; the 162 confirmed facts loaded into an
in-memory store; real `nomic-embed-text` through Ollama; the old and the new search text each
embedded; 9 real queries and 6 absent topics tried. Nothing was written. The full numbers go in
`research/notes/2026-12-07_v011_search_misses.md`.

| finding | number |
|---|---|
| Adding `repo: matrix` to the embedded text | barely changes similarity (matrix stays below unrelated facts); word matching has to do the work |
| Absent topics, top similarity | kubernetes 0.547, blockchain 0.617, accounting 0.634, photoshop 0.683 |
| Real queries, top similarity | 0.437 (`matirx`) to 0.735 (`whatsapp extension`) |
| Ratio-based fuzzy (`fuzz.ratio` >= 80) | wrong: "matrix" matched "matric" (an Al-Hadi teaching bullet won); "native" matched "active" |
| Typo-only fuzzy (see 2 below) | "matirx" -> matrix; "matrix" no longer drifts |
| Word boost 0.10/0.15/0.20 per word | all 9 real queries put the right project first at each size |
| One minimum score | impossible: real hits score as low as 0.59 and absent topics as high as 0.81 boosted, so the weak-hit rule (bitbyte, 7 Dec) replaces it |

**Chosen values:**
- `WORD_BOOST = 0.15`, capped at `MAX_WORD_BOOST = 0.30`. At 0.10, "dotfiles" won by only 0.03; at
  0.15 it wins by 0.08.
- Typo matching: only query words of 6+ letters, and an OSA edit distance of at most 1 (2 for
  9+ letters). OSA counts a swapped pair of letters as one edit.
- Weak hit: `WEAK_SIMILARITY = 0.70`.

The existing `SKILL_BOOST` 0.05 and `MAX_BOOST` 0.15 stay.

## Agent shape

Plain Python (CLAUDE.md section 5): ranking rules with no LLM decision. `--rerank` stays as it is.
No LangChain API changes.

## Files and functions

### 1. `src/hirelight/storage/profile.py` (Foundation)

- `search_text(fact, parent)` appends `repo: <name>` when the fact's or its parent's `details.link`
  matches `https://github.com/<owner>/<repo>`. `_` and `-` become spaces, and `.git` is dropped.
  There is a new private helper, `_repo_name(fact, parent) -> str | None`.
- The word matching:

  ```python
  STOP_WORDS = frozenset(
      {
          "the",
          "and",
          "for",
          "with",
          "job",
          "role",
          "roles",
          "work",
          "developer",
          "engineer",
          "experience",
          "project",
          "projects",
      }
  )


  def query_words(query: str) -> list[str]:
      """The query's words that count for the word boost: lower-cased, 3+ letters, no stop words."""


  def text_words(text: str) -> frozenset[str]:
      """A search text as lower-cased words (letters, digits, `+`, `#`), so "C++" is one word."""


  def _near(word: str, other: str) -> bool:
      """A likely typo: 6+ letters and at most 1 edit (2 from 9 letters), a swap counting as one."""


  def word_matches(words: list[str], fact_words: frozenset[str], vocabulary: frozenset[str]) -> int:
      """How many query words a fact holds. A query word matches exactly; one found in no
      confirmed fact at all (a typo) may match a near word instead."""
  ```

  `_near` uses `rapidfuzz.distance.OSA`. `rapidfuzz` is already a dependency.
- `ProfileReader.search`:
  - builds `vocabulary` once from the search texts of the confirmed facts (already loaded);
  - adds `min(word_matches(...) * WORD_BOOST, MAX_WORD_BOOST)` to each hit's score, next to `_boost`;
  - word matching uses the search text built now, so repo names work before a reindex;
  - **added after the first live run (bitbyte, 7 Dec):** every confirmed fact is scored, not the
    `max(limit * 3, 15)` nearest. Live, the matrix bullet holding "dotfiles" was not among the 15
    nearest, so its word boost never applied; the simulation had scored all 162;
  - `FactHit` is unchanged, and the docstring says what the score is made of.
- New method:

  ```python
  def no_close_match(self, query: str, hits: list[FactHit]) -> bool:
      """True when the top hit holds none of the query words and its similarity (the score
      without boosts) is under `WEAK_SIMILARITY`: the profile has nothing on the subject."""
  ```

  It rebuilds the top hit's boosts deterministically, so no contract changes.
- `count_unsearchable` also counts confirmed facts whose stored `search_text` differs from
  `search_text()` now. It is the same comparison `reindex_facts` already makes.

### 2. `src/hirelight/components/vault/api.py`

- The `unsearchable_line` text becomes `N facts are not searchable yet (or out of date): start Ollama, then run "vault reindex"`.

### 3. `src/hirelight/components/vault/cli.py`

- `search_command`:
  - after the hits, if `profile.no_close_match(query, hits)` holds, it prints
    `No close match (best: 0.547 fact_... <text>)` instead of the list, and exits 0;
  - `--min-score` stays optional, with no default;
  - it prints `unsearchable_line` when there is one.

### 4. Docs

- `docs/vault-guide.md` search section: repo names, word boost, typo matching, the "No close match"
  rule, the outdated hint.
- `prd/01-profile-vault.md`: one line on V-011 (D57).
- `research/notes/2026-12-07_v011_search_misses.md`: the measurement tables above.
- D57: a line for the weak-hit rule that replaces the minimum score (bitbyte, 7 Dec), and the
  typo-only fuzzy rule.
- Spec section 3 and its acceptance check are updated to the rule.

## Contracts and dependencies

No contract changes (`FactHit`, `Fact` unchanged). No new dependency (`rapidfuzz` 3.14.7 is already
there).

## Tests (written first; fixtures only, never imported from `conftest.py`)

`tests/storage/test_search.py` (the existing keyword embedding, plus hand-made facts where needed):
- `test_search_text_adds_the_github_repo_name_and_bullets_inherit_it` (`dsa_portal` gives `repo: dsa portal`)
- `test_search_text_ignores_non_github_and_missing_links`
- `test_query_words_drop_short_and_stop_words`
- `test_text_words_keep_cpp_and_csharp_whole`
- `test_word_matches_exact_and_typo_only_when_absent_everywhere`: "matirx" matches matrix; "matrix" never matches "matric" when matrix exists; "react" (5 letters) is never fuzzy
- `test_exact_word_ranks_its_fact_first`: equal vectors, so the word decides
- `test_repo_name_query_ranks_that_repo_first`
- `test_word_boost_is_capped`
- `test_min_score_filters_after_all_boosts` (the existing test, updated)
- `test_no_close_match_needs_no_word_and_low_similarity` (both sides of each condition)
- `test_count_unsearchable_counts_outdated_search_text_and_reindex_clears_it`
- The existing `test_boost_on_acceptance_queries_is_known` and `test_acceptance_queries_rank_their_entry_first` must still pass, updated only if the known boosts change.

`tests/components/vault/test_vault_cli.py`:
- `test_search_prints_no_close_match_with_the_best_hit` (exit 0)
- `test_search_prints_hits_when_a_word_matches`
- `test_search_prints_the_outdated_hint`

## Verification

1. `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files`; show the output.
2. Build the guide PDF with the pandoc command in the guide.
3. Live (Ollama only), with the `LANGSMITH_*` variables unset:
   - `cp -r ~/HireLight/data <scratch>/data`;
   - `HIRELIGHT_DATA_DIR=<scratch>/data uv run hirelight vault reindex`;
   - then `vault search` for: `matrix`, `matirx`, `dotfiles`, `portal`, `Python backend API job`,
     `C++ game developer`, `SQL database design role` (first hit as in the spec), and `kubernetes`,
     `photoshop` (expect `No close match`);
   - record the results with scores in `research/notes/2026-12-07_v011_live.md`.
4. `uv run pytest -m live tests/storage/test_search_live.py` (the V-007 acceptance on the fixture profile).
5. Commit series, for example `feat(vault): search finds repos by name, exact words and typos`; then
   the handoff (`research/SESSION.md`, the next prompt).

## Risks

- The values come from one profile with 162 facts and 15 queries. T-003's recall eval on real JDs
  (D58) is where they get checked against job-shaped use.
- A real query that matches no word and sits under 0.70 similarity (for example "led a team") shows
  `No close match`, but the best hit is still printed on that line, so nothing is hidden.
