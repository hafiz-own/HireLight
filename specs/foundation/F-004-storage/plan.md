# Plan F-004: Storage

## Context

Spec `specs/foundation/F-004-storage/spec.md` (approved by asking for the plan, 4 Dec 2026; D34). Components need to persist and read the profile, facts, vault questions and jobs, and every component must read the profile through one `ProfileReader` (FD-2) that never returns an unconfirmed fact. Shape: plain Python (D27). Branch: `spec/F-004-storage`.

First step after approval: copy this plan to `specs/foundation/F-004-storage/plan.md`, mark the spec Approved, write `tasks.md`.

## Verified before planning (scratch runs, 4 Dec 2026)

- `InMemoryStore(index={"embed", "dims", "fields": ["text"]})`: `put(..., index=["text"])` embeds, `put(..., index=False)` does not; `search(ns, query=..., filter={"status": "confirmed"})` ranks and filters. It warns once that numpy is missing (pure-Python vectors; fine at our size).
- A store **without** an index still answers `search(query=...)` (unranked), so "no semantic search" must be detected by us: both `InMemoryStore` and `SqliteStore` expose the public attribute `index_config` (`None` when no index).
- `search` signature: `(namespace_prefix, *, query=None, filter=None, limit=10, offset=0)`; listing all facts needs an explicit limit.

## Files

