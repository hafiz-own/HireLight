# Spec V-007: The reader, search by meaning, and proposals from other components

| | |
|---|---|
| Status | Done (6 Dec 2026): every offline acceptance check passes (`uv run pytest` 824 passed, ruff, pre-commit). The live check on Ollama nomic-embed-text passed: each acceptance query ranks its target entry's family first (scores 0.71 to 0.82, ahead of the nearest skill by 0.11 to 0.19), and stays first with `rerank=True` on `cx/gpt-5.6-luna` (about 1,000 tokens per search) (`research/notes/2026-12-06_v007_live_check.md`). Approved by bitbyte 6 Dec 2026 (with part B). Changes during implementation are listed in `plan.md` |
| Component | vault (`prd/01-profile-vault.md`) |
| Spec ID | V-007 |
| PRD refs | Vault PRD sections 2.6 (serve), 3 (`reader()`), 4 (embeddings), 5 (PV-8, PV-9), 6 (`V-007-reader-and-search`); main PRD "Profile vault is the only writer of facts" |
| Contracts touched | New `FactHit` v1 (`contracts/profile.py`, JSON Schema, fixture). `Fact` v2, `Evidence`, `VaultQuestion` v2 unchanged |
| Foundation touched | `llm.py`: task prefixes for nomic embeddings. `storage/profile.py`: search text, embed status, `search()` returns `FactHit`s, `facts_for_skill()`, `rerank`. Every read and write of the facts namespace is already in this file (`put_fact`, `load_facts`, `ProfileReader.fact`; verified by grep: vault code and evals go through them), so the store-only keys are added and stripped in one place. `doctor.py`: count of facts not yet searchable |
| Decisions | D51 (this interview; part B below lists the details Claude chose); D46 (reader visibility), D45 (same text adds evidence), D47 (a clash becomes a question), D50 (the vault lock), D32 (real fixtures) |

## Goal

Other components (Tailor, Writer, Prep, later the Orchestrator) can ask the vault for "the user's confirmed facts relevant to this job" and get a ranked, scored answer that works on the live store, not only in tests. They can look up the facts behind a skill, and file what the user tells them as a proposed fact that waits in `vault review`. The user can try search with `vault search` and repair it with `vault reindex`.

## User stories

- As the Tailor, I want `reader().search("Python backend API job", kind=["project", "experience"])` to rank the Text to Scene project first, with a score, so I can pick facts for the resume.
- As the Tailor, I want `facts_for_skill("FastAPI")` to give me the skill and the projects that prove it, so a required skill is backed by evidence.
- As the user, when I tell the Tailor "I also know Docker", I want it filed as a proposal with my words as evidence, which I confirm in `vault review`.
- As the user, I want confirming a fact to make it searchable, and confirming to work even when Ollama is off.
- As the user, I want `vault search "C++ game developer"` to show me what the other components will see.
- As the user upgrading from V-006, I want one `vault reindex` to make every fact I already confirmed searchable.

## Behaviour

### 1. Embeddings with task prefixes (`llm.py`)

nomic-embed-text needs `search_document: ` before every stored text and `search_query: ` before every query (model card, research note 2026-12-06). Ollama does not add them.

- `get_embeddings()` wraps a model whose name starts with `nomic-embed-text` in a small `Embeddings` subclass with `query_prefix = "search_query: "`. Both its embed methods leave a text that already starts with a task prefix alone. Otherwise `embed_documents` adds `search_document: ` and `embed_query` adds `search_query: `. Other models are returned as they are.
- The method alone can't tell a query from a document: `SqliteStore.search` embeds the query with `embed_documents` (langgraph-checkpoint-sqlite 3.1.3, `base.py` line 1381), while `InMemoryStore` uses `embed_query`. So `ProfileReader.search` adds the store's `embeddings.query_prefix` (empty when the model has none) to the query text itself, and both stores embed it the same way.

### 2. What is embedded: the search text (`storage/profile.py`)

For each confirmed fact, code builds one string:

```text
<fact text> | <parent entry's text, when the fact is a bullet> | tech: <the fact's details.tech, else its parent's>
```

Empty parts are left out. Example, a bullet of the Text to Scene project:

```text
Built backend APIs and a responsive web interface ... | Text to Scene Generator project built with Python, LangChain, FastAPI, MySql, Gemini, JS | tech: Python, LangChain, FastAPI, MySql, Gemini, JS
```

- The store item's value is the fact's JSON plus two store-only keys: `search_text` (the string above, on confirmed facts) and `embedded` (`true` once its vector is stored). The store index embeds `search_text` instead of `text`.
- Reads remove both keys before `Fact.model_validate`, so the `Fact` contract does not change and the keys never leave `storage/`.
- Proposed and rejected facts have no `search_text` and are never embedded (D51 answer 10).

