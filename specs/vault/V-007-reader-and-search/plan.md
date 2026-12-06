# Plan V-007: reader, search by meaning, proposals from other components

Spec: `spec.md`. Plan approved by bitbyte in plan mode, 6 Dec 2026. Decisions: D51.

## Context

`ProfileReader.search()` exists (F-004) but finds nothing on the live store. The vault opens its store without embeddings, so confirmed facts never get a vector, and `SqliteStore` search inner-joins on vectors. Bullets also lack their project's context, nomic needs task prefixes, and other components have no way to file what the user tells them. V-007 makes search work on the live store, adds scores, a skill boost, an optional rerank, `facts_for_skill`, `reader()`, `vault search`, `vault reindex` and `file_proposal`.

**Agent shape:** plain Python throughout. No LLM decision is needed except the optional rerank, which is one `with_structured_output` call (the `cheap` role) inside the reader. No agent and no graph.

## Facts verified in the installed code (langgraph 1.2.25, langgraph-checkpoint-sqlite 3.1.3)

- `SqliteStore._batch_put_ops` embeds before it writes. A failing embed raises and writes no row.
- A put with `index=False` leaves an old vector in place (there is no `DELETE FROM store_vectors`).
- A store without `index_config` skips vectors silently.
- `SqliteStore.search` embeds the query with `embed_documents`; `InMemoryStore` uses `embed_query`.
- Store filters support `$eq`, `$ne`, `$gt`, ... but no `$in`, so `kind=[...]` runs one store search per kind.
- Every fact read and write already goes through `storage/profile.py`: `put_fact`, `load_facts`, `ProfileReader.fact`. Vault code, review, tools and evals use these. So the store-only keys are added and stripped in one file.
- `LLMSettings` requires `llm_model` and `llm_api_key`, so building embeddings from it would need a chat key just to confirm a fact. A small `EmbeddingSettings` base fixes that (below).

## Files to change

### Foundation

1. **`src/hirelight/config.py`:** new `EmbeddingSettings(BaseSettings)` with `embeddings_model`, `embeddings_dims` and `ollama_base_url` (moved, same defaults and env names). `LLMSettings` now subclasses it, so nothing that reads `LLMSettings().embeddings_*` changes.
2. **`src/hirelight/llm.py`:**
   - `NomicEmbeddings(Embeddings)`: wraps the Ollama model with `query_prefix = "search_query: "`. `embed_documents` adds `search_document: ` and `embed_query` adds `search_query: `; a text already starting with a known prefix is left alone.
   - `get_embeddings(settings: EmbeddingSettings | None = None)` wraps a model whose name (after `provider:`) starts with `nomic-embed-text`.