| File | Change |
|---|---|
| `src/hirelight/config.py` | Add `StorageSettings` (`hirelight_data_dir`, `db_path` property); `LLMSettings.embeddings_dims: int = 768` |
| `src/hirelight/storage/__init__.py` | New: re-exports |
| `src/hirelight/storage/db.py` | New: `connect`, `open_store`, `open_checkpointer` |
| `src/hirelight/storage/profile.py` | New: write functions, `load_profile`, `load_questions`, `ProfileReader`, errors |
| `src/hirelight/storage/jobs.py` | New: `JobStore` |
| `tests/storage/conftest.py` | New: `KeywordEmbeddings` fake, `profile` fixture (bitbyte's), `tmp_db` |
| `tests/storage/test_db.py`, `test_profile.py`, `test_jobs.py` | New |
| `.env.example` | Add commented `HIRELIGHT_DATA_DIR` and `EMBEDDINGS_DIMS` |

## Code

### `config.py`

```python
class StorageSettings(BaseSettings):
    """Where HireLight keeps user data on disk."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    hirelight_data_dir: Path = Path("data")

    @property
    def db_path(self) -> Path:
        return self.hirelight_data_dir / "hirelight.db"
```

### `storage/db.py`

- `connect(path: Path | str) -> sqlite3.Connection`: `Path(path).parent.mkdir(parents=True, exist_ok=True)` unless `":memory:"`; `sqlite3.connect(path, check_same_thread=False, isolation_level=None)`.
- `open_store(conn, embeddings: Embeddings | None = None, dims: int = 768) -> SqliteStore`: `index={"embed": embeddings, "dims": dims, "fields": ["text"]}` only when given; `store.setup()`.
- `open_checkpointer(conn) -> SqliteSaver`: `SqliteSaver(conn)`, `setup()`.

### `storage/profile.py`

- Constants: `PROFILE`, `FACTS`, `QUESTIONS` namespace names; `_ns(user_id, name) -> tuple[str, str]`.
- `MAX_ITEMS = 10_000` with `# shortcut: one page of results; page with offset if a profile ever exceeds this`.
- Errors: `ProfileNotFoundError(LookupError)`, `SearchUnavailableError(RuntimeError)`.
- Writes: `save_profile`, `put_fact` (`index=["text"] if fact.status == "confirmed" else False`), `put_preferences`, `put_question`. All take `store: BaseStore`.
- Reads: `load_profile(store, user_id)` (contact item missing -> `ProfileNotFoundError`), `load_questions(store, user_id, status=None)`.
- `_all_facts(store, user_id, status=None) -> list[Fact]` shared by `load_profile` and the reader; sorted by id.
- `class ProfileReader`:
  - `__init__(self, store: BaseStore, user_id: str = "default")`.
  - `@classmethod from_file(cls, path, embeddings=None, dims=768)`: `Profile.model_validate_json(Path(path).read_text())`, `InMemoryStore(index=...)` when embeddings, `save_profile`, return reader for `profile.user_id`.
  - `contact()`, `preferences()` (read the profile items; missing -> `ProfileNotFoundError`).
  - `facts(kind=None)`: `_all_facts(status="confirmed")`, filtered by kind.
  - `fact(fact_id)`: `store.get`, `None` unless confirmed.
  - `search(query, limit=5)`: `store.index_config is None` -> `SearchUnavailableError`; else `store.search(ns, query=query, filter={"status": "confirmed"}, limit=limit)`.

### `storage/jobs.py`

- `JobStore.__init__(conn)`: runs `CREATE TABLE IF NOT EXISTS` for both tables plus `CREATE INDEX IF NOT EXISTS jobs_source_url`; `PRAGMA foreign_keys = ON` so `job_requirements.job_id REFERENCES jobs(id)` is enforced (unknown job -> `sqlite3.IntegrityError`).
- `save_job`: `INSERT OR REPLACE` with `job.model_dump_json()`.
- `get_job`, `find_by_source_url`, `get_requirements`: one `SELECT data`, `model_validate_json`.
- `list_jobs`: `ORDER BY first_seen_at DESC` (ISO strings in UTC sort correctly).
- `save_requirements`: `INSERT OR REPLACE`.

## Contracts touched

None.

## Tests

`tests/storage/conftest.py`: `KeywordEmbeddings(Embeddings)` (vector = presence of a fixed word list, plus 0.01 so no zero vectors); `profile` fixture loads `fixtures/contracts/profile.json`; `sqlite_store(tmp_path)` returns `open_store(connect(tmp_path / "hirelight.db"), KeywordEmbeddings(), dims=len(words))`.

`tests/storage/test_profile.py`

| Test | Proves |
|---|---|
| `test_profile_round_trip` | `save_profile` / `load_profile` equal, 57 facts |
| `test_questions_round_trip_and_status_filter` | |
| `test_reader_returns_only_confirmed_facts` | proposed and rejected facts never appear in `facts()`, `fact()`, `search()` |
| `test_rejected_fact_leaves_search` | confirm, then re-put as rejected: gone from `search` |
| `test_facts_filtered_by_kind` | |
| `test_search_ranks_relevant_facts_first` | "Python FastAPI backend" -> Text to Scene project facts first |
| `test_search_without_embeddings_raises` | |
| `test_users_are_isolated` | |
| `test_load_profile_unknown_user_raises` | |
| `test_file_and_store_readers_agree` | FD-2 |

`tests/storage/test_jobs.py`: `test_job_round_trip`, `test_requirements_round_trip`, `test_find_by_source_url`, `test_list_jobs_newest_first`, `test_requirements_need_a_stored_job`, `test_data_survives_reopen`.

`tests/storage/test_db.py`: `test_connect_creates_missing_folder`, `test_checkpointer_saves_and_loads` (put one checkpoint via a tiny compiled `StateGraph` with one node, invoke with a thread id, `get_state` returns it), `test_storage_settings_read_data_dir`.

## New dependencies

None.

## Order of work

1. Plan copy, spec Approved, `tasks.md`.
2. Config additions + `test_db.py` red; `db.py` green.
3. `test_profile.py` red; `profile.py` green.
4. `test_jobs.py` red; `jobs.py` green.
5. `.env.example`; full suite, ruff, format, pre-commit.
6. Commits: docs (D34, research note, resources, PRD row, spec, plan, tasks), then `feat(foundation): storage with ProfileReader, job store and checkpointer`.

## Verification

- `uv run pytest tests/storage -v`.
- `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run pre-commit run --all-files`.
- Manual: `uv run python -c "from hirelight.storage import ProfileReader; r = ProfileReader.from_file('fixtures/contracts/profile.json'); print(len(r.facts()), r.contact().name)"`.
- Optional live check (Ollama): `ProfileReader.from_file(..., embeddings=get_embeddings())` then `search("React frontend job")` (not an acceptance check; real embeddings come into play with the vault).

## Risks

- `InMemoryStore` prints a numpy warning when used with an index; harmless, noted.
- `SqliteStore` with `isolation_level=None` is what LangGraph expects; sharing one connection between the store, checkpointer and `JobStore` is fine for a single-user CLI, not for concurrent web requests (Orchestrator may open one connection per request later).
