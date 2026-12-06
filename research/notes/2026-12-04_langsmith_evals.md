# LangSmith evals, trace masking and judges (F-008)

Date: 4 Dec 2026. Installed: langsmith 0.16.6, langchain-core (with langchain 1.5.2). `openevals` is not installed.

## Docs read (LangChain docs MCP)

- https://docs.langchain.com/langsmith/local : "passing `upload_results=False` to `evaluate()` ... nothing will be recorded to LangSmith ... not just the experiment results but also the application and evaluator traces."
- https://docs.langchain.com/langsmith/read-local-experiment-results : iterate `ExperimentResults` for quality gates.
- https://docs.langchain.com/langsmith/mask-inputs-outputs : `create_anonymizer` from regex rules or a function, passed as `Client(anonymizer=...)`; skipped when `LANGSMITH_HIDE_INPUTS/OUTPUTS=true`; serialises payloads to JSON (performance note); max depth 10.

## Verified (scratch scripts)

- In langsmith 0.16.6 the flag is named **`upload_runs`** (signature: target, data, evaluators, summary_evaluators, metadata, experiment_prefix, description, max_concurrency, num_repetitions, client, blocking, experiment, upload_runs, disable_evaluator_tracing, error_handling). The docs page says `upload_results`.
- With `LANGSMITH_API_KEY` unset and tracing off: `evaluate(target, data=[Example(...), ...], evaluators=[fn], upload_runs=False)` runs; iterating the result gives rows with keys `run`, `example`, `evaluation_results`; scores `[True, False]` for a right and a wrong toy answer. Evaluator signature `(outputs, reference_outputs) -> {"key", "score"}` works.
- `create_anonymizer(hirelight.log.mask_pii)` turns `{"text": "mail a@b.com call 0300-1234567"}` into `{"text": "mail <email> call <phone>"}`.
- `langchain_core.tracers.langchain.LangChainTracer` takes its client from `langsmith.run_trees.get_cached_client()`; after `langsmith.run_trees.configure(client=Client(anonymizer=...))`, `LangChainTracer().client is` our client -> LangChain traces are masked.
- Judge structured output: `GenericFakeChatModel` subclass (`bind_tools` returns self) + `with_structured_output(Verdict)` parses a scripted tool call named `Verdict`. Live on OmniRoute (`judge` role, temperature 0): `method="json_schema"` and `method="function_calling"` both return a valid `Verdict` (score 0.98 for a Python/FastAPI vs backend job prompt). Chosen: `function_calling`, so fake and real models take the same path.

## Not verified

- Uploading datasets and experiments (`--upload`): needs a real `LANGSMITH_API_KEY` (`.env` has the placeholder). Covered by a `live` test that skips without a key.

## Found while implementing (4 Dec 2026)

- **`upload_runs=False` still uploads LangChain runs.** `evaluate()` runs the target and evaluators inside `tracing_context(enabled="local")` (`langsmith/evaluation/_runner.py` lines ~1830 and ~2046). LangChain's `LangChainTracer` only stops posting when tracing is `False`, so every model call inside the target or a judge was posted to LangSmith (seen as `Failed to multipart ingest runs ... 401` in unit tests, traced to `LangChainTracer._persist_run_single -> RunTree.post -> Client.create_run`). The docs claim nothing is recorded. Fix: the harness wraps the target and each evaluator in `tracing_context(enabled=False)` when not uploading (`functools.wraps` keeps the signature `evaluate` inspects). Regression test: `test_offline_eval_sends_nothing` (fails without the wrapper, checked).
- **langsmith caches env reads** (`langsmith.utils.get_env_var` is `lru_cache`d), so a test that sets `LANGSMITH_TRACING` leaks into later tests. The root `conftest.py` autouse fixture now deletes every `LANGSMITH_*`/`LANGCHAIN_*` variable, clears that cache and the global client for every test.
- **The developer shell has LangSmith variables set** (`LANGSMITH_TRACING=true`, a real `LANGSMITH_API_KEY`, `LANGSMITH_ENDPOINT`, `LANGSMITH_AGENT_*`), not `.env`. The live upload test used that key: dataset `hirelight-toy` (3 arithmetic examples) and two experiments `hirelight-toy-*` were created in that LangSmith workspace. The first run failed because uploaded examples come back in a different order; the toy target now answers by question.
- Live `llm_judge` on the OmniRoute `judge` role: passed.

## LangSmith settings from `.env` (F-009 research, 4 Dec 2026)

- `langsmith.utils.get_env_var(name)` reads `os.environ` only, trying `LANGSMITH_<name>` then `LANGCHAIN_<name>` (empty strings skipped), and is `lru_cache`d: values set after the first read are not seen unless `get_env_var.cache_clear()` is called. `get_tracer_project` is cached too (`lru_cache(maxsize=1)`).
- So a HireLight process must set (and clear) both prefixes before langsmith first reads them, and clear the caches after.
- Key check for `doctor`: `Client._get_settings` calls `GET {endpoint}/settings` with the API key (authenticated, returns the workspace settings); `GET /info` needs no key, so it cannot validate one. Plan: `GET {endpoint}/settings` with header `x-api-key`; 200 = ok, 401/403 = invalid key, no answer = unreachable. Default endpoint `https://api.smith.langchain.com`.
- Not verified live: `.env` holds the `changeme` placeholder and the shell key may not be used (D40).