3. **`src/hirelight/contracts/profile.py`:** `FactHit` v1 (`fact: Fact`, `score: float`). Also export it in `contracts/__init__.py`, add `"fact_hit"` to `CONTRACTS`, regenerate `contracts/schemas/fact_hit.schema.json`, and add `fixtures/contracts/fact_hit.json` (a real fact from `profile.json`).
4. **`src/hirelight/storage/profile.py`:**
   - **Writes:**
     - `search_text(fact, parent)` builds the string from spec section 2.
     - `put_fact` of a confirmed fact reads the parent (for a bullet) and writes the value with `search_text` and `embedded`. It puts with `index=["search_text"]` when `store.index_config` is set. If that put raises, it logs one warning and re-puts with `index=False` and `embedded: false`; the catch is broad on purpose, with a comment, because any provider error must still let the confirm land. When an entry's `search_text` changed (or it just became confirmed), its confirmed bullets are re-put. Non-confirmed facts are written as today, without the two keys.
     - `save_profile` puts entries before bullets, so a bullet finds its parent.
   - **Reads:** a `_fact(value)` helper drops `search_text` and `embedded` and validates the `Fact`. `load_facts` and `ProfileReader.fact` use it.
   - **Index care:**
     - `count_unsearchable(store, user_id) -> int`: confirmed facts with `embedded` not true.
     - `reindex_facts(store, user_id, everything=False) -> ReindexCounts` (a NamedTuple: `embedded`, `up_to_date`, `failed`) re-puts the stale facts.
   - **`ProfileReader(store, user_id="default", model: BaseChatModel | None = None)`:**
     - `search(...) -> list[FactHit]`, as in spec section 5: argument checks; candidates are `max(limit * 3, 15)` per kind, the query gets `getattr(store.embeddings, "query_prefix", "")`, and visibility is applied as today. Then come `_boost` and the sort by `(-score, id)`, then `min_score` and `limit`, and finally `_rerank` when asked. A query-embedding failure is wrapped in `SearchUnavailableError`.
     - `facts_for_skill(name) -> list[Fact]` (spec section 6).
     - Module helpers: `skill_tokens(name) -> frozenset[str]`, `skills_match(a, b) -> bool`, `_tech_items(fact, parent)`, `_boost(query, fact, parent, skill_names) -> float`.
     - Constants `SKILL_BOOST = 0.05` and `MAX_BOOST = 0.15`.
     - `RerankOrder(BaseModel)` (private): `ids: list[str]`. `_rerank` uses `(self._model or get_chat_model("cheap")).with_structured_output(RerankOrder, method="function_calling")` (the judge's pattern, `evals/judge.py:51`) inside `track_usage("reader")`. It sends only the query and each hit's id and search text, and falls back to the input order on any error.
     - `from_file` keeps its signature and uses the same `put_fact` path.
5. **`src/hirelight/storage/__init__.py`:** export `count_unsearchable`, `reindex_facts`, `ReindexCounts`.
6. **`src/hirelight/doctor.py`:** `check_search_index()`. It opens `StorageSettings().db_path` read-only (`sqlite3.connect(f"file:{path}?mode=ro", uri=True)`) and runs one `SELECT count(*)` with `json_extract` on `store` rows of the facts namespaces (confirmed, `embedded` not 1). The check warns with the count and the `uv run hirelight vault reindex` fix, is `ok` with no database, and is added to `run_checks()`.

### Vault component

7. **`vault/store.py`:**
   - `open_vault_store(db_path) -> BaseStore`: `open_store(connect(db_path), get_embeddings(settings), settings.embeddings_dims)` with `EmbeddingSettings()`.
   - `resolve_store` uses it.
8. **`vault/api.py`:**
   - The four `open_store(connect(data_dir / "hirelight.db"))` calls become `open_vault_store(...)`.
   - `reader(*, user_id, store, data_dir) -> ProfileReader`.
   - `reindex(*, everything=False, user_id, store, data_dir) -> ReindexCounts` runs under `vault_lock`.
   - Re-exports `file_proposal` and `ProposalError` and adds them to `__all__`.
9. **`vault/filing.py` (new):** `file_proposal(...) -> Fact | VaultQuestion` and `ProposalError(ValueError)` (spec section 9).
   - The duplicate check reuses `tools.same_fact` (renamed from `_same_fact`, 2 call sites) over facts that are not rejected.
   - Clashes reuse `conflicts.same_entry`, `conflicts.differing`, `conflicts.keep_option` and `conflicts.repeat_of`. One question per differing detail, as `VaultRun._guard` does. The new option is labelled `<text> (from <component>)`, with the filed evidence.
   - When several details differ, it returns the first question; all of them are stored.
   - The write runs under `vault_lock(data_dir, wait=FILE_WAIT_SECONDS)`.
10. **`vault/lock.py`:** `vault_lock(data_dir, wait: float = 0)` retries `LOCK_NB` every 0.1 s until `wait` runs out, then raises `VaultBusy`.
11. **`vault/cli.py`:**
    - `search` and `reindex [--all]` commands (spec sections 4 and 8).
    - `review` prints the not-searchable line after the walk, and `show` prints it first (one helper `_unsearchable_line(store)` with "1 fact" / "N facts").
    - `reindex --help` notes the mixed-dims and stale-vector limits.
12. **`vault/manifest.py`:** no change (the commands come from `cli.py`).

### Docs (after the code)

13. `prd/01-profile-vault.md`:
    - The V-007 row gets the D51 queries.
    - Section 4: the embeddings bullet (search text, prefixes, embed on confirm, reindex) and filing.
    - Section 3: `vault search` and `vault reindex`.
14. Spec status → Done, D51 outcome line, `research/notes/2026-12-06_v007_live_check.md`, `research/SESSION.md`.

## Contracts touched

- New `FactHit` v1, with its schema and fixture.
- No version bump anywhere. `Fact` v2 is unchanged: the store-only keys never leave `storage/`.

## New dependencies

None. `sqlite-vec`, `rapidfuzz` and `langchain-ollama` are already installed. The skill match uses token sets, so it needs no new library.

## Tests

Test setup, `tests/conftest.py`:
- `KeywordEmbeddings`, `profile` and `profile_path` move here from `tests/storage/conftest.py` as fixtures. WORDS gains "api" and "database": worked by hand, the three acceptance targets then beat skill facts like "Python" on the vector score alone.
- An autouse fixture replaces `hirelight.llm.get_embeddings` (and the name imported in `vault/store.py`) with `KeywordEmbeddings`, so no unit test reaches Ollama.
- The live test opts out with a marker check.

- `tests/test_config.py`: `EmbeddingSettings` loads without chat keys; `LLMSettings` still has the embedding fields.
- `tests/test_llm.py`: nomic wrapping (documents, queries, already-prefixed text, `query_prefix`); another model is returned unwrapped.
- `tests/storage/test_profile.py`, updated plus new:
  - search text of a bullet and of an entry; no keys on proposed facts; reads strip the keys;
  - `embedded: false` without an index and when embeddings raise;
  - an entry edit re-puts bullets;
  - the three acceptance queries at rank 1 with no `kind`, with the boost per query recorded;
  - the query prefix reaches both store types;
  - `kind`, `min_score`, `limit`, ties and argument errors;
  - boost values, including "job" adds 0;
  - rerank: reorder, unknown or repeated ids, a failing model, and no model call when off;
  - the no-leak matrix (proposed, rejected, orphan bullet; with and without rerank);
  - `facts_for_skill` cases;
  - `count_unsearchable` and `reindex_facts` (stale text, `everything`, idempotent).

  `test_search_ranks_relevant_facts_first` now accepts the Text to Scene family, because a bullet that carries the entry's tech ties with the entry and wins the id tie-break.
- `tests/components/vault/test_reader.py` (new): embed on confirm and edit through `review`; confirm with raising embeddings plus the review line; `reindex()` counts and idempotence; `reader()` finds a fact just confirmed. Each test uses a SQLite store in `tmp_path` with `KeywordEmbeddings`.
- `tests/components/vault/test_file_proposal.py` (new): every spec acceptance item, including the lock wait (with `FILE_WAIT_SECONDS` patched small, and a separate descriptor holding the lock, as `test_lock.py`'s `held` fixture does; a `threading.Timer` frees it for the succeed case) and `| from tailor` in review.
- `tests/components/vault/test_lock.py`: `wait` succeeds once the lock frees and raises after the timeout.
- `tests/components/vault/test_vault_cli.py`: `search` (hits, bullets with `(in ...)`, none, unavailable → exit 1), `reindex` (counts, exit 1 on failures), and the `show` and `review` lines.
- `tests/test_doctor.py`: the search-index check with no database, a database with unsearchable facts, and one with none.
- `tests/contracts/`: `fact_hit` schema and fixture (covered by the existing `CONTRACTS` loop).
- `tests/storage/test_search_live.py` (`@pytest.mark.live`): the three queries on real Ollama, then again with `rerank=True` on the pinned cheap model. Results go to the live-check note.

## Verification

1. `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files`.
2. Live, once at the end (pytest's conftest already strips `LANGSMITH_*`). Run `LLM_MODEL_CHEAP=cx/gpt-5.6-luna uv run pytest -m live tests/storage/test_search_live.py` (Ollama at localhost:11434), and record ranks, scores and rerank tokens.
3. Manual: `uv run hirelight vault reindex`, then `uv run hirelight vault search "C++ game developer"` on bitbyte's real `data/` store, which shows the confirmed facts from earlier specs ranked.

## Risks

- Real nomic ranking might put a skill fact above the project for "Python backend API job". If the live check fails, inspect the scores before changing anything, then stop and tell bitbyte (the spec says rank 1).
- Re-embedding on every evidence-add costs one local Ollama call per touched confirmed fact. That is accepted, because local calls are cheap and skipping them would rely on undocumented store behaviour.

## Changes during implementation

1. **A latent F-004 bug fixed:** `SqliteStore` reads its index key as `text_fields` (`InMemoryStore`: `fields`). `open_store` passed `fields`, so a SQLite store opened with embeddings embedded every item whole: the contact (with phone and email), questions, reports. It had no effect until V-007, because the vault store never had embeddings. `open_store` now passes `text_fields=["search_text"]`, and `test_only_search_text_is_ever_embedded` proves that non-fact items and proposed facts never reach the embeddings model.
2. **Filed skills show their origin in review:** the spec said `| from <component>` was already built, but the skills group of `vault review` did not print it. `walk._skills` now does.
3. **Test setup:** `KeywordEmbeddings` pads to 768 dimensions, so stores opened with nomic's size accept it. The autouse `no_ollama` fixture patches `vault/store.get_embeddings`, not `llm.get_embeddings`, so `test_llm.py` still tests the real builder.
4. **`unsearchable_line(store)`** lives in `api.py` (like `daily_line`) and is shared by `vault show` and `vault review`.
5. **`_boost(query, fact, parent)`** needs no list of skill names: a skill fact's own text is its name.
6. **Not run:** the manual reindex and search on bitbyte's real `data/` store, because it holds no facts yet. The live test covers the same path on the real profile fixture.
7. **Skill match made one-way (bitbyte, after the first commit):** the two-way token-set rule let a short tech item prove a longer skill. `facts_for_skill("Node.js")` and `("Express.js")` returned Text to Scene because its tech says "JS". Now the asked name's tokens must all appear in the item. The approved examples and the acceptance boosts are unchanged. Asking for "C/C++" no longer finds a bare "C++" in a project's tech, but `proven_by` still links Space Invaders.