### 3. Embedding on confirm and edit, and when Ollama is down

- The vault opens its store with `llm.get_embeddings()` and `embeddings_dims` (`vault/store.py` and the four `open_store` calls in `api.py`), so `put_fact` of a confirmed fact embeds it. Building the embeddings object makes no network call; only a put or a search does.
- `put_fact` of a confirmed fact sets `embedded: true` only when the store has an index (`store.index_config` is set) and the put with the vector returned. A store opened without embeddings writes `embedded: false`, because `SqliteStore.put` skips the vector silently there.
- If the embeddings call fails (Ollama down, model not pulled), `SqliteStore` raises before it writes the row (`_batch_put_ops` embeds first). `put_fact` then stores the fact again with `index=False` and `embedded: false`, and logs one warning. A confirm or edit never fails because of embeddings (D51 answer 2).
- Confirming or editing an entry changes its bullets' search text, so code re-puts its confirmed bullets too.
- After a review session, `vault review` prints `1 fact not searchable yet` (or `N facts ...`) followed by `: start Ollama, then run "vault reindex"` when N > 0.

### 4. `reindex()` (`api.py`) and `vault reindex [--all]`

- It takes the vault lock. It re-puts every confirmed fact whose `embedded` is not `true`, or whose stored `search_text` differs from the one built now (a parent was edited). With `--all`, it re-puts every confirmed fact (after the user changes the embeddings model).
- It returns and prints `embedded N, already up to date M, failed K`. It exits 1 when K > 0. A second run embeds nothing new.
- `count_unsearchable(store, user_id)` in `storage/profile.py` counts confirmed facts with `embedded` not `true`. `vault show` prints the warning line of section 3 first when the count is above 0. `doctor` adds the check `Search index: N facts not searchable` (warn, fix `uv run hirelight vault reindex`). It opens the database at `StorageSettings().db_path` read-only (`mode=ro`) and counts with one SQL query on the store table, so it never writes or migrates. With no database, the check is `ok`.

### 5. `ProfileReader.search()` (`storage/profile.py`)

```python
def search(
    self,
    query: str,
    limit: int = 5,
    *,
    kind: FactKind | list[FactKind] | None = None,
    min_score: float | None = None,
    rerank: bool = False,
) -> list[FactHit]: ...
```

```python
class FactHit(ContractModel):
    """One search result: a confirmed fact and how well it matched the query."""

    schema_version: SchemaVersion1 = 1
    fact: Fact
    score: float  # vector similarity plus the skill boost; higher is better
```

1. **Candidates.** The store's vector search over confirmed facts (and `kind`, when given) returns `limit * 3` candidates (at least 15). Visibility is applied as today: a bullet whose parent is not confirmed is hidden, and `proven_by` is cut to confirmed ids (D46).
2. **Skill boost.** The query's terms (lowercased, split on spaces and commas) are compared with the names of the user's confirmed skills and with each candidate's tech items (its own or its parent's `details.tech`, split on commas), using the skill match of section 6. Each query term that names one of the candidate's tech items, or that is the candidate's own skill name, adds `SKILL_BOOST = 0.05` to the score, at most `MAX_BOOST = 0.15`. A term like "job" names no skill, so it adds nothing. Because a single-word term matches any multi-word item that contains it (section 6), common words can also match: "database" matches the skill "Database Systems", "design" matches the tech "Relational Database Design", and "team" matches "Team Collaboration". This is accepted: the boost is small and capped. A test records the boost each acceptance query gets.
3. **Order and cut.** Hits are sorted by score, ties by fact id. Hits below `min_score` are dropped, then the list is cut to `limit`.
4. **Rerank (optional, off by default).** With `rerank=True`, the query and the remaining hits' ids and search texts (only those, CLAUDE.md section 6) go to `get_model("cheap").with_structured_output(RerankOrder)`, which returns ids in order. Ids not sent are dropped. Hits the model leaves out keep their order after the ones it ranked. Scores do not change. Tokens are counted with `track_usage("reader")`. If the model call fails, the un-reranked hits are returned and one warning is logged. `ProfileReader(store, user_id, model=None)` takes the model for tests; otherwise `rerank` asks `llm.get_model("cheap")` on first use.
5. **Errors.** An empty query raises `ValueError`. A store with no embeddings model raises `SearchUnavailableError` (as today). A failed query embedding (Ollama down) raises `SearchUnavailableError("embeddings model unreachable: ...")`.

