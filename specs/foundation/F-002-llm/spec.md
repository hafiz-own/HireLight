# Spec F-002: Model setup (`llm.py`)

| | |
|---|---|
| Status | Done (4 Dec 2026) |
| Component | foundation (`prd/00-foundation.md`) |
| Spec ID | F-002 |
| PRD refs | Foundation section 2 (`llm.py`, `config.py`), FD-3 (models only through `llm.py`), FD-4 (secrets only from `.env`, never logged); main PRD section 12 |
| Contracts touched | None |
| Decisions | D30; research in `research/notes/2026-12-04_omniroute_langchain_models.md` |

## Goal

Every component gets its chat models and embeddings from one place, by role, configured from `.env`. Evals can pin one model for every role, and token use can be logged per component.

## User stories

- As a component author, I want `get_chat_model("judge")` to give me the right model so I never touch URLs, keys or model names.
- As the user, I want to change which OmniRoute model a role uses by editing `.env` only.
- As the eval runner, I want one setting that forces every role onto the same model, so scores are comparable across runs.
- As the user, I want token counts per component in the logs, so I can see what each step costs.

## Behaviour

### `src/hirelight/config.py` (new; F-005 extends it)

`LLMSettings` (pydantic-settings `BaseSettings`), read from environment variables and `.env` in the current directory; unknown variables ignored.

| Field (env var) | Type | Default |
|---|---|---|
| `llm_base_url` (`LLM_BASE_URL`) | `str` | `http://localhost:20128/v1` |
| `llm_api_key` (`LLM_API_KEY`) | `SecretStr` | required |
| `llm_model` (`LLM_MODEL`) | `str` | required |
| `llm_model_main`, `llm_model_cheap`, `llm_model_judge` | `str \| None` | `None` (fall back to `llm_model`) |
| `llm_eval_model` (`LLM_EVAL_MODEL`) | `str \| None` | `None` |
| `llm_timeout` (`LLM_TIMEOUT`) | `float` seconds | `60` |
| `llm_max_retries` (`LLM_MAX_RETRIES`) | `int` | `2` |
| `embeddings_model` (`EMBEDDINGS_MODEL`) | `str`, `provider:model` | `ollama:nomic-embed-text` |
| `ollama_base_url` (`OLLAMA_BASE_URL`) | `str` | `http://localhost:11434` |

### `src/hirelight/llm.py` (new)

- `Role = Literal["main", "cheap", "judge"]`.
- `model_name_for(role, settings) -> str`: `llm_eval_model` if set, else the role's own setting, else `llm_model`.
- `get_chat_model(role="main", settings=None) -> BaseChatModel`: builds the model with `init_chat_model(model=..., model_provider="openai", base_url=..., api_key=..., stream_usage=True, timeout=..., max_retries=...)`. `judge` gets `temperature=0`; the other roles keep the provider default. `settings=None` means "load `LLMSettings()` now".
- `get_embeddings(settings=None) -> Embeddings`: `init_embeddings(embeddings_model, base_url=ollama_base_url)`. For a non-Ollama provider string, `base_url` is not passed.
- `pinned_model(settings=None) -> str`: returns `llm_eval_model`, or raises `ModelNotPinnedError` with a message telling the user to set `LLM_EVAL_MODEL`. The eval harness (F-008) calls it before any eval run.
- `track_usage(component: str)`: context manager around `get_usage_metadata_callback()`. On exit it logs one INFO line per model on logger `hirelight.llm`: component, model, input, output and total tokens. It yields the callback so callers can read the numbers too.

Building a model makes no network call; the first call to the model does.

### `.env.example` (update)

`LLM_MODEL=cx/gpt-5.6-luna`, `LLM_API_KEY=dummy`, and commented-out lines for the role overrides, `LLM_EVAL_MODEL`, `LLM_TIMEOUT`, `LLM_MAX_RETRIES` and `EMBEDDINGS_MODEL`, each with a one-line comment.

## Edge cases and errors

- `LLM_MODEL` or `LLM_API_KEY` missing: pydantic-settings raises a validation error naming the missing variable. The message must not contain any secret value.
- A role name not in `Role`: `ValueError` listing the valid roles (callers may pass strings at runtime).
- The API key never appears in `repr()`, `str()` or logs of the settings or the model (`SecretStr`).
- OmniRoute down or wrong model name: not handled here. The error from the first call reaches the caller; `hirelight doctor` (F-005) checks reachability.
- Tests must not read the developer's real `.env`: unit tests build `LLMSettings(_env_file=None)` with values set through `monkeypatch`.
- Router-specific response fields (reasoning traces) are dropped by `ChatOpenAI` (D30). Accepted.

## Out of scope

- Logging setup and PII masking (F-005).
- `hirelight doctor` checks for OmniRoute and Ollama (F-005).
- Running evals, datasets, thresholds (F-008). F-002 only provides `pinned_model()`.
- Providers other than OmniRoute and Ollama (later, through this same file).
- Model fallback (`ModelFallbackMiddleware`) and rate limiting: agent-level concerns for the components.
- `hirelight.toml` (F-005).

## Judgment criteria

Foundation "done" (all specs pass) and FD-3, FD-4. Measured by the unit tests and the two live tests below.

## Acceptance checks

- [x] `uv run pytest tests/test_llm.py tests/test_config.py`: all pass offline, covering:
  - each role uses its own model setting and falls back to `LLM_MODEL`;
  - `judge` has temperature 0;
  - with `LLM_EVAL_MODEL` set, every role uses it;
  - `pinned_model()` raises `ModelNotPinnedError` when unset and returns the name when set;
  - the built model points at `LLM_BASE_URL` with `stream_usage`, timeout and retries from settings;
  - `get_embeddings()` returns Ollama embeddings with the configured model and URL;
  - an unknown role raises `ValueError`;
  - the API key is not in `repr()` of the settings or the model;
  - missing `LLM_MODEL` raises a validation error;
  - `track_usage("test")` around a fake model call that reports usage logs the component and token totals.
- [x] `uv run pytest tests/test_llm.py::test_model_factories_only_in_llm_py`: fails if `init_chat_model` or `init_embeddings` appears in any file under `src/` other than `llm.py` (FD-3).
- [x] `uv run pytest -m live tests/test_llm_live.py` with a real `.env`: the `main` role answers a short prompt with non-empty text and reports token usage; `get_embeddings()` returns a non-empty vector for a short text.
- [x] `uv run pytest` (offline suite) and `uv run ruff check .` and `uv run ruff format --check .` pass.
- [x] `uv run pre-commit run --all-files` passes.

## Open questions

None. Interview answers (3-4 Dec 2026): `config.py` with `LLMSettings` now; per-role model names with fallback; OmniRoute model names as in the research note, pinning by `LLM_EVAL_MODEL`; `track_usage` in this spec; live tests for chat and embeddings, 60 s timeout, 2 retries, FD-3 test.
