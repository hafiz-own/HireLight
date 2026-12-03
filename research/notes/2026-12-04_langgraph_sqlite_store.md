# LangGraph SQLite store and checkpointer (F-004)

Date: 4 Dec 2026. For spec `specs/foundation/F-004-storage`.

## Installed

langgraph 1.2.25, langgraph-checkpoint-sqlite 3.1.3, sqlite-vec 0.1.9 (pulled in by the sqlite store), langchain-core 1.9.0.

## Verified locally (scratch runs, 4 Dec 2026)

- `from langgraph.store.sqlite import SqliteStore`; signature `SqliteStore(conn, *, deserializer=None, index: SqliteIndexConfig | None = None, ttl=None)` and `SqliteStore.from_conn_string(conn_string, *, index=None, ttl=None)`.
- With `sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)`, `store.setup()`, and `index={"embed": <Embeddings>, "dims": 6, "fields": ["text"]}`:
  - `store.search(ns, query="backend in python", limit=3)` ranked `Python FastAPI backend` (0.82) above `python script` (0.71) and `C++ game` (0.02).
  - `store.search(ns, query="python", filter={"status": "confirmed"})` combines semantic ranking with an equality filter.
  - `store.get(ns, key).value` returns the stored dict.
- `from langgraph.checkpoint.sqlite import SqliteSaver` imports.
- `langchain_core.embeddings.DeterministicFakeEmbedding` fails with `NameError: name 'np' is not defined` (numpy is not installed). Tests use a small hand-written fake embedding instead of adding numpy.

## Docs

- [LangGraph stores: semantic search](https://docs.langchain.com/oss/python/langgraph/stores#semantic-search): `index={"embed": ..., "dims": ..., "fields": [...]}`, `put(..., index=False)` stores without embedding, `search(namespace, query=..., limit=...)`.
- The docs search did not return a page specific to `SqliteStore`; behaviour above was verified against the installed package.

## Rejected

- numpy only for `DeterministicFakeEmbedding` in tests.
- An ORM (SQLAlchemy, SQLModel) for the jobs tables: stdlib `sqlite3` with a JSON column is enough.