### 6. `ProfileReader.facts_for_skill(name)` (`storage/profile.py`)

- **Skill match.** Both names are lowercased and split into tokens on spaces, `.`, `/`, `-` and `,`. A name matches the asked skill when it holds all of the asked skill's tokens (one way, changed after the first commit, D51). So "Node" matches "Node.js", "C" and "C++" each match "C/C++", "Spring" matches "Spring Boot", "Java" does not match "JavaScript", and "Node.js" does not match a bare "JS".
- **Result.** In this order, each fact once:
  1. the confirmed skill facts whose text matches;
  2. the facts in their `proven_by` (already cut to confirmed ids);
  3. confirmed entries (education, experience, project) whose `details.tech` holds a matching item.
  Within each group, facts are sorted by id. No embeddings are needed, so it works with Ollama off.

### 7. `reader()` (`api.py`)

`reader(*, user_id="default", store=None, data_dir=None) -> ProfileReader` opens the store as in section 3 and returns a `ProfileReader`. This is the vault's public read entry. Other components import it from `hirelight.components.vault.api` (CLAUDE.md section 8). `ProfileReader.from_file(...)` stays for the fixture route; it builds search text the same way.

### 8. `vault search` CLI

`vault search "<query>" [--kind project ...] [--limit 5] [--min-score 0.0] [--rerank]` prints one line per hit:

```text
1  0.812  project  fact_proj01  Text to Scene Generator project built with Python, LangChain, ...
2  0.774  project  fact_b0103   Built backend APIs and a responsive web interface ...  (in Text to Scene Generator)
```

With no hits it prints `No confirmed facts match.` When search is unavailable, it prints the reason and the fix (`ollama serve`, `vault reindex`) and exits 1.

### 9. Filing a proposal from another component (`api.py`)

```python
def file_proposal(
    component: str,
    kind: FactKind,
    text: str,
    user_words: str,
    *,
    details: dict[str, str] | None = None,
    part_of: str | None = None,
    user_id: str = "default",
    store: BaseStore | None = None,
    data_dir: Path | None = None,
) -> Fact | VaultQuestion: ...
```

1. **Checks** (each raises `ProposalError` with a short reason):
   - `component` is non-empty and is not `"vault"`.
   - `text` and `user_words` are non-empty after stripping.
   - `kind` is valid.
   - `part_of`, when given, names a stored fact that is not rejected.
2. **The fact.** `Fact(kind, text, details, part_of, evidence=[Evidence(source_type="user", source_ref=component, quote=user_words)], status="proposed", proposed_by=component)`. The caller cannot set the status, `proposed_by` or the evidence.
3. **Vault rules,** with the same helpers the agent's tools use:
   - Same kind, text and parent as a stored fact that is not rejected: the evidence is added to that fact, and it is returned unchanged otherwise (D45; a confirmed fact keeps its status, text and details).
   - An entry (education, experience, project) that code finds is the same entry as a stored one, with a detail that differs (dates, CGPA, link): a conflict `VaultQuestion` is opened with option 0 keeping the stored fact (D47) and returned. No fact is stored. A repeat of an earlier question returns that question (D47).
   - A bullet >= 85 similar to a bullet under the same entry is stored as a proposal anyway. The user sees both in review, where move, merge and reject already exist (D46). Filing has no agent to send back to.
   - Otherwise the new proposed fact is stored and returned.
4. **Lock.** It holds the vault lock for the check and the write. When a vault run holds it, `file_proposal` retries for up to `FILE_WAIT_SECONDS = 5`, then raises `VaultBusy`. `vault_lock` gains a `wait: float = 0` argument; the existing runs keep `wait=0`.
5. **Review.** Filed facts appear in `vault review` with `| from <component>` (already built, `walk._origin`). Confirming one embeds it (section 3).

## Edge cases and errors

