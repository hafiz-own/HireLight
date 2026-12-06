# V-007 reader and search: findings before the spec (6 Dec 2026)

## 1. What the live store does today (verified in code)

- `ProfileReader` exists since F-004 (`src/rizzume/storage/profile.py`): `contact()`, `preferences()`, `facts(kind)`, `fact(id)`, `search(query, limit)`. It returns confirmed facts only, a bullet only when its parent is confirmed, and `proven_by` cut to confirmed ids (D46).
- `put_fact` asks for `index=["text"]` on confirmed facts. But every vault path opens the store with `open_store(connect(...))` and no embeddings: `vault/store.py:11`, `vault/api.py:164, 266, 330, 458`. So the store has no index config, and confirmed facts get no vector.
- `SqliteStore.search` with a query uses an inner `JOIN store_vectors` (langgraph-checkpoint-sqlite 3.1.3, `langgraph/store/sqlite/base.py` line 546). A fact with no vector never appears in a search. **Result: on the live store, `search()` finds nothing for any fact confirmed so far.** Only the tests, which open the store with a fake embedding, see results.
- Versions: langgraph 1.2.25, langgraph-checkpoint-sqlite 3.1.3, langchain-ollama 1.2.0.

## 2. The PRD acceptance query has nothing to find

PRD V-007 row: "Query 'React frontend job' returns the React project facts first". bitbyte's real profile fixture (`fixtures/contracts/profile.json`: 13 project facts, 33 skills, 6 experience, 3 certificates, 1 education, 1 other), the master CV and the 14 GitHub fixtures have no React fact. bitbyte chose queries their own data can answer (D51).

## 3. nomic-embed-text needs task prefixes

Sources (fetched 6 Dec 2026):

- https://huggingface.co/nomic-ai/nomic-embed-text-v1.5 (model card), under "Usage": "**Important**: the text prompt _must_ include a _task instruction prefix_, instructing the model which task is being performed." And: "if you are implementing a RAG application, you embed your documents as `search_document: <text here>` and embed your user queries as `search_query: <text here>`." The card names four prefixes: `search_document`, `search_query`, `clustering`, `classification`. Dimension 768 (Matryoshka 512, 256, 128, 64), sequence length 8192.
- https://ollama.com/library/nomic-embed-text: prefixes are not mentioned, and the examples send raw text. The tag list shows "274MB · 2K context window" for `latest`, `v1.5` and `137m-v1.5-fp16`.

Conclusion: Ollama does not add the prefixes, so the caller adds them. They must be added in `llm.py`, the only place that builds embeddings: documents get `search_document: ` and queries get `search_query: `. The 2K window is far above the longest search text (one fact plus its parent's name and tech).

Not yet verified: how much the prefixes change ranking on bitbyte's data. The live check at the end of V-007 runs with them.

## 4. Rejected or deferred

- Searching proposed facts: never (CLAUDE.md rule 2, PV-9).
- ProfileReader over MCP: deferred (bitbyte, D51).
- Embedding lazily when the reader opens: turned down. The first read would be slow and would need Ollama.
- Refusing to confirm when Ollama is down: turned down. Review must work offline.
- Proper BM25 with `rank-bm25`: turned down in favour of a small exact-match boost in plain Python (no new dependency).
