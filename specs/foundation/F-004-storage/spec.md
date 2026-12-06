# Spec F-004: Storage

| | |
|---|---|
| Status | Done (4 Dec 2026) |
| Component | foundation (`prd/00-foundation.md`) |
| Spec ID | F-004 |
| PRD refs | Main PRD section 7.2; Foundation section 2 (storage), FD-2; Profile vault PV-9 and "no unconfirmed fact leaks"; Job scout JS-2, JS-7 |
| Contracts touched | None (uses `Profile`, `Fact`, `Contact`, `Preferences`, `VaultQuestion`, `JobPosting`, `JobRequirements` v1) |
| Decisions | D34; research in `research/notes/2026-12-04_langgraph_sqlite_store.md` |

## Goal

Components can save and read the profile, facts, vault questions and jobs on disk, and any component can read the profile, from the live store or from a JSON file, through one `ProfileReader` that only ever returns confirmed facts.

## User stories

- As the Tailor, I call `ProfileReader.from_file("fixtures/contracts/profile.json")` or open the live store, and use the same methods either way.
- As the Tailor, I ask `reader.search("React frontend job")` and get the most relevant confirmed facts.
- As the vault, I save facts and questions and read the whole profile back for export.
- As the Scout, I save jobs, find one by its source URL to dedupe, and save its parsed requirements.
- As an agent component, I get a SQLite checkpointer for my threads.

## Behaviour

### Settings (`config.py`)

- `StorageSettings`: `hirelight_data_dir: Path = Path("data")` (env `HIRELIGHT_DATA_DIR`). Property `db_path` = `<data dir>/hirelight.db`.
- `LLMSettings` gains `embeddings_dims: int = 768` (env `EMBEDDINGS_DIMS`; 768 is `nomic-embed-text`'s size), needed by the store's vector index.

### `storage/db.py`

- `connect(path: Path) -> sqlite3.Connection`: creates the parent folder, opens with `check_same_thread=False`, `isolation_level=None` (autocommit, as the LangGraph SQLite classes expect).
- `open_store(conn, embeddings=None, dims=768) -> SqliteStore`: runs `setup()`. With `embeddings`, configures the index on the field `text`; without, the store works but has no semantic search.
- `open_checkpointer(conn) -> SqliteSaver`: runs `setup()`.

### `storage/profile.py`

Namespaces in the store, all under the user: `(user_id, "profile")` holds the keys `contact` and `preferences`; `(user_id, "facts")` holds one item per fact, keyed by fact id; `(user_id, "questions")` one item per question. Values are the contracts' `model_dump(mode="json")`.

Write functions (used only by the vault, CLAUDE.md rule 3):

- `save_profile(store, profile)`: contact, preferences and every fact.
- `put_fact(store, fact, user_id="default")`: a confirmed fact is embedded (`index=["text"]`); any other status is stored with `index=False`, so proposing facts never needs Ollama.
- `put_preferences(store, preferences, user_id="default")`, `put_question(store, question, user_id="default")`.
- `load_profile(store, user_id="default") -> Profile`: the whole profile, all statuses, for the vault's export (PV-11). Raises `ProfileNotFoundError` when no contact is stored.
- `load_questions(store, user_id="default", status=None) -> list[VaultQuestion]`.

`ProfileReader` (read-only, for every component):

- `ProfileReader(store, user_id="default")`.
- `ProfileReader.from_file(path, embeddings=None, dims=768)`: validates the file as `Profile`, loads it into a LangGraph `InMemoryStore` (with the index when `embeddings` is given) through `save_profile`, and returns a reader over it.
- `contact() -> Contact`, `preferences() -> Preferences`.
- `facts(kind=None) -> list[Fact]`: confirmed facts only, optionally of one kind, in a stable order (by id).
- `fact(fact_id) -> Fact | None`: `None` for a missing or unconfirmed fact.
- `search(query, limit=5) -> list[Fact]`: confirmed facts ranked by meaning. Raises `SearchUnavailableError` ("the store was opened without an embeddings model") when there is no index.

### `storage/jobs.py`

`JobStore(conn)` creates on first use:

- `jobs`: `id TEXT PRIMARY KEY`, `source TEXT`, `source_url TEXT` (indexed), `first_seen_at TEXT`, `data TEXT` (the `JobPosting` as JSON).
- `job_requirements`: `job_id TEXT PRIMARY KEY` (references `jobs.id`), `data TEXT`.

Methods: `save_job(job)` (insert or replace), `get_job(job_id) -> JobPosting | None`, `find_by_source_url(url) -> JobPosting | None`, `list_jobs() -> list[JobPosting]` (newest `first_seen_at` first), `save_requirements(requirements)` (fails if the job is not stored), `get_requirements(job_id) -> JobRequirements | None`.

## Edge cases and errors

- A fact that moves from confirmed to rejected disappears from `facts()`, `fact()` and `search()` (`search` also filters on `status`, so a stale vector never leaks a fact).
- `ProfileReader.from_file` on a missing file: `FileNotFoundError`; on an invalid profile: the contract's `ValidationError`.
- Reading a profile that was never saved: `ProfileNotFoundError` with the user id.
- `HIRELIGHT_DATA_DIR` that does not exist yet: created on `connect`.
- Two users in one store never see each other's facts (namespaces start with `user_id`).
- Unit tests use a temporary folder or `:memory:`, never `data/`.

## Out of scope

- `applications` and `approvals` tables (A-001, F-007; D34).
- Deleting data (`delete-my-data`, F-005).
- Vault logic (confirming, conflicts, proposals from other components): the vault component.
- Postgres (deployment, later).
- Re-embedding when the embeddings model changes.

## Judgment criteria

FD-2 (one `ProfileReader` for the store and a JSON file) and the vault's hard rule "no unconfirmed fact leaks: 100%". Measured by the tests below.

## Acceptance checks

- [x] `uv run pytest tests/storage/test_profile.py`, covering:
  - `save_profile` then `load_profile` returns an equal `Profile` (bitbyte's fixture, all 57 facts);
  - `put_question` / `load_questions` round trip, with a status filter;
  - `ProfileReader` returns only confirmed facts from `facts()`, `fact()` and `search()` when the store also holds proposed and rejected facts;
  - `facts(kind="project")` returns only projects;
  - `search("Python FastAPI backend")` with a fake embedding ranks the Text to Scene project facts above unrelated facts;
  - `search` without embeddings raises `SearchUnavailableError`;
  - a reader for user `b` sees none of user `a`'s facts;
  - `load_profile` for an unknown user raises `ProfileNotFoundError`.
- [x] `uv run pytest tests/storage/test_profile.py::test_file_and_store_readers_agree`: `ProfileReader.from_file(profile.json)` and a reader over a SQLite store loaded with the same profile return the same `contact()`, `preferences()` and `facts()` (FD-2).
- [x] `uv run pytest tests/storage/test_jobs.py`: job and requirements round trip; `find_by_source_url`; `list_jobs` order; saving requirements for an unknown job fails; data survives closing and reopening the database file.
- [x] `uv run pytest tests/storage/test_db.py`: `connect` creates a missing folder; `open_checkpointer` returns a working `SqliteSaver`; `StorageSettings` reads `HIRELIGHT_DATA_DIR`.
- [x] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files` pass.

## Open questions

None. Interview answers (4 Dec 2026): all five defaults (D34).