- **Ollama down during review:** facts are confirmed, the warning line is shown, and `vault reindex` repairs it later (section 3).
- **Ollama down during `search`:** `SearchUnavailableError` with the reason; `vault search` exits 1 with the fix.
- **Facts confirmed before V-007** (no vector, no `search_text`): `count_unsearchable` counts them, and `vault reindex` embeds them. `search` never fails on them; they are simply not found until reindexed.
- **A confirmed fact later rejected:** it leaves search through the status filter, as today (test exists). Its old vector is unused.
- **A fact that is a stored V-001 to V-006 item with no `embedded` key:** read as not embedded.
- **An entry edited after its bullets were embedded:** the bullets are re-put (section 3). If Ollama is down then, `reindex` finds them through the `search_text` comparison.
- **Embeddings model changed** (different `EMBEDDINGS_MODEL` or dims): `vault reindex --all`. Mixed dims are not detected (known limit, noted in `vault reindex --help`).
- **`kind` given as an empty list:** treated as no filter.
- **`limit` < 1 or `min_score` outside [-1, 2]:** `ValueError`.
- **An entry edited while Ollama is down:** the fact is stored with `embedded: false`, but `SqliteStore` never deletes a vector on a put with `index=False`, so the entry can still be found by its old text until `vault reindex` replaces the vector. The hit shows the new text. This is accepted and listed in `vault reindex --help`.
- **A query that matches nothing well:** the closest facts are returned with low scores; `min_score` lets a caller drop them.
- **Rerank returns unknown or repeated ids:** unknown ids are dropped, and a repeated id counts once.
- **`file_proposal` with `part_of` pointing at a proposed (not yet confirmed) entry:** allowed. Review confirms the entry first (D46).
- **`file_proposal` while a daily run holds the lock for minutes:** `VaultBusy` after 5 seconds. The calling component shows "the vault is busy, try again shortly".

## Out of scope

- The reader over MCP (deferred, D51).
- Searching or embedding proposed facts (never, D51 answer 10).
- Manual select or deselect of facts: the Orchestrator UI and Tailor T-003 do it with the hit ids (D51 answer 11).
- Filing whole entries with bullets, or filing without the user's words (D51).
- BM25 or any keyword index beyond the skill boost.
- Choosing facts for a job (Tailor T-003); matching a job's requirements to skills beyond `facts_for_skill`.
- Detecting mixed embedding dimensions in one store.

## Judgment criteria

- **No unconfirmed fact leaks (100%, hard rule):** search, `facts_for_skill`, `fact` and `facts` never return a proposed or rejected fact, or a bullet of an unconfirmed entry, with or without rerank (tests).
- **Relevance (PRD V-007, D51 answer 4):** on bitbyte's real profile fixture, each acceptance query's target entry (or one of its bullets) is rank 1. Offline with a fake embedding (mechanics); live with Ollama nomic-embed-text (real quality).
- **Honesty of filing:** a filed fact always carries the user's words and is `proposed`; filing can never confirm a fact or change a confirmed one's status, text or details (tests).
- **Cost:** search makes no chat-model call unless `rerank=True` (test).

## Acceptance checks

- [ ] `uv run pytest tests/test_llm.py`: a nomic embeddings model adds `search_document: ` to documents and `search_query: ` to queries; any other model is returned unwrapped.
- [ ] `uv run pytest tests/storage/test_profile.py` (fake keyword embedding, no network):
  - a confirmed bullet's search text holds its parent's text and the parent's tech; a proposed fact has no `search_text` and no vector;
  - read facts never carry `search_text` or `embedded` (they validate as `Fact`);
  - **the acceptance queries:** on `fixtures/contracts/profile.json`, with no `kind` filter, "Python backend API job", "C++ game developer" and "SQL database design role" each rank their target entry (or one of its bullets) first, above skill facts like "Python"; the boost each query gets is recorded;
  - the query sent to the store carries the embeddings' `query_prefix` (both `SqliteStore` and `InMemoryStore`);
  - a store opened without embeddings writes `embedded: false`;
  - `kind=` filters, `min_score=` drops weak hits, `limit` cuts, scores are sorted, ties are broken by id;
  - the skill boost: a query naming "FastAPI" raises the Text to Scene family by 0.05 per matched term, at most 0.15; "job" adds nothing;
  - `rerank=True` with a fake model reorders hits, drops unknown ids, and keeps left-out hits after; a failing model returns the un-reranked hits; `rerank=False` makes no model call;
  - no leak: proposed, rejected, and bullets of unconfirmed entries never appear, with or without rerank;
  - an embeddings call that raises during `put_fact` stores the fact with `embedded: false`, and `count_unsearchable` counts it; a failing query embedding raises `SearchUnavailableError`;
  - `facts_for_skill`: "FastAPI" gives the skill, then Text to Scene; "Node" matches "Node.js"; "Java" does not match "JavaScript"; "C++" matches "C/C++" and Space Invaders; unconfirmed facts never appear.
- [ ] Test setup (no real Ollama in unit tests, CLAUDE.md section 10): `KeywordEmbeddings` moves from `tests/storage/conftest.py` to `tests/conftest.py` as a fixture (no imports from conftest). An autouse fixture there replaces `hirelight.llm.get_embeddings` with it, so a vault path that opens its own store never reaches Ollama, even though Ollama runs on this machine.
- [ ] `uv run pytest tests/components/vault/test_reader.py` (new):
  - confirming an entry in review embeds it and its confirmed bullets; editing it re-embeds the bullets;
  - confirm with embeddings raising still confirms the fact, and review reports `1 facts not searchable yet`;
  - `reindex()` embeds facts confirmed before V-007, reports `embedded N, already up to date M, failed K`, and a second run embeds nothing; `--all` re-puts every confirmed fact;
  - `reader()` returns a `ProfileReader` over the vault store that finds a just-confirmed fact.
- [ ] `uv run pytest tests/components/vault/test_file_proposal.py` (new):
  - a filed fact is `proposed`, has `proposed_by=<component>` and evidence `source_type="user"`, `source_ref=<component>`, `quote=<user_words>`, whatever the caller tried to pass;
  - empty `user_words`, empty text, component `"vault"`, and an unknown or rejected `part_of` each raise `ProposalError`;
  - the same text as a confirmed fact adds evidence; that fact keeps status, text and details, and no second fact is stored;
  - a project with the same name and a different link opens a conflict question with option 0 keeping the stored fact; filing it again returns the same question;
  - filing never produces a confirmed fact (checked over every path above);
  - with the vault lock held by another process, filing waits, then raises `VaultBusy` (wait shortened in the test); with the lock freed during the wait, it succeeds;
  - a filed fact shows `| from tailor` in `vault review`.
- [ ] `uv run pytest tests/components/vault/test_vault_cli.py`: `vault search` prints ranked hits with scores and `(in <entry>)` for bullets, `No confirmed facts match.` for none, and exits 1 with the fix when search is unavailable; `vault reindex` prints the counts and exits 1 on failures; `vault show` prints the not-searchable line when the count is above 0.
- [ ] `uv run pytest tests/test_doctor.py`: the search-index check warns with the count and the `vault reindex` fix, and is `ok` with no database.
- [ ] `uv run pytest tests/contracts/`: `FactHit` exports a JSON Schema and its fixture `fixtures/contracts/fact_hit.json` validates.
- [ ] Existing tests pass, except the F-004 search tests, which now read `FactHit`s.
- [ ] Live, once at the end (`@pytest.mark.live`, `tests/storage/test_search_live.py`; `LLM_MODEL_CHEAP=<pinned model> uv run pytest -m live tests/storage/test_search_live.py`, Ollama `nomic-embed-text` at localhost:11434): on `fixtures/contracts/profile.json`, with no `kind` filter, the three acceptance queries each put their target entry (or one of its bullets) at rank 1. A second case runs the same queries with `rerank=True` on the pinned `cheap` model, and the targets must stay at rank 1. Scores, ranks and rerank tokens go in `research/notes/2026-12-06_v007_live_check.md`.
- [ ] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run pre-commit run --all-files` pass.

## Part B: details chosen by Claude (for approval with this spec)

1. `search_text` and `embedded` live in the store item's value, not in `Fact`, so there is no contract bump. Reads strip them in one helper.
2. The `embedded` flag lets `count_unsearchable` work without SQLite-specific queries on the vector table.
3. nomic prefixes go in `llm.py` (the only place embeddings are built), matched on the model name prefix `nomic-embed-text`. The reader adds the query prefix to the query text, because `SqliteStore` embeds queries with `embed_documents` (section 1).
4. Skill boost constants: `SKILL_BOOST = 0.05` per term, `MAX_BOOST = 0.15`. Candidates are `max(limit * 3, 15)`, so a boost can only reorder hits the vector search already found.
5. **This changes bitbyte's interview pick:** the skill match uses token sets instead of the rapidfuzz alias match. It gives the same "Node" ~ "Node.js" result, it is exact and easy to explain, and it keeps "Java" apart from "JavaScript", which rapidfuzz partial scores do not. The cost is that a single word matches any longer name that contains it (section 5, step 2). bitbyte approves or refuses this with the spec.
6. `FactHit` is a shared contract, because other components receive it. `RerankOrder` (the model's structured output) is private to `storage/profile.py`, because nothing outside reads it.
7. `file_proposal` returns `Fact | VaultQuestion` (both existing contracts), not a new result model. **This differs from the agent rule (D46):** a filed bullet >= 85 similar to an existing one is stored for review instead of refused, because no agent is there to retry.
8. `vault_lock(wait=...)` polls the non-blocking lock every 0.1 s, so the V-006 behaviour (`wait=0`) is unchanged.
9. Rerank token usage is tracked under the name `reader`.
10. The PRD V-007 row and section 4 are updated after approval: the acceptance queries (D51 answer 4), the search text, and filing.

## Open questions

None from the interview. Part B is proposed here for approval.
